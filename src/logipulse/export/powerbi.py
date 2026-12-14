"""Xuất marts + analytics ra Parquet cho Power BI (exports/powerbi/) kèm _manifest.json và expected_kpis.csv."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
from pathlib import Path

import duckdb
import yaml

from logipulse.build import db_path
from logipulse.config import ROOT

log = logging.getLogger("logipulse.export")

EXPORT_DIR = ROOT / "exports" / "powerbi"
SKIP_MARTS = {"pipeline_run_log"}


def export_tables() -> list[tuple[str, str, str]]:
    """(schema, bảng nguồn, tên file) cho mọi bảng marts (trừ pipeline_run_log) + analytics_<bảng>."""
    marts = yaml.safe_load((ROOT / "contracts" / "marts_contract.yml").read_text(encoding="utf-8"))["tables"]
    ana = yaml.safe_load((ROOT / "contracts" / "analytics_contract.yml").read_text(encoding="utf-8"))["tables"]
    out = [("marts", t, t) for t in marts if t not in SKIP_MARTS]
    out += [("analytics", t, f"analytics_{t}") for t in ana]
    return out


def lock_fingerprint() -> str:
    p = ROOT / "gates" / "LOCK"
    return p.read_text(encoding="utf-8").split()[0] if p.exists() else "unknown"


def export_all(con: duckdb.DuckDBPyConnection, out_dir: Path = EXPORT_DIR) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    tables = {}
    for schema, src, name in export_tables():
        path = out_dir / f"{name}.parquet"
        tmp = path.with_suffix(".parquet.tmp")
        con.execute(f"copy (select * from {schema}.{src}) to '{tmp.as_posix()}' (format parquet, compression zstd)")
        tmp.replace(path)
        n = con.execute(f"select count(*) from read_parquet('{path.as_posix()}')").fetchone()[0]
        tables[name] = {"rows": int(n), "source": f"{schema}.{src}", "bytes": path.stat().st_size}
        log.info("  %-40s %10d dòng", name, n)
    for f in [*out_dir.glob("*.parquet"), *out_dir.glob("*.parquet.tmp")]:  # bảng đã bỏ khỏi contract / ghi dở
        if f.name.endswith(".tmp") or f.stem not in tables:
            f.unlink()
            log.warning("Xóa file xuất cũ: %s", f.name)
    cutoff = None
    try:
        cutoff = con.execute("select max(order_ts_local)::date from marts.fct_order").fetchone()[0]
    except duckdb.Error:
        pass
    manifest = {"generated_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
                "ops_cutoff_date": str(cutoff) if cutoff else None, "lock": lock_fingerprint(),
                "format": "parquet/zstd", "tables": tables}
    (out_dir / "_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return manifest


def run_export(args: argparse.Namespace) -> int:
    from logipulse.analysis import kpis

    db = db_path()
    if not db.exists():
        log.error("Chưa có warehouse %s - chạy `run.py build` trước", db)
        return 1
    con = duckdb.connect(str(db), read_only=True)
    try:
        m = export_all(con)
        kpis.write(con)
    finally:
        con.close()
    log.info("Xuất %d bảng -> %s (cutoff %s)", len(m["tables"]), EXPORT_DIR.relative_to(ROOT), m["ops_cutoff_date"])
    return 0
