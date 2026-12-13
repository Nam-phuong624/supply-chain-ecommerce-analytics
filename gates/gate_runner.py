"""Gate runner cho LogiPulse VN. FILE KHÓA (LOCKED) - Claude Code không được sửa.

Cách dùng (thông qua run.py):
    python run.py gate 3                   # chạy cổng phase 3 (yêu cầu phase 2 đã PASS)
    python run.py gate all                 # kiểm tra lại toàn bộ 0-10 (bỏ qua lệnh nặng)
    python run.py gate all --full          # kiểm tra lại toàn bộ, chạy cả lệnh nặng
    python run.py gate status              # trạng thái cổng + khóa + git
    python run.py gate lock                # in lock fingerprint
    python run.py gate relock              # (CHỈ người dùng) ghi lại gates/LOCK sau khi chủ động đổi tiêu chí
    python run.py gate 8 --confirm-manual  # người dùng xác nhận đã kiểm tra Power BI thủ công

Quy trình git của mỗi gate N:
  trước: cây làm việc sạch, user.email đúng, remote đúng, >= min commit tác vụ '(pN)' kể từ tag gate-(N-1)
  sau khi PASS: ghi marker -> commit 'gate(pN): PASSED lock=...' -> tag gate-N -> push nhánh + tag
"""
from __future__ import annotations

import datetime as dt
import fnmatch
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
GATES_DIR = ROOT / "gates"
STATE_DIR = ROOT / ".gates"
LOG_DIR = STATE_DIR / "logs"
PHASES = list(range(11))
LAST = PHASES[-1]
MANUAL_PHASE = 8


def _out(msg: str = "") -> None:
    try:
        print(msg, flush=True)
    except UnicodeEncodeError:  # console Windows cũ
        print(msg.encode("ascii", "replace").decode(), flush=True)


# ----------------------------------------------------------------- lock
def _locked_files() -> list[Path]:
    patterns = [
        ln.strip().replace("\\", "/")
        for ln in (GATES_DIR / "locked_files.txt").read_text(encoding="utf-8").splitlines()
        if ln.strip() and not ln.strip().startswith("#")
    ]
    files: list[Path] = []
    for p in sorted(ROOT.rglob("*")):
        if not p.is_file() or ".git" in p.parts or "__pycache__" in p.parts or ".venv" in p.parts:
            continue
        rel = p.relative_to(ROOT).as_posix()
        if any(fnmatch.fnmatch(rel, pat) for pat in patterns):
            files.append(p)
    return files


def lock_fingerprint() -> str:
    h = hashlib.sha256()
    for p in _locked_files():
        rel = p.relative_to(ROOT).as_posix()
        data = p.read_bytes().replace(b"\r\n", b"\n")  # chống lệch CRLF trên Windows
        h.update(rel.encode() + b"\0" + hashlib.sha256(data).digest())
    return h.hexdigest()[:12]


# ----------------------------------------------------------------- git
def _git(*args: str, timeout: int = 120) -> subprocess.CompletedProcess:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"}
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", env=env, timeout=timeout)
    except (FileNotFoundError, subprocess.TimeoutExpired) as e:
        return subprocess.CompletedProcess(["git", *args], 1, "", str(e))


def _norm_url(u: str) -> str:
    return u.strip().rstrip("/").removesuffix(".git").lower()


def verify_lock() -> tuple[bool, str]:
    expected = (GATES_DIR / "LOCK").read_text(encoding="utf-8").strip()
    actual = lock_fingerprint()
    if expected != actual:
        return False, f"LOCK VIOLATION: fingerprint={actual} != expected={expected}. File khóa đã bị sửa."
    if _git("rev-parse", "-q", "--verify", "kit-v1").returncode == 0:
        rels = [p.relative_to(ROOT).as_posix() for p in _locked_files()]
        if _git("diff", "--quiet", "kit-v1", "--", *rels).returncode == 1:
            return False, "LOCK VIOLATION: file khóa khác so với git tag kit-v1."
    return True, actual


def git_preflight(n: int, gcfg: dict) -> tuple[bool, str]:
    if _git("rev-parse", "--is-inside-work-tree").returncode != 0:
        return False, "Thư mục chưa là git repo (git init + commit + tag kit-v1, xem HUONG_DAN.md)"
    if _git("rev-parse", "-q", "--verify", "kit-v1").returncode != 0:
        return False, "Thiếu tag kit-v1 (người dùng tạo khi khóa bộ kit)"
    email = _git("config", "user.email").stdout.strip()
    if email.lower() != gcfg["author_email"].lower():
        return False, f"git config user.email = '{email}', phải là '{gcfg['author_email']}' (git config user.email ...)"
    url = _git("config", "--get", f"remote.{gcfg['remote_name']}.url").stdout.strip()
    if _norm_url(url) != _norm_url(gcfg["remote_url"]):
        return False, f"Remote '{gcfg['remote_name']}' = '{url}', phải là {gcfg['remote_url']} (git remote add/set-url)"
    dirty = _git("status", "--porcelain").stdout.strip()
    if dirty:
        return False, "Còn thay đổi chưa commit. Commit từng tác vụ trước khi chạy gate:\n" + "\n".join(dirty.splitlines()[:15])
    base = f"gate-{n-1}" if n > 0 else "kit-v1"
    if _git("rev-parse", "-q", "--verify", base).returncode != 0:
        return False, f"Thiếu tag {base}"
    log = _git("log", f"{base}..HEAD", "--pretty=%ae%x09%s").stdout.strip().splitlines()
    wrong = [ln for ln in log if ln.split("\t", 1)[0].lower() != gcfg["author_email"].lower()]
    if wrong:
        return False, f"Có commit sai email tác giả kể từ {base}: {wrong[:3]}"
    rx = re.compile(gcfg["task_commit_regex"].replace("{phase}", str(n)))
    tasks = [ln for ln in log if rx.match(ln.split("\t", 1)[-1])]
    if len(tasks) < gcfg["min_task_commits_per_phase"]:
        return False, (f"Chỉ có {len(tasks)} commit tác vụ dạng 'feat(p{n}): ...' kể từ {base} "
                       f"(cần >= {gcfg['min_task_commits_per_phase']}). Commit sau MỖI tác vụ.")
    return True, f"{len(tasks)} task commits"


def git_finalize(label: str, tag: str, fp: str, gcfg: dict) -> None:
    _git("add", "-A")
    r = _git("commit", "-m", f"gate({label}): PASSED lock={fp}")
    if r.returncode != 0 and "nothing to commit" not in (r.stdout + r.stderr):
        _out(f"  [WARN] commit gate thất bại: {r.stderr.strip()[:300]}")
    _git("tag", "-f", tag)
    head = _git("rev-parse", "--short", "HEAD").stdout.strip()
    _out(f"  [git] commit {head} + tag {tag}")
    if not gcfg.get("push_on_pass"):
        return
    p1 = _git("push", gcfg["remote_name"], f"HEAD:{gcfg['branch']}")
    p2 = _git("push", "-f", gcfg["remote_name"], f"refs/tags/{tag}") if p1.returncode == 0 else p1
    if p1.returncode == 0 and p2.returncode == 0:
        _out(f"  [git] pushed {gcfg['branch']} + {tag} -> {gcfg['remote_url']}")
    else:
        _out(f"  [WARN] PUSH FAILED (chưa đăng nhập GitHub / mạng?): {(p1.stderr or p2.stderr).strip()[:300]}")


# ----------------------------------------------------------------- state
def _marker(n: int | str, suffix: str = "") -> Path:
    return STATE_DIR / f"phase_{n}{suffix}.passed"


def _read_marker(n: int | str, suffix: str = "") -> dict | None:
    m = _marker(n, suffix)
    if not m.exists():
        return None
    try:
        return json.loads(m.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def _write_marker(n: int | str, fp: str, suffix: str = "", extra: dict | None = None) -> None:
    STATE_DIR.mkdir(exist_ok=True)
    payload = {"phase": n, "passed_at": dt.datetime.now().isoformat(timespec="seconds"), "lock": fp,
               "tested_commit": _git("rev-parse", "--short", "HEAD").stdout.strip() or "no-git", **(extra or {})}
    _marker(n, suffix).write_text(json.dumps(payload, indent=2), encoding="utf-8")


# ----------------------------------------------------------------- run
def _run(cmd_tpl: str, log, timeout: int) -> int:
    parts = [sys.executable if tok == "{py}" else tok for tok in shlex.split(cmd_tpl)]
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTEST_")}  # chặn PYTEST_ADDOPTS/PLUGINS
    env.update({"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", "LOGIPULSE_GATE": "1"})
    log.write(f"\n$ {' '.join(parts)}\n")
    log.flush()
    try:
        r = subprocess.run(parts, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, env=env, timeout=timeout)
        return r.returncode
    except subprocess.TimeoutExpired:
        log.write(f"\nTIMEOUT sau {timeout}s\n")
        return 124


def _tail(path: Path, n: int = 40) -> str:
    return "\n".join(path.read_text(encoding="utf-8", errors="replace").splitlines()[-n:])


def _pytest_runs(files: list[str]) -> list[str]:
    """Kiểm thử nghiệm thu chạy với cấu hình KHÓA, cô lập khỏi conftest/addopts do agent tạo."""
    runs = ["{py} -m pytest -c gates/pytest_acceptance.ini --rootdir . --confcutdir tests/acceptance "
            "--import-mode=prepend -p no:cacheprovider -q --maxfail=50 " + " ".join(files)]
    if (ROOT / "tests" / "unit").exists():
        runs.append("{py} -m pytest -q -p no:cacheprovider tests/unit")
    return runs


def _execute(n: int, phase: dict, include_heavy: bool) -> bool:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_path = LOG_DIR / f"phase_{n}.log"
    timeout = int(os.environ.get("LOGIPULSE_GATE_TIMEOUT", "10800"))
    _out(f"=== GATE {n}: {phase['name']} ===")
    with log_path.open("w", encoding="utf-8") as log:
        for c in phase.get("commands", []):
            if c.get("heavy") and not include_heavy:
                _out(f"  [skip-heavy] {c['cmd']}")
                continue
            rc = _run(c["cmd"], log, timeout)
            _out(f"  [{'ok' if rc == 0 else 'FAIL'}] {c['cmd']} (exit {rc})")
            if rc != 0:
                log.flush()
                _out(_tail(log_path))
                _out(f"GATE {n} FAILED | command: {c['cmd']} | log: .gates/logs/phase_{n}.log")
                return False
        rc = 0
        for args in _pytest_runs(phase["acceptance"]):
            rc = _run(args, log, timeout)
            if rc != 0:
                break
    summary = [ln for ln in _tail(log_path, 60).splitlines() if ln.strip()]
    if rc != 0:
        _out("\n".join(summary[-40:]))
        _out(f"GATE {n} FAILED | pytest exit {rc} | log: .gates/logs/phase_{n}.log")
        return False
    _out(f"  {summary[-1] if summary else ''}")
    return True


def run_phase(n: int, cfg: dict) -> bool:
    ok, fp = verify_lock()
    if not ok:
        _out(f"GATE {n} FAILED | {fp}")
        return False
    if n > 0:
        prev = _read_marker(n - 1)
        if prev is None or prev.get("lock") != fp:
            _out(f"GATE {n} BLOCKED | phase {n-1} chưa PASS với lock hiện tại")
            return False
    ok, msg = git_preflight(n, cfg["git"])
    if not ok:
        _out(f"GATE {n} BLOCKED | git: {msg}")
        return False
    _out(f"  [git] preflight ok ({msg})")
    if not _execute(n, cfg["phases"][n], include_heavy=True):
        return False
    _write_marker(n, fp)
    git_finalize(f"p{n}", f"gate-{n}", fp, cfg["git"])
    _out(f"GATE {n} PASSED | lock={fp}")
    return True


def run_all(cfg: dict, full: bool) -> bool:
    ok, fp = verify_lock()
    if not ok:
        _out(f"GATE ALL FAILED | {fp}")
        return False
    missing = [n for n in PHASES if _read_marker(n) is None]
    if missing:
        _out(f"GATE ALL FAILED | chưa PASS các phase: {missing}")
        return False
    dirty = _git("status", "--porcelain").stdout.strip()
    if dirty:
        _out("GATE ALL BLOCKED | còn thay đổi chưa commit")
        return False
    for n in PHASES:
        if not _execute(n, cfg["phases"][n], include_heavy=full):
            _out(f"GATE ALL FAILED | tại phase {n}")
            return False
    _write_marker("all", fp)
    git_finalize("all", "gate-all", fp, cfg["git"])
    manual = _read_marker(MANUAL_PHASE, "_manual")
    note = "manual_powerbi=confirmed" if manual else "manual_powerbi=PENDING (người dùng tự kiểm tra Power BI)"
    _out(f"ALL GATES PASSED 0-{LAST} lock={fp} | {note}")
    return True


def status(cfg: dict) -> None:
    ok, fp = verify_lock()
    _out(f"lock: {'OK' if ok else 'VIOLATION'} ({fp})")
    g = cfg["git"]
    email = _git("config", "user.email").stdout.strip() or "-"
    origin = _git("config", "--get", "remote." + g["remote_name"] + ".url").stdout.strip() or "-"
    _out(f"git: email={email} (cần {g['author_email']}), origin={origin}")
    for n in PHASES:
        m = _read_marker(n)
        _out(f"  phase {n}: {'PASSED ' + m['passed_at'] if m else '-'}")
    mm = _read_marker(MANUAL_PHASE, "_manual")
    _out(f"  phase {MANUAL_PHASE} manual Power BI: {'CONFIRMED ' + mm['passed_at'] if mm else 'pending'}")


def main(argv: list[str]) -> int:
    cfg = yaml.safe_load((GATES_DIR / "gates.yaml").read_text(encoding="utf-8"))
    if not argv:
        _out(__doc__ or "")
        return 2
    target = argv[0]
    if target == "status":
        status(cfg)
        return 0
    if target == "lock":
        _out(lock_fingerprint())
        return 0
    if target == "relock":  # CHỈ người dùng dùng khi chủ động đổi tiêu chí (HUONG_DAN.md)
        fp = lock_fingerprint()
        (GATES_DIR / "LOCK").write_text(fp + "\n", encoding="utf-8")
        _out(f"LOCK cập nhật: {fp} - nhớ commit, git tag -f kit-v1 và sửa fingerprint trong lệnh /goal")
        return 0
    if target == "all":
        return 0 if run_all(cfg, full="--full" in argv) else 1
    try:
        n = int(target)
    except ValueError:
        _out(f"Không hiểu tham số: {target}")
        return 2
    if n not in PHASES:
        _out(f"Phase phải trong 0..{LAST}")
        return 2
    if "--confirm-manual" in argv:
        if n != MANUAL_PHASE or _read_marker(MANUAL_PHASE) is None:
            _out(f"--confirm-manual chỉ dùng cho phase {MANUAL_PHASE} sau khi gate {MANUAL_PHASE} tự động đã PASS")
            return 2
        ok, fp = verify_lock()
        if not ok:
            _out(fp)
            return 1
        _write_marker(MANUAL_PHASE, fp, "_manual", {"confirmed_by": "user"})
        git_finalize(f"p{MANUAL_PHASE}-manual", f"gate-{MANUAL_PHASE}-manual", fp, cfg["git"])
        _out(f"Phase {MANUAL_PHASE} manual Power BI check: CONFIRMED")
        return 0
    return 0 if run_phase(n, cfg) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
