"""Nhật ký lần chạy pipeline: mỗi lần chạy 1 file parquet trong <lake>/_meta/pipeline_run_log/ (dbt đọc -> marts)."""
from __future__ import annotations

import datetime as dt
import uuid
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from logipulse.config import LAKE_DIR

SCHEMA = pa.schema([
    ("run_id", pa.string()), ("started_at", pa.timestamp("us")), ("finished_at", pa.timestamp("us")),
    ("status", pa.string()), ("trigger", pa.string()), ("ops_cutoff_date", pa.date32()),
    ("rows_ingested", pa.int64()), ("rows_generated", pa.int64()), ("steps", pa.string()),
])


def runlog_dir(lake: Path = LAKE_DIR) -> Path:
    return Path(lake) / "_meta" / "pipeline_run_log"


def new_run_id(started_at: dt.datetime) -> str:
    return f"{started_at:%Y%m%dT%H%M%S}-{uuid.uuid4().hex[:6]}"


def append_run(record: dict, lake: Path = LAKE_DIR) -> Path:
    d = runlog_dir(lake)
    d.mkdir(parents=True, exist_ok=True)
    rec = {f.name: record.get(f.name) for f in SCHEMA}
    out = d / f"run-{rec['run_id']}.parquet"
    pq.write_table(pa.Table.from_pylist([rec], schema=SCHEMA), out)
    return out


def has_runs(lake: Path = LAKE_DIR) -> bool:
    d = runlog_dir(lake)
    return d.exists() and any(d.glob("*.parquet"))
