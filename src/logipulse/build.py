"""`run.py build`: chạy dbt (DuckDB) với đường dẫn tuyệt đối cho lake/reference/warehouse."""
from __future__ import annotations

import argparse
import json
import logging
import os
import time
from pathlib import Path

from logipulse.config import DBT_DIR, LAKE_DIR, REF_DIR, WAREHOUSE_PATH
from logipulse.io.runlog import has_runs

log = logging.getLogger(__name__)

STAGE_SELECT = {
    # Phase 3: staging + nhật ký lỗi (dq_issue_log được xây cùng staging)
    "staging": ["staging", "dq_issue_log"],
    "all": None,
}


def dbt_vars() -> dict:
    """Đường dẫn tuyệt đối cho dbt; LOGIPULSE_LAKE_ROOT cho phép trỏ lake khác (kiểm thử)."""
    lake = Path(os.environ.get("LOGIPULSE_LAKE_ROOT", LAKE_DIR))
    return {"lake_root": lake.resolve().as_posix(), "ref_root": REF_DIR.resolve().as_posix(),
            "has_runlog": has_runs(lake)}


def db_path() -> Path:
    return Path(os.environ.get("LOGIPULSE_DB_PATH_OVERRIDE", WAREHOUSE_PATH))


def run_dbt(command: str, select: list[str] | None = None, extra: list[str] | None = None) -> int:
    """Gọi dbt trong tiến trình (dbtRunner). Trả 0 nếu thành công."""
    from dbt.cli.main import dbtRunner

    db = db_path()
    db.parent.mkdir(parents=True, exist_ok=True)
    os.environ["LOGIPULSE_DB_PATH"] = db.resolve().as_posix()
    args = [*command.split(), "--project-dir", str(DBT_DIR), "--profiles-dir", str(DBT_DIR),
            "--vars", json.dumps(dbt_vars())]
    if select:
        args += ["--select", *select]
    args += extra or []
    t0 = time.time()
    try:
        res = dbtRunner().invoke(args)
    finally:
        _release_duckdb()
    log.info("dbt %s %s -> %s (%.0fs)", command, " ".join(select or ["<all>"]),
             "OK" if res.success else "FAILED", time.time() - t0)
    if res.exception:
        log.error("dbt exception: %s", res.exception)
    return 0 if res.success else 1


def _release_duckdb() -> None:
    """dbt-duckdb giữ kết nối ở mức lớp sau khi chạy trong tiến trình -> đóng để bước sau (dq/export) mở được file."""
    try:
        from dbt.adapters.duckdb.connections import DuckDBConnectionManager

        DuckDBConnectionManager.close_all_connections()
    except Exception as e:  # noqa: BLE001 - chỉ là dọn dẹp
        log.warning("Không đóng được kết nối dbt-duckdb: %s", e)


def run_build(args: argparse.Namespace) -> int:
    extra = ["--full-refresh"] if getattr(args, "full_refresh", False) else []
    return run_dbt("build", STAGE_SELECT[args.stage], extra)
