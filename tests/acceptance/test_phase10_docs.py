"""Phase 10 - Tài liệu, insight, đóng gói portfolio. FILE KHÓA (LOCKED)."""
import re

import pytest

from acc_helpers import ROOT

README_SECTIONS = ["Bài toán", "Kiến trúc", "Dữ liệu", "Cách chạy", "Kết quả chính", "Kiểm thử", "Giới hạn"]


@pytest.mark.parametrize("sec", README_SECTIONS)
def test_readme_sections(sec):
    txt = (ROOT / "README.md").read_text(encoding="utf-8")
    assert re.search(rf"^#+\s*.*{re.escape(sec)}", txt, flags=re.M | re.I), f"README thiếu mục '{sec}'"


def test_readme_mentions_synthetic_disclaimer():
    txt = (ROOT / "README.md").read_text(encoding="utf-8").lower()
    assert "giả lập" in txt and "hư cấu" in txt


def test_insights():
    p = ROOT / "docs" / "INSIGHTS.md"
    assert p.exists()
    txt = p.read_text(encoding="utf-8")
    blocks = re.split(r"^##\s+", txt, flags=re.M)[1:]
    assert len(blocks) >= 10, "Cần >= 10 insight (mỗi insight là 1 mục '## ')"
    for b in blocks:
        assert re.search(r"\d", b), "Mỗi insight phải có số liệu"
        assert "Khuyến nghị" in b, "Mỗi insight phải có 'Khuyến nghị'"
        assert re.search(r"(Bằng chứng|Nguồn)", b), "Mỗi insight phải dẫn bằng chứng (notebook/bảng/biểu đồ)"


def test_dbt_docs_generated():
    assert (ROOT / "dbt" / "target" / "catalog.json").exists()
    assert (ROOT / "dbt" / "target" / "index.html").exists()


def test_progress_complete():
    txt = (ROOT / "docs" / "PROGRESS.md").read_text(encoding="utf-8")
    for n in range(11):
        assert re.search(rf"Phase {n}\b.*(DONE|PASSED)", txt), f"PROGRESS.md chưa đánh dấu Phase {n} DONE/PASSED"


def test_decisions_logged():
    txt = (ROOT / "docs" / "DECISIONS.md").read_text(encoding="utf-8")
    assert len(re.findall(r"^##\s+", txt, flags=re.M)) >= 8, "Cần >= 8 quyết định thiết kế (ADR) được ghi lại"


def test_data_dictionary():
    p = ROOT / "docs" / "DATA_DICTIONARY.md"
    assert p.exists()
    txt = p.read_text(encoding="utf-8")
    for t in ("fct_order", "fct_parcel", "fct_inbound_shipment", "fct_chokepoint_daily", "dim_date"):
        assert t in txt


def test_readme_lists_techniques():
    txt = (ROOT / "README.md").read_text(encoding="utf-8").lower()
    for kw in ("difference-in-differences", "regression discontinuity", "process mining", "monte carlo",
               "cohort", "churn", "funnel", "cost-to-serve", "linear programming", "hierarchical"):
        assert kw in txt, f"README chưa nêu kỹ thuật '{kw}'"


def test_git_history_per_task():
    import subprocess
    log = subprocess.run(["git", "log", "--pretty=%s"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8").stdout.splitlines()
    tasks = [s for s in log if re.match(r"^(feat|fix|test|docs|refactor|perf|chore|data)\(p\d+\): ", s)]
    assert len(tasks) >= 40, f"Chỉ có {len(tasks)} commit theo tác vụ (cần >= 40)"
    tags = subprocess.run(["git", "tag", "--list", "gate-*"], cwd=ROOT, capture_output=True, text=True).stdout.split()
    assert {f"gate-{n}" for n in range(10)} <= set(tags), "Thiếu tag gate-0..gate-9"
