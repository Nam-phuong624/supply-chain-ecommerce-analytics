"""`run.py docs`: dbt docs generate, sinh docs/DATA_DICTIONARY.md từ data contract, kiểm tra tài liệu portfolio."""
from __future__ import annotations

import argparse
import logging
import re

import yaml

from logipulse.config import DBT_DIR, ROOT

log = logging.getLogger("logipulse.docs")

CONTRACTS = [("marts", "Mô hình sao (DuckDB schema `marts`)"), ("analytics", "Kết quả phân tích (schema `analytics`)"),
             ("raw", "Dữ liệu vĩ mô thật (lake `raw/`)"), ("generated", "Dữ liệu vận hành giả lập (lake `generated/`)")]


def data_dictionary() -> str:
    out = ["# DATA DICTIONARY — LogiPulse VN", "",
           "> Tự sinh bởi `python run.py docs` từ `contracts/*.yml` (nguồn sự thật về schema). Không sửa tay.",
           "> Dữ liệu vĩ mô (PortWatch, GSCPI, Open-Meteo) là **thật**; dữ liệu vận hành của LP Commerce là **giả lập** (công ty hư cấu).", ""]
    for name, title in CONTRACTS:
        p = ROOT / "contracts" / f"{name}_contract.yml"
        if not p.exists():
            continue
        c = yaml.safe_load(p.read_text(encoding="utf-8"))
        tables = c.get("tables") or c.get("sources") or {}
        out += [f"## {title}", ""]
        for t, spec in tables.items():
            desc = spec.get("desc") or spec.get("description") or ""
            pk = ", ".join(spec.get("pk", []) or [])
            out += [f"### `{t}`", ""]
            if desc:
                out += [str(desc).strip(), ""]
            if pk:
                out += [f"Khóa chính: `{pk}`", ""]
            cols = spec.get("columns", {}) or {}
            if cols:
                out += ["| Cột | Kiểu | Mô tả |", "|---|---|---|"]
                for col, cs in cols.items():
                    cs = cs or {}
                    d = str(cs.get("desc", "") or "").replace("|", "\\|").replace("\n", " ")
                    out.append(f"| `{col}` | {cs.get('type', '')} | {d} |")
                out.append("")
    return "\n".join(out).rstrip() + "\n"


def check_docs() -> list[str]:
    problems = []
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for sec in ["Bài toán", "Kiến trúc", "Dữ liệu", "Cách chạy", "Kết quả chính", "Kiểm thử", "Giới hạn"]:
        if not re.search(rf"^#+\s*.*{re.escape(sec)}", readme, flags=re.M | re.I):
            problems.append(f"README thiếu mục {sec}")
    ins = ROOT / "docs" / "INSIGHTS.md"
    blocks = re.split(r"^##\s+", ins.read_text(encoding="utf-8"), flags=re.M)[1:] if ins.exists() else []
    if len(blocks) < 10:
        problems.append(f"INSIGHTS.md chỉ có {len(blocks)} insight")
    for b in blocks:
        head = b.splitlines()[0]
        if "Khuyến nghị" not in b or not re.search(r"(Bằng chứng|Nguồn)", b) or not re.search(r"\d", b):
            problems.append(f"Insight thiếu số liệu/khuyến nghị/bằng chứng: {head}")
        if not re.search(r"(thật|giả lập)", b):
            problems.append(f"Insight chưa ghi loại dữ liệu (thật/giả lập): {head}")
    return problems


def run_docs(args: argparse.Namespace) -> int:
    from logipulse.build import run_dbt

    (ROOT / "docs" / "DATA_DICTIONARY.md").write_text(data_dictionary(), encoding="utf-8", newline="\n")
    log.info("docs/DATA_DICTIONARY.md đã cập nhật")
    rc = run_dbt("docs generate")
    for f in ("catalog.json", "index.html", "manifest.json"):
        if not (DBT_DIR / "target" / f).exists():
            log.error("Thiếu dbt/target/%s", f)
            rc = 1
    problems = check_docs()
    for p in problems:
        log.error("  %s", p)
    return 1 if (rc or problems) else 0
