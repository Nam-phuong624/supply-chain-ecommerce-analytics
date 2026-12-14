"""Chạy trực tiếp macro dbt/macros/lake.sql trên DuckDB (không cần lake)."""
import datetime as dt

import duckdb
import jinja2
import pytest

from logipulse.config import DBT_DIR

MACROS = (DBT_DIR / "macros" / "lake.sql").read_text(encoding="utf-8")


def _eval(macro: str, value: str | None):
    sql = jinja2.Environment().from_string(MACROS + "{{ " + macro + "('v') }}").render().strip()
    con = duckdb.connect()
    try:
        return con.execute(f"select {sql} from (select cast(? as varchar) as v)", [value]).fetchone()[0]
    finally:
        con.close()


@pytest.mark.parametrize(("raw", "local"), [
    ("2024-01-01T10:00:00+07:00", dt.datetime(2024, 1, 1, 10, 0)),
    ("2024-01-01T10:00:00", dt.datetime(2024, 1, 1, 17, 0)),       # thiếu múi giờ -> UTC
    ("2024-01-01T10:00:00Z", dt.datetime(2024, 1, 1, 17, 0)),
    ("2024-01-01T10:00:00+08:00", dt.datetime(2024, 1, 1, 9, 0)),
    ("2024-01-01T10:00:00+05:30", dt.datetime(2024, 1, 1, 11, 30)),
    ("2024-01-01T20:00:00-05:00", dt.datetime(2024, 1, 2, 8, 0)),
    (None, None),
])
def test_to_vn_ts(raw, local):
    assert _eval("to_vn_ts", raw) == local


def test_has_no_tz():
    assert _eval("has_no_tz", "2024-01-01T10:00:00") is True
    assert _eval("has_no_tz", "2024-01-01T10:00:00+07:00") is False


@pytest.mark.parametrize("raw", ["sku-00001", " SKU-00001 ", "Sku- 00001", "SKU-00001\t"])
def test_clean_sku(raw):
    assert _eval("clean_sku", raw) == "SKU-00001"
