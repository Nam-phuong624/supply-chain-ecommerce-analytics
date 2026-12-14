"""Unit test bộ sinh PBIP và danh sách xuất Power BI (offline, ghi ra thư mục tạm)."""
import json
import re

from logipulse.export import pbip
from logipulse.export.powerbi import export_tables


def test_build_structure(tmp_path):
    info = pbip.build(tmp_path)
    assert info["pages"] >= 10 and info["visuals"] >= 40 and info["relationships"] >= 20
    sm = tmp_path / "LogiPulse.SemanticModel" / "definition"
    assert (sm / "model.tmdl").exists() and (sm / "tables" / "dim_date.tmdl").exists()
    for f in (tmp_path / "LogiPulse.Report").rglob("*.json"):
        json.loads(f.read_text(encoding="utf-8"))
    refs = set(re.findall(r"^ref table (.+)$", (sm / "model.tmdl").read_text(encoding="utf-8"), flags=re.M))
    files = {p.stem for p in (sm / "tables").glob("*.tmdl")}
    assert {r.strip("'") for r in refs} == files


def test_dax_column_references_exist():
    tables = pbip.model_tables()
    extra = {w[0]: {w[1]} for w in pbip.WHATIF} | {"dim_date": set(tables["dim_date"])}
    measures = {m[0] for m in pbip.MEASURES} | {w[4] for w in pbip.WHATIF}
    for name, dax, _, _ in pbip.MEASURES:
        for t, c in re.findall(r"'?([A-Za-z_][\w]*)'?\[([^\]]+)\]", dax):
            if t in tables:
                assert c in tables[t], f"{name}: {t}[{c}] không tồn tại"
            elif t in extra:
                assert c in extra[t]
            elif t == "_Measures":
                assert c in measures
        for m in re.findall(r"(?<![\w'\]])\[([^\]@]+)\]", dax):
            assert m in measures or any(m in cols for cols in tables.values()), f"{name}: [{m}] không rõ"


def test_relationship_columns_exist_and_no_duplicate():
    tables = pbip.model_tables()
    seen = set()
    for ft, fc, tt, tc, _ in pbip.RELATIONSHIPS:
        assert fc in tables[ft] and tc in tables[tt]
        assert (ft, fc, tt) not in seen
        seen.add((ft, fc, tt))


def test_export_tables_cover_contracts():
    names = {n for _, _, n in export_tables()}
    assert "pipeline_run_log" not in names
    assert {"fct_order", "dim_date", "analytics_forecast", "analytics_customer_scores"} <= names


def test_committed_pbip_matches_generator(tmp_path):
    """powerbi/ trong repo phải đúng bằng đầu ra của pbip.build (không sửa tay, không quên sinh lại)."""
    def files(root):
        return {p.relative_to(root).as_posix(): p.read_bytes().replace(b"\r\n", b"\n")
                for p in root.rglob("*") if p.is_file() and ".pbi" not in p.relative_to(root).parts}

    pbip.build(tmp_path)
    generated, committed = files(tmp_path), files(pbip.PBI)
    committed.pop("README_POWERBI.md", None)  # viết tay
    assert sorted(generated) == sorted(committed), "Chạy lại bộ sinh PBIP rồi commit"
    stale = [k for k in generated if generated[k] != committed[k]]
    assert not stale, f"File PBIP lệch bộ sinh: {stale[:5]}"


def test_pbir_schema_readable_by_older_desktop(tmp_path):
    # Desktop 2.144 từ chối mở dự án nếu definition.pbir khai schema khác 1.x
    pbip.build(tmp_path)
    doc = json.loads((tmp_path / "LogiPulse.Report" / "definition.pbir").read_text(encoding="utf-8"))
    assert re.fullmatch(r".*/report/definitionProperties/1\.\d+\.\d+/schema\.json", doc["$schema"])


def test_report_required_properties_present(tmp_path):
    # thuộc tính bắt buộc theo schema Microsoft; thiếu thì Desktop không mở được dự án
    pbip.build(tmp_path)
    r = tmp_path / "LogiPulse.Report" / "definition"
    assert "layoutOptimization" in json.loads((r / "report.json").read_text(encoding="utf-8"))
    marks = list((r / "bookmarks").glob("*.bookmark.json"))
    assert marks
    for f in marks:
        sections = json.loads(f.read_text(encoding="utf-8"))["explorationState"]["sections"]
        assert all("visualContainers" in s for s in sections.values()), f.name


def test_model_compatibility_level_pinned(tmp_path):
    pbip.build(tmp_path)
    text = (tmp_path / "LogiPulse.SemanticModel" / "definition" / "database.tmdl").read_text(encoding="utf-8")
    assert int(re.search(r"compatibilityLevel: (\d+)", text).group(1)) <= 1609


def test_field_parameter_is_not_projected_as_value(tmp_path):
    # cột tham số đặt thẳng vào trục giá trị làm Desktop báo "Can't determine relationships"
    pbip.build(tmp_path)
    checked = 0
    for f in (tmp_path / "LogiPulse.Report").rglob("visual.json"):
        v = json.loads(f.read_text(encoding="utf-8"))["visual"]
        if v["visualType"] == "slicer" or "query" not in v:
            continue
        for role in v["query"]["queryState"].values():
            assert all(not p["queryRef"].startswith("_FieldParams.") for p in role["projections"]), f
            checked += len(role.get("fieldParameters", []))
    assert checked >= 1


def _measures() -> dict[str, tuple[str, str]]:
    return {name: (dax, fmt) for name, dax, fmt, _ in pbip.MEASURES}


def test_percent_point_columns_are_not_scaled_again():
    assert pbip.fmt_for("magnitude_pct", "float") == r"0.0\%"
    assert pbip.fmt_for("discount_pct", "float") == r"0.0\%"
    assert pbip.fmt_for("retention_rate", "float") == "0.0%"


def test_measures_match_kpi_definitions():
    m = _measures()
    # Pareto theo SKU phải tính từ dòng hàng; GMV cấp đơn không lọc theo sản phẩm
    assert "fct_order_item" in m["Product Sales"][0] and "[Product Sales]" in m["Cumulative GMV %"][0]
    assert 'mode] <> "truck"' in m["Freight Cost per TEU"][0]
    assert "order_status" in m["Return Rate %"][0]
    for name in ("Forecast P10", "Forecast P50", "Forecast P90", "Forecast Actual"):
        dax = m[name][0]
        assert "analytics_forecast[level] = lvl" in dax and "analytics_forecast[model] = mdl" in dax, name


def test_trend_lines_are_not_daily_spaghetti(tmp_path):
    # theo ngày qua nhiều năm hoặc hàng chục đường chồng nhau thì không đọc được
    pbip.build(tmp_path)
    for f in (tmp_path / "LogiPulse.Report").rglob("visual.json"):
        doc = json.loads(f.read_text(encoding="utf-8"))
        v = doc["visual"]
        if v["visualType"] != "lineChart":
            continue
        qs = v["query"]["queryState"]
        assert qs["Category"]["projections"][0]["queryRef"] != "dim_date.date", f
        series = qs.get("Series", {}).get("projections", [])
        if any(p["queryRef"] in ("dim_lane.lane_label", "dim_chokepoint.chokepoint_name", "dim_port.port_name") for p in series):
            assert doc.get("filterConfig", {}).get("filters"), f


def test_margin_bridge_and_category_charts(tmp_path):
    pbip.build(tmp_path)
    docs = [json.loads(f.read_text(encoding="utf-8")) for f in (tmp_path / "LogiPulse.Report").rglob("visual.json")]
    by_type: dict[str, list] = {}
    for d in docs:
        by_type.setdefault(d["visual"]["visualType"], []).append(d)
    # phễu chỉ dùng cho các bước nối tiếp nhau, không dùng để so các kênh
    (funnel,) = by_type["funnel"]
    assert "Category" not in funnel["visual"]["query"]["queryState"]
    (bridge,) = by_type["waterfallChart"]
    assert bridge["visual"]["query"]["queryState"]["Category"]["projections"][0]["queryRef"] == "_MarginSteps.Step"
    dax = pbip.margin_bridge_dax()
    for col in ("net_revenue_vnd", "cogs_vnd", "landed_freight_vnd", "last_mile_cost_vnd", "payment_fee_vnd",
                "cod_fee_vnd", "pick_pack_vnd", "return_cost_vnd"):
        assert dax.count(f"fct_order[{col}]") == 1, col
    assert any(flt["type"] == "TopN" for d in docs for flt in d.get("filterConfig", {}).get("filters", []))


def test_cohort_visuals_skip_incomplete_month(tmp_path):
    pbip.build(tmp_path)
    seen = 0
    for f in (tmp_path / "LogiPulse.Report").rglob("visual.json"):
        text = f.read_text(encoding="utf-8")
        if "agg_cohort_retention.months_since_first" in text:
            assert "Retention Rate (tháng trọn)" in text, f
            seen += 1
    assert seen == 2


def test_headline_cards_do_not_add_incompatible_rows(tmp_path):
    m = _measures()
    for name in ("Revenue at Risk P50", "Revenue at Risk P95"):
        assert "SUM(" not in m[name][0], f"{name}: kịch bản loại trừ nhau, không cộng phân vị"
    pbip.build(tmp_path)
    cards = []
    for f in (tmp_path / "LogiPulse.Report").rglob("visual.json"):
        d = json.loads(f.read_text(encoding="utf-8"))
        if d["visual"]["visualType"] == "card":
            cards.append(d)
    refs = {c["visual"]["query"]["queryState"]["Values"]["projections"][0]["queryRef"]: c for c in cards}
    assert "_Measures.Retention Rate" not in refs
    assert len(refs["_Measures.Retention Rate (tháng trọn)"]["filterConfig"]["filters"]) == 2
    title = refs["_Measures.Revenue at Risk P95"]["visual"]["visualContainerObjects"]["title"][0]["properties"]["text"]
    assert title["expr"]["Measure"]["Property"] == "Revenue at Risk Title"
