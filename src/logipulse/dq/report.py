"""`run.py dq`: báo cáo chất lượng dữ liệu + độ tươi nguồn -> reports/dq/dq_report.json."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import logging

import duckdb

from logipulse.build import db_path
from logipulse.config import REPORTS_DIR, contract

log = logging.getLogger(__name__)

FRESH_SQL = {
    "portwatch_ports": "select max(date) from marts.fct_port_daily",
    "portwatch_chokepoints": "select max(date) from marts.fct_chokepoint_daily",
    "gscpi": "select max(month_start) from marts.fct_gscpi_monthly",
    "weather": "select max(date) from marts.fct_weather_daily",
}


def build_report(con: duckdb.DuckDBPyConnection, today: dt.date | None = None) -> dict:
    today = today or dt.date.today()
    raw_c = contract("raw")["sources"]
    cutoff = con.execute("select max(order_date) from marts.fct_order").fetchone()[0]
    issues = dict(con.execute("select defect_type, count(*) from marts.dq_issue_log group by 1 order by 1").fetchall())
    actions = dict(con.execute("select action, count(*) from marts.dq_issue_log group by 1 order by 1").fetchall())
    quarantined = {"order_items": con.execute("select count(*) from staging.quarantine_order_items").fetchone()[0]}
    freshness = {}
    for src, sql in FRESH_SQL.items():
        mx = con.execute(sql).fetchone()[0]
        lag = (today - mx).days if mx else None
        limit = int(raw_c[src]["max_date_min_lag_days"])
        freshness[src] = {"max_date": str(mx) if mx else None, "lag_days": lag, "max_allowed_lag_days": limit,
                          "status": "ok" if lag is not None and lag <= limit else "stale"}
    tables = con.execute("""select table_schema, table_name from information_schema.tables
                            where table_schema in ('staging', 'marts', 'analytics') order by 1, 2""").fetchall()
    row_counts = {f"{s}.{t}": con.execute(f'select count(*) from "{s}"."{t}"').fetchone()[0] for s, t in tables}
    return {
        "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
        "ops_cutoff_date": str(cutoff),
        "issues_by_type": issues,
        "issues_by_action": actions,
        "issues_total": int(sum(issues.values())),
        "quarantined_rows": quarantined,
        "freshness": freshness,
        "row_counts": row_counts,
    }


def run_dq(args: argparse.Namespace | None = None) -> int:
    db = db_path()
    if not db.exists():
        log.error("Chưa có warehouse %s - chạy `run.py build` trước", db)
        return 1
    con = duckdb.connect(str(db), read_only=True)
    try:
        rep = build_report(con)
    finally:
        con.close()
    out = REPORTS_DIR / "dq"
    out.mkdir(parents=True, exist_ok=True)
    (out / "dq_report.json").write_text(json.dumps(rep, indent=2, ensure_ascii=False), encoding="utf-8")
    stale = [k for k, v in rep["freshness"].items() if v["status"] != "ok"]
    log.info("DQ: %d lỗi phát hiện, %d dòng cách ly, nguồn cũ: %s", rep["issues_total"],
             sum(rep["quarantined_rows"].values()), stale or "không")
    return 0
