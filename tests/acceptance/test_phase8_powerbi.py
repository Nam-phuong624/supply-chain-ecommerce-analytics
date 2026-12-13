"""Phase 8 - Power BI dạng PBIP (TMDL + PBIR) + xuất dữ liệu. FILE KHÓA (LOCKED).

Phần tự động: kiểm tra cấu trúc dự án PBIP, bảng, quan hệ, measure, nguồn dữ liệu tham số hóa,
file xuất Parquet. Phần thủ công (mở Power BI Desktop) do người dùng xác nhận bằng
`python run.py gate 8 --confirm-manual`.
"""
import json
import re

import pytest

from acc_helpers import EXPORTS, ROOT, load_yaml, read_json

C = load_yaml("contracts/marts_contract.yml")["tables"]
A = load_yaml("contracts/analytics_contract.yml")["tables"]
PBI = ROOT / "powerbi"
SM = PBI / "LogiPulse.SemanticModel" / "definition"
RPT = PBI / "LogiPulse.Report" / "definition"
EXPORT_TABLES = [t for t in C if t not in ("pipeline_run_log",)] + [f"analytics_{t}" for t in A]
MODEL_TABLES = [t for t in EXPORT_TABLES if t not in ("fct_parcel_event", "fct_session_sample")]  # bảng sự kiện quá lớn, không nạp vào model
REQUIRED_MEASURES = [
    "GMV", "Orders", "AOV", "Cancel Rate %", "OTD %", "Avg Last Mile Hours", "Late Parcels",
    "Failed Delivery %", "Return Rate %", "Avg Rating", "Stockout Rate %", "Days of Cover",
    "Inbound Ocean Transit Days", "ETA Delay Days", "Freight Cost per TEU", "Chokepoint Transits vs 2023 %",
    "Port Calls 7D", "GSCPI", "GMV YoY %", "OTD % LY", "Data As Of", "Rows Quarantined",
    "Contribution Margin", "Cost to Serve per Order", "Cumulative GMV %", "OTD UCL", "OTD LCL",
    "Retention Rate", "Session Conversion %", "Cart Rate %", "Revenue at Risk P95", "Scenario Revenue Impact",
    "Optimized Cost Saving %", "CLV 12M",
]
REQUIRED_PAGES = 10


def _tmdl_text() -> str:
    return "\n".join(p.read_text(encoding="utf-8") for p in SM.rglob("*.tmdl"))


@pytest.mark.parametrize("t", EXPORT_TABLES)
def test_export_parquet(mem, t):
    p = EXPORTS / f"{t}.parquet"
    assert p.exists(), f"Thiếu exports/powerbi/{t}.parquet"
    n = mem.execute(f"select count(*) from read_parquet('{p.as_posix()}')").fetchone()[0]
    assert n > 0


def test_export_manifest():
    m = read_json("exports/powerbi/_manifest.json")
    for k in ("generated_at", "ops_cutoff_date", "tables", "lock"):
        assert k in m
    assert set(EXPORT_TABLES) <= set(m["tables"])


def test_pbip_structure():
    assert (PBI / "LogiPulse.pbip").exists()
    json.loads((PBI / "LogiPulse.pbip").read_text(encoding="utf-8"))
    assert (PBI / "LogiPulse.SemanticModel" / "definition.pbism").exists()
    assert (PBI / "LogiPulse.Report" / "definition.pbir").exists()
    assert (SM / "model.tmdl").exists() and (SM / "relationships.tmdl").exists()


@pytest.mark.parametrize("t", MODEL_TABLES)
def test_tmdl_table_defined(t):
    assert (SM / "tables" / f"{t}.tmdl").exists(), f"Thiếu tables/{t}.tmdl"


def test_relationships():
    rel = (SM / "relationships.tmdl").read_text(encoding="utf-8")
    n = len(re.findall(r"^\s*relationship\s", rel, flags=re.M))
    assert n >= 20, f"Chỉ có {n} relationship (cần >= 20 cho star schema)"
    for col in ("fct_order.order_date_key", "fct_parcel.dest_province_code", "fct_inbound_shipment.lane_id"):
        t, c = col.split(".")
        assert re.search(rf"{t}\.'?{c}'?", rel), f"Thiếu quan hệ từ {col}"


def test_measures_present():
    txt = _tmdl_text()
    names = set(m.group(1) or m.group(2) for m in re.finditer(r"measure\s+(?:'([^']+)'|([^\s=]+))\s*=", txt))
    missing = [m for m in REQUIRED_MEASURES if m not in names]
    assert not missing, f"Thiếu measure: {missing}"
    assert len(names) >= 45, f"Chỉ có {len(names)} measure (cần >= 45)"


def test_parameterized_source():
    txt = _tmdl_text()
    assert "DataRoot" in txt, "Cần parameter Power Query 'DataRoot' (thư mục local hoặc URL raw GitHub)"
    assert "Parquet.Document" in txt
    assert "RelativePath" in txt, "Dùng Web.Contents(DataRoot, [RelativePath=...]) để refresh được trên Power BI Service"


def test_date_table_marked():
    t = (SM / "tables" / "dim_date.tmdl").read_text(encoding="utf-8")
    assert "dataCategory: Time" in t, "dim_date phải được đánh dấu Date table"


def test_report_pages():
    pages = [p for p in (RPT / "pages").glob("*/page.json")]
    assert len(pages) >= REQUIRED_PAGES, f"Cần >= {REQUIRED_PAGES} trang báo cáo"
    visuals = list((RPT / "pages").rglob("visual.json"))
    assert len(visuals) >= 40, f"Chỉ có {len(visuals)} visual"
    for f in list((RPT).rglob("*.json")):
        json.loads(f.read_text(encoding="utf-8"))
    names = " ".join(json.loads(p.read_text(encoding="utf-8")).get("displayName", "") for p in pages).lower()
    for kw in ("executive", "disruption", "inbound", "inventory", "last-mile", "customer lifecycle", "funnel",
               "root cause", "what-if", "cost to serve", "data quality"):
        assert kw in names, f"Thiếu trang có tên chứa '{kw}'"


def test_manual_check_instructions():
    p = ROOT / "powerbi" / "README_POWERBI.md"
    assert p.exists()
    txt = p.read_text(encoding="utf-8").lower()
    for kw in ("dataroot", "refresh", "expected_kpis", "confirm-manual", "gateway", "key influencers",
               "decomposition tree", "anomaly"):
        assert kw in txt


def test_advanced_modeling_features():
    txt = _tmdl_text()
    assert "GENERATESERIES" in txt, "Cần what-if parameter (bảng GENERATESERIES + SELECTEDVALUE)"
    assert "SELECTEDVALUE" in txt
    assert re.search(r"calculationGroup", txt), "Cần calculation group cho time intelligence"
    assert "NAMEOF(" in txt, "Cần field parameter (NAMEOF) để đổi measure/chiều linh hoạt"
    assert "USERELATIONSHIP" in txt
    assert "RANKX" in txt or "WINDOW(" in txt, "Cần Pareto/ABC (RANKX hoặc WINDOW)"


def test_ai_and_interaction_visuals():
    blobs = [p.read_text(encoding="utf-8").lower() for p in (RPT / "pages").rglob("visual.json")]
    assert any("decomposition" in b for b in blobs), "Thiếu Decomposition Tree"
    assert any("keydriver" in b or "influencer" in b for b in blobs), "Thiếu Key Influencers"
    pages = [json.loads(p.read_text(encoding="utf-8")) for p in (RPT / "pages").glob("*/page.json")]
    assert any(p.get("pageBinding", {}).get("type", "").lower() in ("drillthrough", "tooltip") or "drillthrough" in json.dumps(p).lower()
               for p in pages), "Cần ít nhất 1 trang drill-through hoặc tooltip"
    assert (RPT / "bookmarks").exists() or any("bookmark" in json.dumps(p).lower() for p in pages), "Cần bookmark kể chuyện"
