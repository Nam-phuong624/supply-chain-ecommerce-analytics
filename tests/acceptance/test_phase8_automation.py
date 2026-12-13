"""Phase 8 - Tự động hóa end-to-end + GitHub Actions. FILE KHÓA (LOCKED)."""
import datetime as dt
import re

import yaml

from acc_helpers import ROOT, TODAY, read_json

WF = ROOT / ".github" / "workflows"


def _load(name):
    p = WF / name
    assert p.exists(), f"Thiếu .github/workflows/{name}"
    data = yaml.safe_load(p.read_text(encoding="utf-8"))
    on = data.get("on", data.get(True))  # PyYAML đọc 'on' thành True
    return data, on, p.read_text(encoding="utf-8")


def test_daily_workflow():
    data, on, raw = _load("daily_pipeline.yml")
    assert "schedule" in on and "workflow_dispatch" in on
    cron = on["schedule"][0]["cron"]
    assert len(cron.split()) == 5
    assert "run.py pipeline" in raw
    assert "data-store" in raw, "Phải lưu trạng thái lake vào nhánh data-store"
    assert re.search(r"if:\s*\$?\{?\{?\s*failure\(\)", raw), "Cần bước cảnh báo khi thất bại (if: failure())"
    assert "concurrency" in data, "Cần concurrency để tránh 2 lần chạy chồng nhau"
    assert "contents: write" in raw and "issues: write" in raw, "Cần khai báo permissions tối thiểu"
    assert "setup-python" in raw and "cache" in raw


def test_ci_workflow():
    data, on, raw = _load("ci.yml")
    assert "push" in on or "pull_request" in on
    assert "pytest" in raw and "tests/unit" in raw
    assert "ruff" in raw


def test_last_run_success():
    r = read_json("reports/pipeline/last_run.json")
    for k in ("run_id", "started_at", "finished_at", "status", "trigger", "ops_cutoff_date", "steps", "freshness"):
        assert k in r
    assert r["status"] == "success"
    names = [s["name"] for s in r["steps"]]
    for step in ("ingest", "generate", "build", "dq", "export"):
        assert step in names, f"Pipeline thiếu bước {step}"
    assert all(s["status"] == "success" for s in r["steps"])
    finished = dt.datetime.fromisoformat(r["finished_at"].replace("Z", "+00:00"))
    assert (dt.datetime.now(finished.tzinfo) - finished) < dt.timedelta(days=2), "last_run.json quá cũ"
    cutoff = dt.date.fromisoformat(r["ops_cutoff_date"])
    assert cutoff >= TODAY - dt.timedelta(days=30)


def test_incremental_second_run_is_cheap():
    r = read_json("reports/pipeline/last_run.json")
    assert "incremental" in r and r["incremental"] is True, "Lần chạy pipeline (sau backfill) phải là incremental"
    gen = next(s for s in r["steps"] if s["name"] == "generate")
    assert gen.get("days_generated", 999) <= 45, "Incremental không được sinh lại toàn bộ lịch sử"


def test_pipeline_run_log_table(wh):
    n = wh.execute("select count(*) from marts.pipeline_run_log where status='success'").fetchone()[0]
    assert n >= 1


def test_automation_docs():
    p = ROOT / "docs" / "AUTOMATION.md"
    assert p.exists()
    txt = p.read_text(encoding="utf-8").lower()
    for kw in ("data-store", "backfill", "watermark", "idempot", "revision", "cron", "secret", "power bi"):
        assert kw in txt, f"AUTOMATION.md chưa đề cập '{kw}'"


def test_enough_unit_tests():
    n = sum(len(re.findall(r"^def test_", p.read_text(encoding="utf-8"), flags=re.M))
            for p in (ROOT / "tests" / "unit").rglob("test_*.py"))
    assert n >= 30, f"Chỉ có {n} unit test (cần >= 30)"
