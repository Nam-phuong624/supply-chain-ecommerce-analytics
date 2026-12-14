"""Tiện ích biểu đồ + ghi phát hiện (findings) có truy vết cho notebook."""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt

from logipulse.config import REPORTS_DIR

FIG_DIR = REPORTS_DIR / "figures"
DATA_LABELS = ("thật", "giả lập", "giả lập + thật")
PALETTE = ["#2563eb", "#f97316", "#16a34a", "#dc2626", "#7c3aed", "#0891b2", "#ca8a04", "#db2777"]


def style() -> None:
    plt.rcParams.update({"figure.figsize": (10, 4.5), "axes.spines.top": False, "axes.spines.right": False,
                         "axes.grid": True, "grid.alpha": 0.3, "axes.prop_cycle": plt.cycler(color=PALETTE),
                         "figure.dpi": 100, "savefig.dpi": 110, "font.size": 10})


def savefig(name: str, fig=None) -> Path:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    fig = fig or plt.gcf()
    fig.tight_layout()
    out = FIG_DIR / f"{name}.png"
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)
    return out


def finding(notebook: str, text: str, source: str, data: str = "giả lập") -> str:
    """Ghi 1 phát hiện (có số) vào reports/<phase>/findings/<notebook>.jsonl. data: một trong DATA_LABELS."""
    if data not in DATA_LABELS:
        raise ValueError(f"Loại dữ liệu {data!r} không hợp lệ, phải là một trong {DATA_LABELS}")
    phase = f"phase{notebook[:2].lstrip('0')}"
    d = REPORTS_DIR / phase / "findings"
    d.mkdir(parents=True, exist_ok=True)
    with (d / f"{notebook}.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"text": text, "source": source, "data": data}, ensure_ascii=False) + "\n")
    print("•", text)
    return text


def reset_findings(notebook: str) -> None:
    phase = f"phase{notebook[:2].lstrip('0')}"
    p = REPORTS_DIR / phase / "findings" / f"{notebook}.jsonl"
    if p.exists():
        p.unlink()


def compile_findings(phase: int, title: str) -> Path:
    d = REPORTS_DIR / f"phase{phase}" / "findings"
    lines = [f"# {title}", "", "> Tự sinh từ các notebook đã thực thi (reports/notebooks). "
             "Mỗi dòng ghi rõ nguồn (notebook/bảng) và loại dữ liệu (thật = PortWatch/GSCPI/Open-Meteo; "
             "giả lập = dữ liệu vận hành của công ty hư cấu LP Commerce).", ""]
    for f in sorted(d.glob("*.jsonl")):
        lines += [f"## {f.stem}", ""]
        for ln in f.read_text(encoding="utf-8").splitlines():
            r = json.loads(ln)
            lines.append(f"- {r['text']} _(nguồn: {r['source']}; dữ liệu {r['data']})_")
        lines.append("")
    out = REPORTS_DIR / f"phase{phase}" / ("eda_findings.md" if phase == 5 else "findings.md")
    out.parent.mkdir(parents=True, exist_ok=True)  # mọi notebook lỗi sớm thì thư mục chưa có
    out.write_text("\n".join(lines), encoding="utf-8")
    return out


def save_param(name: str, estimate: float, ci_low: float, ci_high: float, method: str, notebook: str, **extra) -> dict:
    """Ghi tham số ước lượng lại (Phase 6) -> reports/phase6/params/<name>.json."""
    d = REPORTS_DIR / "phase6" / "params"
    d.mkdir(parents=True, exist_ok=True)
    rec = {"estimate": float(estimate), "ci_low": float(ci_low), "ci_high": float(ci_high), "method": method,
           "notebook": notebook, **{k: (float(v) if isinstance(v, (int, float)) else v) for k, v in extra.items()}}
    (d / f"{name}.json").write_text(json.dumps(rec, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"{name}: {estimate:.4f} [{ci_low:.4f}, {ci_high:.4f}] ({method})")
    return rec


def compile_params() -> Path:
    d = REPORTS_DIR / "phase6" / "params"
    params = {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in sorted(d.glob("*.json"))}
    out = REPORTS_DIR / "phase6" / "param_recovery.json"
    out.write_text(json.dumps({"description": "Tham số vận hành ẩn được ước lượng lại hoàn toàn từ dữ liệu (marts)",
                               "params": params}, indent=2, ensure_ascii=False), encoding="utf-8")
    return out
