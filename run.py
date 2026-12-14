"""LogiPulse VN - CLI điều phối duy nhất (thay cho Makefile, chạy được trên Windows/Linux).

Hợp đồng CLI (tên subcommand + tham số) được kiểm thử nghiệm thu dựa vào -> KHÔNG đổi tên/ý nghĩa.
Claude Code triển khai phần thân trong src/logipulse/commands.py (mỗi subcommand = 1 hàm cùng tên).
"""
from __future__ import annotations

import argparse
import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
# ROOT cho package gates/, src cho logipulse (cả khi run.py được import, không chỉ khi chạy trực tiếp).
for _path in (ROOT, ROOT / "src"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

PHASE_OF = {"ingest": 1, "generate": 2, "build": 3, "dq": 4, "analyze": 5, "export": 8, "pipeline": 9, "docs": 10}


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="run.py", description="LogiPulse VN pipeline CLI")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("ingest", help="Kéo dữ liệu vĩ mô thật (incremental + revision window)")
    s.add_argument("--source", default="all", choices=["all", "portwatch_ports", "portwatch_chokepoints", "gscpi", "weather"])
    s.add_argument("--lake", default=str(ROOT / "data" / "lake"))
    s.add_argument("--full", action="store_true", help="Bỏ watermark, tải lại toàn bộ lịch sử")

    s = sub.add_parser("generate", help="Sinh dữ liệu vận hành giả lập tới ops_cutoff_date")
    s.add_argument("--start", help="YYYY-MM-DD (mặc định: tiếp tục từ state)")
    s.add_argument("--end", help="YYYY-MM-DD (mặc định: ops_cutoff_date)")
    s.add_argument("--lake", default=str(ROOT / "data" / "lake"), help="Thư mục lake đích (ghi vào <lake>/generated)")
    s.add_argument("--macro-lake", default=str(ROOT / "data" / "lake"), help="Lake chứa raw vĩ mô")
    s.add_argument("--seed", type=int, default=None, help="Mặc định lấy từ config/generator.yaml")

    s = sub.add_parser("build", help="dbt build (staging/marts) vào DuckDB")
    s.add_argument("--stage", default="all", choices=["staging", "all"])
    s.add_argument("--full-refresh", action="store_true")

    sub.add_parser("dq", help="Báo cáo chất lượng dữ liệu + freshness -> reports/dq/dq_report.json")

    s = sub.add_parser("analyze", help="Thực thi notebook phân tích (papermill)")
    s.add_argument("--phase", type=int, choices=[5, 6, 7], required=True)

    sub.add_parser("export", help="Xuất Parquet (marts + analytics) cho Power BI + expected_kpis.csv")

    s = sub.add_parser("pipeline", help="ingest -> generate -> build -> dq -> analyze(light) -> export")
    s.add_argument("--trigger", default="local", choices=["local", "github_actions", "backfill"])
    s.add_argument("--skip-analyze", action="store_true")

    sub.add_parser("docs", help="dbt docs generate + kiểm tra tài liệu")

    s = sub.add_parser("gate", help="Cổng kiểm thử: gate <0-10|all|status|lock> [--full] [--confirm-manual]")
    s.add_argument("target")
    s.add_argument("--full", action="store_true")
    s.add_argument("--confirm-manual", action="store_true")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "gate":
        from gates import gate_runner  # noqa: PLC0415
        extra = [a for a, on in (("--full", args.full), ("--confirm-manual", args.confirm_manual)) if on]
        return gate_runner.main([args.target, *extra])
    try:
        commands = importlib.import_module("logipulse.commands")
        fn = getattr(commands, args.command)
    except (ModuleNotFoundError, AttributeError):
        print(f"[run.py] '{args.command}' chưa được triển khai (dự kiến ở Phase {PHASE_OF[args.command]}).")
        return 3
    rc = fn(args)
    return int(rc or 0)


if __name__ == "__main__":
    sys.exit(main())
