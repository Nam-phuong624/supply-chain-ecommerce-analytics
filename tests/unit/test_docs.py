"""Unit test sinh DATA_DICTIONARY và kiểm tra tài liệu."""
from logipulse import docs as D


def test_data_dictionary_covers_core_tables():
    txt = D.data_dictionary()
    for t in ("fct_order", "fct_parcel", "fct_inbound_shipment", "fct_chokepoint_daily", "dim_date"):
        assert f"### `{t}`" in txt
    assert "| Cột | Kiểu | Mô tả |" in txt and "giả lập" in txt and "thật" in txt


def test_check_docs_flags_missing_sections(tmp_path, monkeypatch):
    (tmp_path / "docs").mkdir()
    (tmp_path / "README.md").write_text("# Bài toán\n", encoding="utf-8")
    (tmp_path / "docs" / "INSIGHTS.md").write_text("## 1. X\nKhông có gì\n", encoding="utf-8")
    monkeypatch.setattr(D, "ROOT", tmp_path)
    probs = D.check_docs()
    assert any("Kiến trúc" in p for p in probs)
    assert any("chỉ có 1 insight" in p for p in probs)
    assert any("thiếu số liệu" in p for p in probs)


def _docs_tree(tmp_path, insight_text):
    (tmp_path / "docs").mkdir()
    (tmp_path / "reports" / "phase7").mkdir(parents=True)
    (tmp_path / "reports" / "phase7" / "delay_model.json").write_text('{"auc_model": 0.83195}', encoding="utf-8")
    (tmp_path / "docs" / "INSIGHTS.md").write_text(insight_text, encoding="utf-8")


def test_stale_insight_number_is_reported(tmp_path, monkeypatch):
    _docs_tree(tmp_path, "## 11. Rủi ro trễ\nAUC **0,801**.\n- **Bằng chứng:** `reports/phase7/delay_model.json`\n")
    monkeypatch.setattr(D, "ROOT", tmp_path)
    assert D.check_insight_numbers() == ["Insight '11. Rủi ro trễ' lệch reports/phase7/delay_model.json: thiếu 0,832"]


def test_matching_insight_number_passes(tmp_path, monkeypatch):
    _docs_tree(tmp_path, "## 11. Rủi ro trễ\nAUC **0,832**.\n- **Bằng chứng:** `reports/phase7/delay_model.json`\n")
    monkeypatch.setattr(D, "ROOT", tmp_path)
    assert D.check_insight_numbers() == []


def test_committed_insights_match_committed_reports():
    assert D.check_insight_numbers() == []
