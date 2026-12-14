import datetime as dt
import json

import duckdb

from logipulse.config import DBT_DIR, contract
from logipulse.dq import report, schema_gen
from logipulse.dq.report import build_report
from logipulse.io.runlog import append_run, has_runs, new_run_id


def test_dbt_schema_in_sync_with_contract():
    assert schema_gen.OUT.read_text(encoding="utf-8") == schema_gen.render(), \
        "Chạy: python -m logipulse.dq.schema_gen"


def test_schema_has_tests_for_every_pk_and_fk():
    s = schema_gen.build_schema()
    names = {m["name"] for m in s["models"]}
    assert names == set(contract("marts")["tables"])
    text = schema_gen.render()
    assert text.count("relationships") == sum(len(t.get("fk", {})) for t in contract("marts")["tables"].values())


def test_every_contract_table_has_a_model():
    models = {p.stem for p in (DBT_DIR / "models").rglob("*.sql")}
    for t in contract("marts")["tables"]:
        assert t in models, t
    for t in contract("generated")["tables"]:
        assert f"stg_{t}" in models, t
    for s in contract("raw")["sources"]:
        assert f"stg_{s}" in models, s


def test_runlog_roundtrip(tmp_path):
    assert not has_runs(tmp_path)
    t = dt.datetime(2026, 1, 1, 8, 0)
    append_run({"run_id": new_run_id(t), "started_at": t, "finished_at": t, "status": "success",
                "trigger": "local", "ops_cutoff_date": dt.date(2025, 12, 30), "rows_generated": 5}, tmp_path)
    assert has_runs(tmp_path)
    n = duckdb.connect().execute(f"select count(*) from read_parquet('{(tmp_path / '_meta/pipeline_run_log').as_posix()}/*.parquet')").fetchone()[0]
    assert n == 1


def _mini_wh(path: str = ":memory:"):
    con = duckdb.connect(path)
    for s in ("marts", "staging"):
        con.execute(f"create schema {s}")
    con.execute("create table marts.fct_order as select date '2026-12-01' as order_date")
    con.execute("create table marts.dq_issue_log as select * from (values ('sku_format','fixed'),('sku_format','fixed'),"
                "('missing_carrier','imputed')) v(defect_type, action)")
    con.execute("create table staging.quarantine_order_items as select 1 as x")
    con.execute("create table marts.fct_port_daily as select date '2026-12-01' as date")
    con.execute("create table marts.fct_chokepoint_daily as select date '2026-12-03' as date")
    con.execute("create table marts.fct_gscpi_monthly as select date '2026-11-01' as month_start")
    con.execute("create table marts.fct_weather_daily as select date '2026-11-01' as date")
    return con


def test_dq_report_keys_and_freshness():
    rep = build_report(_mini_wh(), today=dt.date(2026, 12, 14))
    for k in ("generated_at", "ops_cutoff_date", "issues_by_type", "quarantined_rows", "freshness", "row_counts"):
        assert k in rep
    assert rep["issues_by_type"] == {"missing_carrier": 1, "sku_format": 2}
    assert rep["freshness"]["portwatch_chokepoints"]["status"] == "ok"
    assert rep["freshness"]["weather"]["status"] == "stale"   # trễ 43 ngày > 10
    assert rep["ops_cutoff_date"] == "2026-12-01"


def test_dq_reads_the_same_warehouse_as_build(tmp_path, monkeypatch):
    db = tmp_path / "other.duckdb"
    _mini_wh(str(db)).close()
    monkeypatch.setenv("LOGIPULSE_DB_PATH_OVERRIDE", str(db))
    monkeypatch.setattr(report, "REPORTS_DIR", tmp_path)
    assert report.run_dq() == 0
    rep = json.loads((tmp_path / "dq" / "dq_report.json").read_text(encoding="utf-8"))
    assert rep["ops_cutoff_date"] == "2026-12-01" and rep["issues_total"] == 3


def test_dq_without_warehouse_fails_cleanly(tmp_path, monkeypatch):
    monkeypatch.setenv("LOGIPULSE_DB_PATH_OVERRIDE", str(tmp_path / "missing.duckdb"))
    monkeypatch.setattr(report, "REPORTS_DIR", tmp_path)
    assert report.run_dq() == 1
    assert not (tmp_path / "dq").exists()
