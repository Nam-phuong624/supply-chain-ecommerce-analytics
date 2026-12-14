"""Tiện ích tạo notebook nguồn (.ipynb) từ danh sách cell (markdown/code) - dùng khi biên soạn analysis/notebooks.

Notebook nguồn được commit; run.py analyze thực thi chúng bằng papermill vào reports/notebooks/.
"""
from __future__ import annotations

from pathlib import Path

import nbformat

SETUP = """import os, json, warnings
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from logipulse.analysis.db import q
from logipulse.analysis.plotting import savefig, finding, style
warnings.filterwarnings("ignore")
style()
pd.set_option("display.width", 160, "display.max_columns", 30)"""


def build(path: Path, title: str, cells: list[tuple[str, str]], setup: bool = True) -> None:
    nb = nbformat.v4.new_notebook()
    nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
    nb.cells.append(nbformat.v4.new_markdown_cell(title))
    params = nbformat.v4.new_code_cell("# tham số papermill\nNB_NAME = %r" % path.stem)
    params.metadata["tags"] = ["parameters"]
    nb.cells.append(params)
    if setup:
        nb.cells.append(nbformat.v4.new_code_cell(SETUP))
    for kind, src in cells:
        nb.cells.append(nbformat.v4.new_markdown_cell(src) if kind == "md" else nbformat.v4.new_code_cell(src.strip()))
    path.parent.mkdir(parents=True, exist_ok=True)
    nbformat.write(nb, str(path))
