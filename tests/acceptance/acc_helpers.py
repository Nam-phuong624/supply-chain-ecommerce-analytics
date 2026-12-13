"""Hàm tiện ích cho kiểm thử nghiệm thu. FILE KHÓA (LOCKED)."""
from __future__ import annotations

import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
LAKE = ROOT / "data" / "lake"
RAW = LAKE / "raw"
GEN = LAKE / "generated"
DB_PATH = ROOT / "data" / "warehouse" / "logipulse.duckdb"
REPORTS = ROOT / "reports"
EXPORTS = ROOT / "exports" / "powerbi"
REF = ROOT / "config" / "reference"
TODAY = dt.date.today()

TYPE_FAMILIES = {
    "string": ("VARCHAR", "STRING", "TEXT", "UUID"),
    "int": ("TINYINT", "SMALLINT", "INTEGER", "BIGINT", "HUGEINT", "UTINYINT", "USMALLINT", "UINTEGER", "UBIGINT", "INT"),
    "float": ("FLOAT", "DOUBLE", "DECIMAL", "REAL", "TINYINT", "SMALLINT", "INTEGER", "BIGINT", "HUGEINT", "INT"),
    "number": ("FLOAT", "DOUBLE", "DECIMAL", "REAL", "TINYINT", "SMALLINT", "INTEGER", "BIGINT", "HUGEINT", "INT"),
    "bool": ("BOOLEAN",),
    "date": ("DATE",),
    "timestamp": ("TIMESTAMP", "TIMESTAMP WITH TIME ZONE", "TIMESTAMPTZ", "TIMESTAMP_NS", "TIMESTAMP_MS", "TIMESTAMP_S", "DATETIME"),
}


def type_ok(family: str, duck_type: str) -> bool:
    t = duck_type.upper()
    return any(t == a or t.startswith(a + "(") for a in TYPE_FAMILIES[family])


def load_yaml(rel: str) -> dict:
    return yaml.safe_load((ROOT / rel).read_text(encoding="utf-8"))


def load_csv(name: str):
    import pandas as pd
    return pd.read_csv(REF / name)


def read_json(rel: str) -> dict:
    p = ROOT / rel
    assert p.exists(), f"Thiếu file {rel}"
    return json.loads(p.read_text(encoding="utf-8"))


def parquet_glob(folder: Path) -> str:
    return (folder.as_posix().rstrip("/") + "/**/*.parquet")


def has_parquet(folder: Path) -> bool:
    return folder.exists() and any(folder.rglob("*.parquet"))


def run_cli(*args: str, timeout: int = 3600) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "run.py", *args], cwd=ROOT, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=timeout)


def lake_view(con, folder: Path) -> str:
    """Trả về biểu thức SQL đọc toàn bộ parquet trong folder."""
    return f"read_parquet('{parquet_glob(folder)}', union_by_name=true, hive_partitioning=false)"


def table_columns(con, schema: str, table: str) -> dict[str, str]:
    rows = con.execute(
        "select column_name, data_type from information_schema.columns where table_schema=? and table_name=?",
        [schema, table]).fetchall()
    return {r[0]: r[1] for r in rows}


def ops_cutoff_date(con) -> dt.date:
    v = con.execute("select max(order_date_key) from marts.fct_order").fetchone()[0]
    return dt.datetime.strptime(str(v), "%Y%m%d").date()


def check_contract_table(con, contract: dict, table: str) -> None:
    """Kiểm tra 1 bảng theo contract (cột, kiểu, PK, accepted, range). Dùng cho marts/analytics."""
    schema = contract["schema"]
    spec = contract["tables"][table]
    have = table_columns(con, schema, table)
    assert have, f"Thiếu bảng {schema}.{table}"
    for col, cs in spec["columns"].items():
        assert col in have, f"{schema}.{table}: thiếu cột {col}"
        assert type_ok(cs["type"], have[col]), f"{schema}.{table}.{col}: {have[col]} không thuộc {cs['type']}"
    pk = ", ".join(spec["pk"])
    n, nd = con.execute(f"select count(*), count(distinct ({pk})) from {schema}.{table}").fetchone()
    assert n > 0, f"{schema}.{table} rỗng"
    assert n == nd, f"{schema}.{table}: PK ({pk}) không duy nhất"
    for c, vals in spec.get("accepted", {}).items():
        got = {r[0] for r in con.execute(f"select distinct {c} from {schema}.{table} where {c} is not null").fetchall()}
        assert got <= set(vals), f"{schema}.{table}.{c} ngoài danh sách: {got - set(vals)}"
    for c, (lo, hi) in spec.get("range", {}).items():
        bad = con.execute(f"select count(*) from {schema}.{table} where {c} < ? or {c} > ?", [lo, hi]).fetchone()[0]
        assert bad == 0, f"{schema}.{table}.{c} ngoài [{lo}, {hi}]"


def executed_notebooks(prefix: str):
    import json as _json
    nbs = sorted((REPORTS / "notebooks").glob(f"{prefix}_*.ipynb"))
    out = []
    for nb in nbs:
        data = _json.loads(nb.read_text(encoding="utf-8"))
        code = [c for c in data["cells"] if c["cell_type"] == "code"]
        errs = [o for c in code for o in c.get("outputs", []) if o.get("output_type") == "error"]
        out.append((nb.name, len(code), bool(errs), any(c.get("outputs") for c in code)))
    return out
