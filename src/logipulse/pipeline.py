"""Pipeline end-to-end incremental: ingest -> generate -> build -> dq -> analyze(light) -> export -> log.

Mỗi bước được bấm giờ và ghi trạng thái; bước lỗi dừng pipeline (các bước sau = skipped). Luôn ghi
reports/pipeline/last_run.json và 1 dòng vào <lake>/_meta/pipeline_run_log (kể cả khi thất bại), rồi build lại
model marts.pipeline_run_log để bảng phản ánh ngay lần chạy này.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import time
from collections.abc import Callable
from pathlib import Path

from logipulse.config import LAKE_DIR, REPORTS_DIR
from logipulse.io.runlog import append_run, new_run_id

log = logging.getLogger("logipulse.pipeline")


class StepFailed(RuntimeError):
    pass


def _ns(**kw) -> argparse.Namespace:
    return argparse.Namespace(**kw)


def step_ingest(ctx: dict) -> dict:
    from logipulse.ingest.runner import run_ingest

    rc = run_ingest(_ns(source="all", lake=str(ctx["lake"]), full=ctx["full"]))
    st = json.loads((REPORTS_DIR / "pipeline" / "ingest_status.json").read_text(encoding="utf-8"))
    rows = sum(int(r.get("rows_new", r.get("rows", 0)) or 0) for r in st["results"])
    ctx["rows_ingested"] = rows
    if rc != 0:
        raise StepFailed(f"ingest exit {rc}: {[r['source'] for r in st['results'] if r['status'] != 'success']}")
    return {"rows": rows}


def step_generate(ctx: dict) -> dict:
    from logipulse.generator.runner import generate
    from logipulse.generator.writer import current_last_date

    last = current_last_date(ctx["lake"])
    ctx["incremental"] = last is not None and not ctx["full"]
    start = None if ctx["incremental"] else dt.date(2022, 1, 1)
    s = generate(ctx["lake"], ctx["lake"], start, None, None)
    (REPORTS_DIR / "pipeline" / "generate_status.json").write_text(json.dumps(s, indent=2, ensure_ascii=False), encoding="utf-8")
    ctx["ops_cutoff_date"] = s["ops_cutoff_date"]
    ctx["rows_generated"] = int(sum(s["rows"].values()))
    return {"rows": ctx["rows_generated"], "days_generated": int(s["days_generated"]), "range": [s["start"], s["end"]]}


def step_build(ctx: dict) -> dict:
    from logipulse.build import run_dbt

    rc = run_dbt("build", None, ["--full-refresh"] if ctx["full"] else None)
    if rc != 0:
        raise StepFailed(f"dbt build exit {rc}")
    return {}


def step_dq(ctx: dict) -> dict:
    from logipulse.dq.report import run_dq

    rc = run_dq()
    rep = json.loads((REPORTS_DIR / "dq" / "dq_report.json").read_text(encoding="utf-8"))
    ctx["freshness"] = {k: v.get("max_date") for k, v in rep["freshness"].items()}
    stale = [k for k, v in rep["freshness"].items() if v["status"] != "ok"]
    if rc != 0 or stale:
        raise StepFailed(f"freshness/DQ lỗi: {stale}")
    return {"rows": int(rep["issues_total"]), "quarantined": int(sum(rep["quarantined_rows"].values()))}


def step_analyze(ctx: dict) -> dict:
    """Bản nhẹ: tính lại KPI chuẩn (expected_kpis.csv). Notebook nặng chạy bằng `run.py analyze --phase N`."""
    import duckdb

    from logipulse.analysis import kpis
    from logipulse.build import db_path

    con = duckdb.connect(str(db_path()), read_only=True)
    try:
        df = kpis.write(con)
    finally:
        con.close()
    return {"rows": int(len(df)), "mode": "light (KPI)"}


def step_export(ctx: dict) -> dict:
    import duckdb

    from logipulse.build import db_path
    from logipulse.export.powerbi import export_all

    con = duckdb.connect(str(db_path()), read_only=True)
    try:
        m = export_all(con)
    finally:
        con.close()
    return {"rows": int(sum(t["rows"] for t in m["tables"].values())), "tables": len(m["tables"])}


STEPS: list[tuple[str, Callable[[dict], dict]]] = [
    ("ingest", step_ingest), ("generate", step_generate), ("build", step_build), ("dq", step_dq),
    ("analyze", step_analyze), ("export", step_export),
]


def run_steps(ctx: dict, steps: list[tuple[str, Callable[[dict], dict]]]) -> tuple[str, list[dict]]:
    out, status = [], "success"
    for name, fn in steps:
        if status != "success":
            out.append({"name": name, "status": "skipped", "seconds": 0.0})
            continue
        t0 = time.time()
        log.info("== bước %s", name)
        try:
            info = fn(ctx) or {}
            out.append({"name": name, "status": "success", "seconds": round(time.time() - t0, 1), **info})
        except Exception as e:  # noqa: BLE001 - ghi lỗi vào nhật ký rồi dừng các bước sau
            log.exception("bước %s lỗi", name)
            out.append({"name": name, "status": "failed", "seconds": round(time.time() - t0, 1), "error": f"{type(e).__name__}: {e}"})
            status = "failed"
    return status, out


def run_pipeline(args: argparse.Namespace) -> int:
    lake = Path(getattr(args, "lake", None) or LAKE_DIR)
    started = dt.datetime.now(dt.UTC).replace(microsecond=0)
    ctx = {"lake": lake, "full": bool(getattr(args, "full", False)), "incremental": None, "rows_ingested": None,
           "rows_generated": None, "ops_cutoff_date": None, "freshness": {}}
    steps = [s for s in STEPS if not (args.skip_analyze and s[0] == "analyze")]
    status, results = run_steps(ctx, steps)
    finished = dt.datetime.now(dt.UTC).replace(microsecond=0)
    run_id = new_run_id(started)
    rec = {"run_id": run_id, "started_at": started.isoformat(), "finished_at": finished.isoformat(), "status": status,
           "trigger": args.trigger, "incremental": ctx["incremental"], "ops_cutoff_date": ctx["ops_cutoff_date"],
           "steps": results, "freshness": ctx["freshness"], "seconds": (finished - started).total_seconds()}
    out = REPORTS_DIR / "pipeline"
    out.mkdir(parents=True, exist_ok=True)
    (out / "last_run.json").write_text(json.dumps(rec, indent=2, ensure_ascii=False), encoding="utf-8")
    append_run({"run_id": run_id, "started_at": started.replace(tzinfo=None), "finished_at": finished.replace(tzinfo=None),
                "status": status, "trigger": args.trigger,
                "ops_cutoff_date": dt.date.fromisoformat(ctx["ops_cutoff_date"]) if ctx["ops_cutoff_date"] else None,
                "rows_ingested": ctx["rows_ingested"], "rows_generated": ctx["rows_generated"],
                "steps": ",".join(f"{s['name']}:{s['status']}" for s in results)}, lake)
    if status == "success":
        from logipulse.build import run_dbt

        if run_dbt("build", ["pipeline_run_log"]) != 0:
            log.error("Không cập nhật được marts.pipeline_run_log - bảng chưa phản ánh lần chạy %s", run_id)
            return 1
    log.info("Pipeline %s (%s, %.0fs) -> reports/pipeline/last_run.json", status, run_id, rec["seconds"])
    return 0 if status == "success" else 1
