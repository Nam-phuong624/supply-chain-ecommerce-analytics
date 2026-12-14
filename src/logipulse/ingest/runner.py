"""`python run.py ingest`: watermark + revision window + upsert theo (entity_id, date).

Nguồn lỗi -> dừng nguồn đó, ghi lỗi vào reports/pipeline/ingest_status.json, exit code != 0.
KHÔNG bao giờ bịa dữ liệu thay thế.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import time
from pathlib import Path

import pandas as pd

from logipulse.config import REPORTS_DIR, contract, sources_config
from logipulse.ingest import gscpi, portwatch, weather
from logipulse.ingest.http import SourceError
from logipulse.io.lake import max_date, upsert_by_year, write_parquet

log = logging.getLogger(__name__)
SOURCES = ["portwatch_ports", "portwatch_chokepoints", "gscpi", "weather"]


def validate(source: str, df: pd.DataFrame) -> None:
    spec = contract("raw")["sources"][source]
    missing = [c for c in spec["required_columns"] if c not in df.columns]
    if missing:
        raise SourceError(f"{source}: thiếu cột bắt buộc {missing} - schema nguồn có thể đã đổi")
    key = spec["unique_key"]
    if df[key].isna().any().any():
        raise SourceError(f"{source}: khóa {key} có null")


def start_date_for(source: str, watermark: dt.date | None, full: bool) -> dt.date:
    cfg = sources_config()[source]
    base = dt.date.fromisoformat(str(cfg.get("start_date", "2019-01-01")))
    if full or watermark is None:
        return base
    lookback = int(cfg.get("revision_lookback_days", 30))
    return max(base, watermark - dt.timedelta(days=lookback))


def ingest_source(source: str, lake: Path, full: bool, ingested_at: pd.Timestamp) -> dict:
    folder = lake / "raw" / source
    wm = max_date(folder)
    t0 = time.time()
    if source == "gscpi":
        start = None
        df = gscpi.fetch(ingested_at)
        vint = lake / "_vintages" / "gscpi" / f"gscpi_{ingested_at:%Y%m%dT%H%M%S}.parquet"
        write_parquet(df, vint)
    else:
        start = start_date_for(source, wm, full)
        if source == "weather":
            df = weather.fetch(start, ingested_at)
        else:
            df = portwatch.fetch(source, start, ingested_at)
    if df.empty:
        return {"source": source, "status": "success", "rows": 0, "watermark_before": str(wm),
                "watermark_after": str(wm), "fetched_from": str(start), "seconds": round(time.time() - t0, 1)}
    validate(source, df)
    stats = upsert_by_year(folder, df, ["entity_id", "date"])
    after = max_date(folder)
    return {"source": source, "status": "success", "rows": int(len(df)), **stats,
            "watermark_before": str(wm), "watermark_after": str(after), "fetched_from": str(start),
            "seconds": round(time.time() - t0, 1)}


def run_ingest(args: argparse.Namespace) -> int:
    lake = Path(args.lake)
    sources = SOURCES if args.source == "all" else [args.source]
    ingested_at = pd.Timestamp.now(tz="UTC").tz_localize(None).floor("s")
    results = []
    for s in sources:
        try:
            log.info("ingest %s ...", s)
            res = ingest_source(s, lake, args.full, ingested_at)
            log.info("ingest %s: %s", s, res)
        except SourceError as e:
            log.error("ingest %s THẤT BẠI: %s", s, e)
            res = {"source": s, "status": "failed", "error": str(e)}
        except Exception as e:  # noqa: BLE001 - lỗi ngoài dự kiến (schema nguồn đổi...) vẫn phải được ghi lại
            log.exception("ingest %s LỖI NGOÀI DỰ KIẾN", s)
            res = {"source": s, "status": "failed", "error": f"{type(e).__name__}: {e}"}
        results.append(res)
    out = REPORTS_DIR / "pipeline" / "ingest_status.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"ingested_at": ingested_at.isoformat(), "results": results}, indent=2,
                              ensure_ascii=False), encoding="utf-8")
    failed = [r["source"] for r in results if r["status"] != "success"]
    if failed:
        log.error("Nguồn lỗi: %s (không bịa dữ liệu thay thế)", failed)
        return 1
    return 0
