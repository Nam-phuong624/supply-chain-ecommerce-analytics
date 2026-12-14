"""run.py export trên warehouse mini có đủ bảng theo contract."""
import argparse
import datetime as dt
import json

import duckdb
import pytest

from logipulse.export import powerbi


@pytest.fixture
def warehouse(tmp_path, monkeypatch):
    db = tmp_path / "wh.duckdb"
    con = duckdb.connect(str(db))
    for schema, table, _ in powerbi.export_tables():
        con.execute(f"create schema if not exists {schema}")
        con.execute(f"create table {schema}.{table} as select timestamp '2026-12-01 10:00' as order_ts_local")
    con.close()
    monkeypatch.setenv("LOGIPULSE_DB_PATH_OVERRIDE", str(db))
    return db


def test_export_writes_every_table_and_manifest(warehouse, tmp_path):
    out = tmp_path / "out"
    con = duckdb.connect(str(warehouse), read_only=True)
    m = powerbi.export_all(con, out)
    con.close()
    names = {n for _, _, n in powerbi.export_tables()}
    assert {p.stem for p in out.glob("*.parquet")} == names == set(m["tables"])
    assert m["ops_cutoff_date"] == str(dt.date(2026, 12, 1))
    assert json.loads((out / "_manifest.json").read_text(encoding="utf-8"))["tables"]["fct_order"]["rows"] == 1


def test_export_removes_stale_parquet(warehouse, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    (out / "fct_removed_table.parquet").write_bytes(b"old")
    (out / "fct_order.parquet.tmp").write_bytes(b"old")
    (out / "notes.txt").write_text("giữ lại", encoding="utf-8")
    con = duckdb.connect(str(warehouse), read_only=True)
    powerbi.export_all(con, out)
    con.close()
    assert not (out / "fct_removed_table.parquet").exists() and not (out / "fct_order.parquet.tmp").exists()
    assert (out / "notes.txt").exists()


def test_export_without_warehouse_fails_cleanly(tmp_path, monkeypatch):
    monkeypatch.setenv("LOGIPULSE_DB_PATH_OVERRIDE", str(tmp_path / "missing.duckdb"))
    assert powerbi.run_export(argparse.Namespace()) == 1
