"""Thân các subcommand của run.py. Mỗi hàm nhận argparse.Namespace và trả exit code (int).

Hợp đồng CLI nằm ở run.py (không đổi tên/ý nghĩa tham số). Các hàm ở đây chỉ điều phối;
logic thật nằm trong các package con (ingest/, generator/, dq/, export/, pipeline.py ...).
"""
from __future__ import annotations

import argparse
import importlib
import logging

from logipulse.config import setup_logging

log = logging.getLogger("logipulse.commands")

# subcommand -> (module, function). Module được import lười để `run.py --help` luôn nhanh.
_IMPL: dict[str, tuple[str, str]] = {
    "ingest": ("logipulse.ingest.runner", "run_ingest"),
    "generate": ("logipulse.generator.runner", "run_generate"),
    "build": ("logipulse.build", "run_build"),
    "dq": ("logipulse.dq.report", "run_dq"),
    "analyze": ("logipulse.analyze", "run_analyze"),
    "export": ("logipulse.export.powerbi", "run_export"),
    "pipeline": ("logipulse.pipeline", "run_pipeline"),
    "docs": ("logipulse.docs", "run_docs"),
}


def _dispatch(name: str, args: argparse.Namespace) -> int:
    setup_logging()
    mod_name, fn_name = _IMPL[name]
    try:
        mod = importlib.import_module(mod_name)
    except ModuleNotFoundError as e:
        if e.name and e.name.startswith("logipulse"):
            log.error("Subcommand '%s' chưa được triển khai (%s)", name, e.name)
            return 3
        raise
    rc = getattr(mod, fn_name)(args)
    return int(rc or 0)


def ingest(args: argparse.Namespace) -> int:
    return _dispatch("ingest", args)


def generate(args: argparse.Namespace) -> int:
    return _dispatch("generate", args)


def build(args: argparse.Namespace) -> int:
    return _dispatch("build", args)


def dq(args: argparse.Namespace) -> int:
    return _dispatch("dq", args)


def analyze(args: argparse.Namespace) -> int:
    return _dispatch("analyze", args)


def export(args: argparse.Namespace) -> int:
    return _dispatch("export", args)


def pipeline(args: argparse.Namespace) -> int:
    return _dispatch("pipeline", args)


def docs(args: argparse.Namespace) -> int:
    return _dispatch("docs", args)
