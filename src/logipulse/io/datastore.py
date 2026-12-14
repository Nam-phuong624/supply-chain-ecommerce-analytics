"""Khôi phục lake từ nhánh mồ côi `data-store` (dùng trong GitHub Actions).

Chỉ cold start khi remote xác nhận CHƯA có nhánh. Lỗi mạng/fetch phải làm job thất bại: nếu coi là cold start,
bước publish sẽ force-push lake mới đè lên snapshot đang có (mất vintage đã tích lũy).

Chạy: python -m logipulse.io.datastore
"""
from __future__ import annotations

import logging
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from logipulse.config import LAKE_DIR, ROOT, setup_logging

log = logging.getLogger("logipulse.datastore")
BRANCH = "data-store"
NO_SUCH_REF = 2  # mã thoát của `git ls-remote --exit-code` khi remote trả lời và không có nhánh


class DataStoreError(RuntimeError):
    pass


def _git(repo: Path, *args: str, ok: tuple[int, ...] = (0,)) -> int:
    r = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode not in ok:
        raise DataStoreError(f"git {args[0]} lỗi ({r.returncode}): {r.stderr.strip()[:300]}")
    return r.returncode


def restore_lake(repo: Path = ROOT, lake: Path = LAKE_DIR, remote: str = "origin") -> bool:
    """True nếu đã khôi phục snapshot, False nếu remote chưa có nhánh data-store."""
    if _git(repo, "ls-remote", "--exit-code", "--heads", remote, BRANCH, ok=(0, NO_SUCH_REF)) == NO_SUCH_REF:
        log.info("%s chưa tồn tại -> lần chạy đầu (cold start)", BRANCH)
        return False
    _git(repo, "fetch", "--depth=1", remote, BRANCH)
    with tempfile.TemporaryDirectory() as tmp:
        store = Path(tmp) / "store"
        _git(repo, "-c", "core.autocrlf=false", "worktree", "add", "--detach", str(store), "FETCH_HEAD")
        try:
            if not (store / "lake").is_dir():
                raise DataStoreError(f"Snapshot {BRANCH} không có thư mục lake/")
            shutil.copytree(store / "lake", lake, dirs_exist_ok=True)
        finally:
            _git(repo, "worktree", "remove", "--force", str(store))
    log.info("Đã khôi phục lake từ %s -> %s", BRANCH, lake)
    return True


def main() -> int:
    setup_logging()
    try:
        restore_lake()
    except DataStoreError as e:
        log.error("%s", e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
