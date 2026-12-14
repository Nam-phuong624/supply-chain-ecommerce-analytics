"""`run.py generate`: cold start / tiếp tục / chạy lại idempotent tới ops_cutoff_date.

Quy tắc:
- Không --start: tiếp tục từ state hiện tại (ngày sau last_date); lake trống -> cold start tại ops_history_start.
- Có --start S: xóa output có _batch_date >= S, khôi phục snapshot S-1 (nếu có) hoặc cold start tại S khi lake không
  còn output nào trước S; nếu còn thì báo lỗi, không xóa gì. Cùng seed + cùng khoảng ngày => kết quả giống hệt (RNG theo ngày, khóa băm theo bản ghi).
- --end mặc định = ops_cutoff_date (min max-date của các nguồn vĩ mô bắt buộc); không bao giờ vượt quá.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import time
from pathlib import Path

from logipulse.config import CONFIG_DIR, LAKE_DIR, REPORTS_DIR, load_yaml
from logipulse.generator import entities as E
from logipulse.generator import writer as W
from logipulse.generator.macro import load_signals, ops_cutoff_date
from logipulse.generator.sim import Sim
from logipulse.io.runlog import append_run, new_run_id

log = logging.getLogger(__name__)


def generator_config() -> dict:
    return load_yaml(CONFIG_DIR / "generator.yaml")


def generate(lake: Path, macro_lake: Path, start: dt.date | None, end: dt.date | None, seed: int | None) -> dict:
    cfg = generator_config()
    seed = int(cfg["meta"]["seed"] if seed is None else seed)
    lake, macro_lake = Path(lake), Path(macro_lake)
    cutoff = ops_cutoff_date(macro_lake)
    end = min(end or cutoff, cutoff)
    hist0 = dt.date.fromisoformat(cfg["meta"]["ops_history_start"])

    state = None
    if start is None:
        last = W.current_last_date(lake)
        if last is not None and W.has_output(lake):
            start = last + dt.timedelta(days=1)
            state = W.load_state(lake)
        else:
            start = hist0
    else:
        prev = W.load_state(lake, start - dt.timedelta(days=1)) if W.has_output(lake) else None
        if prev is None:
            cur_last = W.current_last_date(lake)
            if cur_last is not None and cur_last == start - dt.timedelta(days=1):
                prev = W.load_state(lake)
        state = prev
    if state is not None and state["seed"] != seed:
        raise RuntimeError(f"Seed {seed} khác seed của state ({state['seed']}); dùng --start để sinh lại từ đầu")

    if state is None and W.has_output_before(lake, start):
        usable = [str(d + dt.timedelta(days=1)) for d in W.snapshot_dates(lake) if d < start]
        raise RuntimeError(
            f"Không có snapshot state ngày {start - dt.timedelta(days=1)} nhưng lake đã có dữ liệu trước {start}: "
            f"cold start sẽ xóa lịch sử đó nên bị từ chối. Dùng --start là một trong {usable[-5:]}, "
            f"hoặc {hist0} để sinh lại toàn bộ.")
    W.delete_from(lake, start)
    W.reset_state_after(lake, start)
    if state is None:  # cold start: không giữ lại output cũ (tránh trộn 2 lịch sử)
        W.delete_from(lake, dt.date(1900, 1, 1))
        snaps = W.state_dir(lake)
        if snaps.exists():
            import shutil
            shutil.rmtree(snaps, ignore_errors=True)

    if start > end:
        log.info("Không có ngày mới để sinh (start=%s > end=%s)", start, end)
        return {"start": str(start), "end": str(end), "days_generated": 0, "rows": {}, "seed": seed,
                "ops_cutoff_date": str(cutoff)}

    t0 = time.time()
    refs = E.load_refs()
    cat = E.build_catalog(seed, cfg["scale"], refs)
    div = cfg["inbound"]["diversion"]
    macro = load_signals(macro_lake, float(div["enter_threshold"]), float(div["exit_threshold"]))
    writer = W.Writer(lake, start, end)
    sim = Sim(cfg, refs, cat, macro, seed, state, writer)
    if state is None:
        log.info("Cold start tại %s (seed=%s)", start, seed)
        sim.day_mf = []
        sim.touched = {k: set() for k in ("orders", "parcels", "ships", "pos")}
        sim.received_today = sim.shipped_today = sim.adjust_today = None
        sim.cold_start(start)
    d = start
    n = 0
    while d <= end:
        sim.step(d)
        n += 1
        if d.month != (d + dt.timedelta(days=1)).month or d == end:
            writer.flush()
            W.save_state(lake, sim.S, d)
            log.info("  %s xong (%d ngày, %.0fs)", d, n, time.time() - t0)
        d += dt.timedelta(days=1)
    writer.flush()
    W.compact_closed_months(lake, end)
    summary = {"start": str(start), "end": str(end), "days_generated": n, "seed": seed,
               "rows": dict(writer.rows_written), "seconds": round(time.time() - t0, 1),
               "ops_cutoff_date": str(cutoff)}
    log.info("Sinh xong %s..%s: %d ngày, %.0fs", start, end, n, time.time() - t0)
    return summary


def run_generate(args: argparse.Namespace) -> int:
    start = dt.date.fromisoformat(args.start) if args.start else None
    end = dt.date.fromisoformat(args.end) if args.end else None
    started = dt.datetime.now().replace(microsecond=0)
    summary = generate(Path(args.lake), Path(args.macro_lake), start, end, args.seed)
    default_lake = Path(args.lake).resolve() == LAKE_DIR.resolve()
    if default_lake and not getattr(args, "_in_pipeline", False):
        out = REPORTS_DIR / "pipeline"
        out.mkdir(parents=True, exist_ok=True)
        (out / "generate_status.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
        append_run({"run_id": new_run_id(started), "started_at": started,
                    "finished_at": dt.datetime.now().replace(microsecond=0), "status": "success",
                    "trigger": "backfill" if start is not None else "local",
                    "ops_cutoff_date": dt.date.fromisoformat(summary["ops_cutoff_date"]),
                    "rows_ingested": None, "rows_generated": int(sum(summary["rows"].values())),
                    "steps": "generate"})
    return 0
