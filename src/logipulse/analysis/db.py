"""Kết nối chỉ-đọc tới warehouse cho notebook/phân tích."""
from __future__ import annotations

import json
import os
from pathlib import Path

import duckdb
import pandas as pd

from logipulse.config import WAREHOUSE_PATH


def db_path() -> Path:
    return Path(os.environ.get("LOGIPULSE_DB_PATH_OVERRIDE", WAREHOUSE_PATH))


def connect(read_only: bool = True) -> duckdb.DuckDBPyConnection:
    return duckdb.connect(str(db_path()), read_only=read_only)


def stable_order(sql: str, con: duckdb.DuckDBPyConnection) -> str:
    """Truy vấn không có ORDER BY cấp ngoài cùng -> sắp theo mọi cột.

    DuckDB chạy đa luồng trả dòng theo thứ tự không cố định, làm lấy mẫu/bootstrap/huấn luyện đổi kết quả giữa
    các lần chạy dù đã cố định seed.
    """
    body = sql.strip().rstrip(";")
    tree = json.loads(con.execute("select json_serialize_sql(?)", [body]).fetchone()[0])
    if tree.get("error"):
        return sql  # không phải SELECT phân tích được -> chạy nguyên văn
    node = tree["statements"][0]["node"]
    if any(m["type"] == "ORDER_MODIFIER" for m in node.get("modifiers", [])):
        return sql
    return f"select * from (\n{body}\n) order by all"


def q(sql: str, params: list | None = None, con: duckdb.DuckDBPyConnection | None = None) -> pd.DataFrame:
    own = con is None
    con = con or connect()
    try:
        return con.execute(stable_order(sql, con), params or []).df()
    finally:
        if own:
            con.close()


def write_table(df: pd.DataFrame, table: str, schema: str = "analytics") -> int:
    """Ghi (thay thế) bảng kết quả phân tích vào warehouse (schema analytics)."""
    con = connect(read_only=False)
    try:
        con.execute(f"create schema if not exists {schema}")
        con.register("_df", df)
        con.execute(f"create or replace table {schema}.{table} as select * from _df")
        con.unregister("_df")
        return len(df)
    finally:
        con.close()


def save_json(obj: dict, rel: str) -> Path:
    """Ghi JSON kết quả vào reports/<rel> (utf-8, số numpy -> python)."""
    import json

    import numpy as np

    from logipulse.config import REPORTS_DIR

    def conv(o):
        if isinstance(o, (np.integer,)):
            return int(o)
        if isinstance(o, (np.floating,)):
            return float(o)
        if isinstance(o, (np.bool_,)):
            return bool(o)
        if isinstance(o, (np.ndarray,)):
            return o.tolist()
        if hasattr(o, "isoformat"):
            return o.isoformat()
        raise TypeError(type(o))

    out = REPORTS_DIR / rel
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(obj, indent=2, ensure_ascii=False, default=conv), encoding="utf-8")
    return out
