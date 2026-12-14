"""Đọc/ghi lake Parquet (raw: phân vùng year=YYYY) + upsert theo khóa giữ vintage mới nhất."""
from __future__ import annotations

import datetime as dt
import logging
import shutil
from pathlib import Path

import duckdb
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

log = logging.getLogger(__name__)


def parquet_glob(folder: Path) -> str:
    return folder.as_posix().rstrip("/") + "/**/*.parquet"


def has_parquet(folder: Path) -> bool:
    return folder.exists() and any(folder.rglob("*.parquet"))


def read_folder(folder: Path, columns: list[str] | None = None, where: str | None = None) -> pd.DataFrame:
    """Đọc toàn bộ parquet trong folder (đệ quy) bằng DuckDB. Trả DataFrame rỗng nếu chưa có."""
    if not has_parquet(folder):
        return pd.DataFrame(columns=columns or [])
    cols = ", ".join(f'"{c}"' for c in columns) if columns else "*"
    sql = f"select {cols} from read_parquet('{parquet_glob(folder)}', union_by_name=true, hive_partitioning=false)"
    if where:
        sql += f" where {where}"
    con = duckdb.connect()
    try:
        return con.execute(sql).df()
    finally:
        con.close()


def write_parquet(df: pd.DataFrame, path: Path, schema: pa.Schema | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    table = pa.Table.from_pandas(df, preserve_index=False, schema=schema)
    tmp = path.with_suffix(".tmp")
    pq.write_table(table, tmp, compression="zstd")
    tmp.replace(path)


def upsert_by_year(folder: Path, new: pd.DataFrame, key: list[str], vintage_col: str = "_ingested_at") -> dict:
    """Upsert `new` vào folder/year=YYYY/part-0.parquet theo `key`, giữ bản có vintage mới nhất.

    Chỉ viết lại các phân vùng năm bị ảnh hưởng. Trả thống kê {inserted, updated, total_rows_touched}.
    """
    if new.empty:
        return {"inserted": 0, "updated": 0, "partitions": []}
    new = new.copy()
    new["date"] = pd.to_datetime(new["date"]).dt.date
    years = sorted({d.year for d in new["date"]})
    inserted = updated = 0
    for y in years:
        part_dir = folder / f"year={y}"
        part = part_dir / "part-0.parquet"
        chunk = new[[d.year == y for d in new["date"]]]
        if part.exists():
            old = pd.read_parquet(part)
            old["date"] = pd.to_datetime(old["date"]).dt.date
            old_keys = set(map(tuple, old[key].astype(str).values))
            new_keys = set(map(tuple, chunk[key].astype(str).values))
            updated += len(old_keys & new_keys)
            inserted += len(new_keys - old_keys)
            merged = pd.concat([old, chunk], ignore_index=True, sort=False)
        else:
            inserted += len(chunk.drop_duplicates(subset=key))
            merged = chunk
        merged = (merged.sort_values(key + [vintage_col])
                  .drop_duplicates(subset=key, keep="last")
                  .sort_values(key)
                  .reset_index(drop=True))
        write_parquet(merged, part)
    return {"inserted": int(inserted), "updated": int(updated), "partitions": years}


def max_date(folder: Path, entity_ids: list[str] | None = None, per_entity_min: bool = False) -> dt.date | None:
    """max(date) của nguồn. per_entity_min=True -> min theo thực thể của max(date) (thực thể chậm nhất)."""
    if not has_parquet(folder):
        return None
    src = f"read_parquet('{parquet_glob(folder)}', union_by_name=true, hive_partitioning=false)"
    filt = ""
    if entity_ids:
        ids = ", ".join(f"'{e}'" for e in entity_ids)
        filt = f" where entity_id in ({ids})"
    con = duckdb.connect()
    try:
        if per_entity_min:
            sql = f"select min(mx), count(*) from (select entity_id, max(date) mx from {src}{filt} group by 1)"
            mx, n = con.execute(sql).fetchone()
            if entity_ids and n < len(entity_ids):
                return None
        else:
            mx = con.execute(f"select max(date) from {src}{filt}").fetchone()[0]
    finally:
        con.close()
    if mx is None:
        return None
    return mx if isinstance(mx, dt.date) else pd.Timestamp(mx).date()


def reset_folder(folder: Path) -> None:
    if folder.exists():
        shutil.rmtree(folder)
