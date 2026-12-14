import pytest

from logipulse.analysis import plotting


@pytest.fixture(autouse=True)
def _reports_in_tmp(monkeypatch, tmp_path):
    monkeypatch.setattr(plotting, "REPORTS_DIR", tmp_path)
    return tmp_path


def test_compile_findings_without_any_finding_writes_header_only(tmp_path):
    out = plotting.compile_findings(5, "Phase 5 - Phát hiện EDA")
    assert out == tmp_path / "phase5" / "eda_findings.md"
    assert out.read_text(encoding="utf-8").startswith("# Phase 5")


def test_finding_is_traceable_in_compiled_report():
    plotting.finding("06_demo", "Tăng 12%", "fct_order", "thật")
    text = plotting.compile_findings(6, "t").read_text(encoding="utf-8")
    assert "- Tăng 12% _(nguồn: fct_order; dữ liệu thật)_" in text
    plotting.reset_findings("06_demo")
    assert "Tăng 12%" not in plotting.compile_findings(6, "t").read_text(encoding="utf-8")


@pytest.mark.parametrize("label", ["", "that", "real", "Thật"])
def test_finding_rejects_unknown_data_label(label, tmp_path):
    with pytest.raises(ValueError, match="thật"):
        plotting.finding("06_demo", "x = 1", "fct_order", label)
    assert not (tmp_path / "phase6").exists()
