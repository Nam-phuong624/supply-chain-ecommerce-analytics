"""Cấu hình dùng chung: đường dẫn dự án, đọc YAML/CSV tham chiếu, logging.

Mọi đường dẫn suy ra từ ROOT (thư mục chứa run.py) để chạy được ở mọi máy / runner CI.
"""
from __future__ import annotations

import logging
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = ROOT / "config"
REF_DIR = CONFIG_DIR / "reference"
DATA_DIR = ROOT / "data"
LAKE_DIR = DATA_DIR / "lake"
WAREHOUSE_PATH = DATA_DIR / "warehouse" / "logipulse.duckdb"
REPORTS_DIR = ROOT / "reports"
EXPORTS_DIR = ROOT / "exports" / "powerbi"
DBT_DIR = ROOT / "dbt"
CONTRACTS_DIR = ROOT / "contracts"

RAW_SOURCES = ("portwatch_ports", "portwatch_chokepoints", "gscpi", "weather")


def load_yaml(path: Path | str) -> dict[str, Any]:
    p = Path(path)
    if not p.is_absolute():
        p = ROOT / p
    return yaml.safe_load(p.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def sources_config() -> dict[str, Any]:
    return load_yaml(CONFIG_DIR / "sources.yaml")


def load_reference(name: str):
    """Đọc 1 file CSV trong config/reference (tên có hoặc không có đuôi .csv)."""
    import pandas as pd

    fname = name if name.endswith(".csv") else f"{name}.csv"
    return pd.read_csv(REF_DIR / fname, encoding="utf-8", keep_default_na=True)


def contract(name: str) -> dict[str, Any]:
    """name ∈ {raw, generated, marts, analytics}."""
    return load_yaml(CONTRACTS_DIR / f"{name}_contract.yml")


def setup_logging(level: str | None = None) -> logging.Logger:
    lvl = (level or os.environ.get("LOGIPULSE_LOG_LEVEL", "INFO")).upper()
    root = logging.getLogger()
    if not root.handlers:
        logging.basicConfig(
            level=getattr(logging, lvl, logging.INFO),
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
            datefmt="%H:%M:%S",
        )
    else:
        root.setLevel(getattr(logging, lvl, logging.INFO))
    return logging.getLogger("logipulse")
