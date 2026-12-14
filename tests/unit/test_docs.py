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
