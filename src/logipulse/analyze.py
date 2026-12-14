"""`run.py analyze --phase N`: tính KPI (Phase 5) và thực thi notebook phân tích bằng papermill.

Notebook nguồn: analysis/notebooks/0N_*.ipynb -> reports/notebooks/0N_*.ipynb (giữ output).
"""
from __future__ import annotations

import argparse
import logging
import os
import time

from logipulse.config import REPORTS_DIR, ROOT

log = logging.getLogger(__name__)
NB_SRC = ROOT / "analysis" / "notebooks"
NB_OUT = REPORTS_DIR / "notebooks"


def execute_notebooks(phase: int, only: list[str] | None = None) -> int:
    import papermill as pm

    NB_OUT.mkdir(parents=True, exist_ok=True)
    (REPORTS_DIR / "figures").mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("MPLBACKEND", "Agg")
    nbs = sorted(NB_SRC.glob(f"{phase:02d}_*.ipynb"))
    if only:
        nbs = [p for p in nbs if p.stem in only]
    if not nbs:
        log.error("Không có notebook %02d_*.ipynb trong %s", phase, NB_SRC)
        return 1
    failed = []
    for nb in nbs:
        t0 = time.time()
        try:
            pm.execute_notebook(str(nb), str(NB_OUT / nb.name), cwd=str(ROOT), kernel_name="python3",
                                progress_bar=False, log_output=False)
            log.info("  ✓ %s (%.0fs)", nb.name, time.time() - t0)
        except Exception as e:  # noqa: BLE001 - ghi lỗi từng notebook, tiếp tục các notebook khác
            log.error("  ✗ %s: %s", nb.name, str(e).splitlines()[0] if str(e) else e)
            failed.append(nb.name)
    return 1 if failed else 0


def run_analyze(args: argparse.Namespace) -> int:
    phase = int(args.phase)
    rc = 0
    if phase == 5:
        from logipulse.analysis import kpis
        from logipulse.analysis.db import connect

        con = connect()
        try:
            kpis.write(con)
        finally:
            con.close()
    rc |= execute_notebooks(phase, getattr(args, "only", None))
    from logipulse.analysis.plotting import compile_findings

    titles = {5: "Phase 5 - Phát hiện EDA", 6: "Phase 6 - Phát hiện nhân quả & khách hàng",
              7: "Phase 7 - Phát hiện nâng cao"}
    out = compile_findings(phase, titles[phase])
    if phase == 6:
        from logipulse.analysis.plotting import compile_params

        log.info("Tham số ước lượng -> %s", compile_params().relative_to(ROOT))
    log.info("Tổng hợp phát hiện -> %s", out.relative_to(ROOT))
    return rc
