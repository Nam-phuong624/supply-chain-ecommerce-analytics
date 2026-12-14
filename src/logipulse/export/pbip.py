"""Sinh dự án Power BI dạng văn bản (PBIP: TMDL semantic model + PBIR report) từ data contract.

Chạy: python -m logipulse.export.pbip  -> ghi powerbi/ (tất định: lineageTag = uuid5 theo tên).
Mọi cột/measure mà visual tham chiếu được kiểm tra tồn tại trước khi ghi.
"""
from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path

import yaml

from logipulse.config import ROOT

PBI = ROOT / "powerbi"
SM = PBI / "LogiPulse.SemanticModel"
RPT = PBI / "LogiPulse.Report"
NS = uuid.UUID("6f1c1d2e-8a51-4f0b-9b38-3c3f5b0e7a11")
SCHEMA = "https://developer.microsoft.com/json-schemas/fabric"
EXCLUDE = {"fct_parcel_event", "fct_session_sample", "pipeline_run_log"}
TYPE = {"string": "string", "int": "int64", "float": "double", "bool": "boolean", "date": "dateTime", "timestamp": "dateTime"}
FMT_VND = '#,0 "₫"'


def tag(*parts: str) -> str:
    return str(uuid.uuid5(NS, "|".join(parts)))


def q(name: str) -> str:
    """Trích dẫn tên TMDL khi cần."""
    return name if name.replace("_", "").isalnum() and not name[0].isdigit() else "'" + name.replace("'", "''") + "'"


# ---------------------------------------------------------------- bảng


def model_tables() -> dict[str, dict[str, str]]:
    marts = yaml.safe_load((ROOT / "contracts" / "marts_contract.yml").read_text(encoding="utf-8"))["tables"]
    ana = yaml.safe_load((ROOT / "contracts" / "analytics_contract.yml").read_text(encoding="utf-8"))["tables"]
    out = {t: {c: s["type"] for c, s in spec["columns"].items()} for t, spec in marts.items() if t not in EXCLUDE}
    out.update({f"analytics_{t}": {c: s["type"] for c, s in spec["columns"].items()} for t, spec in ana.items()})
    out["dim_date"]["month_start"] = "date"  # dbt đã xuất cột này; dùng làm trục tháng cho biểu đồ xu hướng
    return out


KEY_COLS = {"order_date_key", "date_key", "customer_id", "order_id", "sku", "supplier_id", "lane_id", "parcel_id",
            "shipment_id", "po_id", "review_id", "return_id", "issue_id", "event_id"}


def fmt_for(col: str, typ: str) -> str | None:
    if col.endswith("_vnd"):
        return FMT_VND
    if col.endswith("_usd"):
        return '"$"#,0'
    if typ == "date":
        return "dd/mm/yyyy"
    if typ == "timestamp":
        return "dd/mm/yyyy hh:nn"
    if col in ("magnitude_pct", "discount_pct"):  # dữ liệu đã ở đơn vị phần trăm, không nhân 100 lần nữa
        return r"0.0\%"
    if col.endswith(("_pct", "_rate", "_share")) or col in ("pct_vs_2023_baseline", "retention_rate", "fill_rate"):
        return "0.0%"
    if typ == "float":
        return "#,0.00"
    return None


def table_tmdl(name: str, cols: dict[str, str]) -> str:
    lines = [f"table {q(name)}", f"\tlineageTag: {tag('table', name)}"]
    if name == "dim_date":
        lines.append("\tdataCategory: Time")
    lines.append("")
    is_fact = name.startswith(("fct_", "analytics_", "agg_", "dq_"))
    for c, t in cols.items():
        lines += [f"\tcolumn {q(c)}", f"\t\tdataType: {TYPE[t]}"]
        f = fmt_for(c, t)
        if f:
            lines.append(f"\t\tformatString: {f}")
        if name == "dim_date" and c == "date":
            lines.append("\t\tisKey")
        if is_fact and c in KEY_COLS:
            lines.append("\t\tisHidden")
        lines += [f"\t\tlineageTag: {tag('col', name, c)}",
                  f"\t\tsummarizeBy: {'sum' if t in ('int', 'float') and not c.endswith(('_key', '_id')) else 'none'}",
                  f"\t\tsourceColumn: {c}", "", "\t\tannotation SummarizationSetBy = Automatic", ""]
    src = name if not name.startswith("analytics_") else name
    col_list = ", ".join(f'"{c}"' for c in cols)
    lines += [f"\tpartition {q(name)} = m", "\t\tmode: import", "\t\tsource =", "\t\t\t\tlet",
              f'\t\t\t\t    Source = fnLoad("{src}"),',
              f"\t\t\t\t    Selected = Table.SelectColumns(Source, {{{col_list}}})", "\t\t\t\tin", "\t\t\t\t    Selected", ""]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- quan hệ

RELATIONSHIPS = [  # (from_table, from_col, to_table, to_col, active)
    ("fct_order", "order_date_key", "dim_date", "date_key", True),
    ("fct_order", "customer_id", "dim_customer", "customer_id", True),
    ("fct_order", "ship_to_province_code", "dim_province", "province_code", True),
    ("fct_order", "warehouse_id", "dim_warehouse", "warehouse_id", True),
    ("fct_order", "campaign_code", "dim_campaign", "campaign_code", True),
    ("fct_order_item", "order_id", "fct_order", "order_id", True),
    ("fct_order_item", "sku", "dim_product", "sku", True),
    ("fct_parcel", "order_id", "fct_order", "order_id", True),
    ("fct_parcel", "carrier_code", "dim_carrier", "carrier_code", True),
    # tỉnh nhận của kiện trùng tỉnh giao của đơn: quan hệ trực tiếp để inactive (tránh đường lọc mơ hồ) -> USERELATIONSHIP
    ("fct_parcel", "dest_province_code", "dim_province", "province_code", False),
    ("fct_parcel", "delivered_date", "dim_date", "date", False),
    ("fct_inbound_shipment", "lane_id", "dim_lane", "lane_id", True),
    ("fct_inbound_shipment", "supplier_id", "dim_supplier", "supplier_id", True),
    ("fct_inbound_shipment", "dest_warehouse_id", "dim_warehouse", "warehouse_id", True),
    ("fct_inbound_shipment", "booking_date", "dim_date", "date", True),
    ("fct_inbound_shipment", "ata_port", "dim_date", "date", False),
    ("fct_po_line", "sku", "dim_product", "sku", True),
    ("fct_inventory_daily", "date_key", "dim_date", "date_key", True),
    ("fct_inventory_daily", "sku", "dim_product", "sku", True),
    ("fct_inventory_daily", "warehouse_id", "dim_warehouse", "warehouse_id", True),
    ("fct_port_daily", "port_code", "dim_port", "port_code", True),
    ("fct_port_daily", "date_key", "dim_date", "date_key", True),
    ("fct_chokepoint_daily", "chokepoint_code", "dim_chokepoint", "chokepoint_code", True),
    ("fct_chokepoint_daily", "date_key", "dim_date", "date_key", True),
    ("fct_weather_daily", "province_code", "dim_province", "province_code", True),
    ("fct_weather_daily", "date_key", "dim_date", "date_key", True),
    ("fct_review", "order_id", "fct_order", "order_id", True),
    ("fct_return", "order_id", "fct_order", "order_id", True),
    ("fct_funnel_daily", "date_key", "dim_date", "date_key", True),
    ("fct_gscpi_monthly", "month_start", "dim_date", "date", True),
    ("dim_product", "supplier_id", "dim_supplier", "supplier_id", True),
    ("analytics_customer_scores", "customer_id", "dim_customer", "customer_id", True),
    ("analytics_safety_stock", "sku", "dim_product", "sku", True),
    ("analytics_safety_stock", "warehouse_id", "dim_warehouse", "warehouse_id", True),
    ("analytics_chokepoint_events", "chokepoint_code", "dim_chokepoint", "chokepoint_code", True),
    ("analytics_lp_allocation", "province_code", "dim_province", "province_code", True),
    ("analytics_lp_allocation", "carrier_code", "dim_carrier", "carrier_code", True),
]


def relationships_tmdl() -> str:
    out = []
    for ft, fc, tt, tc, active in RELATIONSHIPS:
        out += [f"relationship {tag('rel', ft, fc, tt, tc)}"]
        if not active:
            out.append("\tisActive: false")
        out += [f"\tfromColumn: {q(ft)}.{q(fc)}", f"\ttoColumn: {q(tt)}.{q(tc)}", ""]
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- measure

def forecast_dax(col: str) -> str:
    """Bảng forecast chứa nhiều cấp và nhiều mô hình cho cùng ngày: luôn lọc về đúng một (mặc định toàn quốc, reconciled)."""
    # ALLSELECTED: chỉ đọc lựa chọn của slicer; nếu không, trục ngày tự thu về cấp duy nhất có ở ngày đó (vd. chỉ có cảng)
    return ('VAR lvl = CALCULATE(SELECTEDVALUE(analytics_forecast[level], "national"), ALLSELECTED(analytics_forecast))\n'
            'VAR mdl = CALCULATE(SELECTEDVALUE(analytics_forecast[model], IF(lvl = "port", "ses", "reconciled")), '
            'ALLSELECTED(analytics_forecast))\n'
            f'RETURN CALCULATE(SUM(analytics_forecast[{col}]), analytics_forecast[level] = lvl, analytics_forecast[model] = mdl)')


def full_month(measure: str) -> str:
    """Chỉ trả giá trị cho tháng đã trọn dữ liệu: tháng cuối mới có vài ngày sẽ rơi giả trên đường xu hướng."""
    return ('VAR last = CALCULATE(MAX(fct_order[order_ts_local]), REMOVEFILTERS())\n'
            f'RETURN IF(EOMONTH(MAX(dim_date[date]), 0) <= last, [{measure}])')


def transit_by_period(op: str) -> str:
    """Ngày đi biển trước (<) hoặc từ (>=) mốc gián đoạn phát hiện được tại Bab el-Mandeb."""
    return ('VAR d = MINX(FILTER(ALL(analytics_chokepoint_events), analytics_chokepoint_events[chokepoint_code] = "BAB_EL_MANDEB" '
            '&& analytics_chokepoint_events[direction] = "drop"), analytics_chokepoint_events[start_date])\n'
            f'RETURN CALCULATE([Inbound Ocean Transit Days], fct_inbound_shipment[booking_date] {op} d)')


# các bước cầu lợi nhuận: (nhãn, DAX có dấu); tổng các bước đúng bằng Contribution Margin
MARGIN_STEPS = [
    ("Doanh thu thuần", "SUM(fct_order[net_revenue_vnd])"),
    ("Giá vốn", "-SUM(fct_order[cogs_vnd])"),
    ("Cước nhập khẩu", "-SUM(fct_order[landed_freight_vnd])"),
    ("Giao chặng cuối", "-SUM(fct_order[last_mile_cost_vnd])"),
    ("Thanh toán và COD", "-(SUM(fct_order[payment_fee_vnd]) + SUM(fct_order[cod_fee_vnd]))"),
    ("Đóng gói và hoàn", "-(SUM(fct_order[pick_pack_vnd]) + SUM(fct_order[return_cost_vnd]))"),
]


def margin_bridge_dax() -> str:
    cases = ",\n".join(f"    {i}, {dax}" for i, (_, dax) in enumerate(MARGIN_STEPS, 1))
    return f"SWITCH(SELECTEDVALUE(_MarginSteps[Step Order]),\n{cases}\n)"


MEASURES: list[tuple[str, str, str, str]] = [  # (tên, DAX, format, thư mục)
    ("GMV", "CALCULATE(SUM(fct_order[gmv_vnd]), fct_order[is_cancelled] = FALSE())", FMT_VND, "Thương mại"),
    ("Orders", "CALCULATE(COUNTROWS(fct_order), fct_order[is_cancelled] = FALSE())", "#,0", "Thương mại"),
    ("AOV", "DIVIDE([GMV], [Orders])", FMT_VND, "Thương mại"),
    ("Cancel Rate %", "DIVIDE(CALCULATE(COUNTROWS(fct_order), fct_order[is_cancelled] = TRUE()), COUNTROWS(fct_order))", "0.0%", "Thương mại"),
    ("Units", "CALCULATE(SUM(fct_order[units]), fct_order[is_cancelled] = FALSE())", "#,0", "Thương mại"),
    ("Orders LY", "CALCULATE([Orders], SAMEPERIODLASTYEAR(dim_date[date]))", "#,0", "Thương mại"),
    ("GMV LY", "CALCULATE([GMV], SAMEPERIODLASTYEAR(dim_date[date]))", FMT_VND, "Thương mại"),
    ("GMV YoY %", "VAR ly = [GMV LY] RETURN DIVIDE([GMV] - ly, ly)", "0.0%", "Thương mại"),
    ("GMV MTD", "TOTALMTD([GMV], dim_date[date])", FMT_VND, "Thương mại"),
    ("GMV YTD", "TOTALYTD([GMV], dim_date[date])", FMT_VND, "Thương mại"),
    ("COD Share %", "DIVIDE(CALCULATE([Orders], fct_order[payment_method] = \"cod\"), [Orders])", "0.0%", "Thương mại"),
    ("Express Share %", "DIVIDE(CALCULATE([Orders], fct_order[service_level] = \"express\"), [Orders])", "0.0%", "Thương mại"),
    ("Return Rate %", "DIVIDE(CALCULATE(COUNTROWS(fct_order), fct_order[is_returned] = TRUE(), fct_order[order_status] IN {\"delivered\", \"returned\"}), "
                      "CALCULATE(COUNTROWS(fct_order), fct_order[order_status] IN {\"delivered\", \"returned\"}))", "0.0%", "Thương mại"),
    ("Product Sales", "CALCULATE(SUM(fct_order_item[line_amount_vnd]), fct_order[is_cancelled] = FALSE())", FMT_VND, "Thương mại"),
    ("Cumulative GMV %",
     "VAR cur = [Product Sales]\nVAR tbl = ADDCOLUMNS(ALLSELECTED(dim_product[sku]), \"@g\", [Product Sales])\n"
     "RETURN DIVIDE(SUMX(FILTER(tbl, [@g] >= cur), [@g]), SUMX(tbl, [@g]))", "0.0%", "Thương mại"),
    ("GMV (tháng trọn)", full_month("GMV"), FMT_VND, "Biểu đồ"),
    ("GMV cùng kỳ (tháng trọn)", full_month("GMV LY"), FMT_VND, "Biểu đồ"),
    ("OTD % (tháng trọn)", full_month("OTD %"), "0.0%", "Biểu đồ"),
    ("Transit tuyến qua Biển Đỏ", "CALCULATE([Inbound Ocean Transit Days], dim_lane[is_redsea_exposed] = TRUE())", "0.0", "Biểu đồ"),
    ("Transit tuyến khác", "CALCULATE([Inbound Ocean Transit Days], dim_lane[is_redsea_exposed] = FALSE())", "0.0", "Biểu đồ"),
    ("Transit trước gián đoạn", transit_by_period("<"), "0.0", "Biểu đồ"),
    ("Transit từ gián đoạn", transit_by_period(">="), "0.0", "Biểu đồ"),
    ("Eo biển so với 2023 (90 ngày)",
     "VAR last = CALCULATE(MAX(fct_chokepoint_daily[date]), REMOVEFILTERS())\n"
     "RETURN CALCULATE([Chokepoint Transits vs 2023 %], DATESINPERIOD(dim_date[date], last, -90, DAY))", "0.0%", "Biểu đồ"),
    ("Retention Rate (tháng trọn)",
     "VAR last = CALCULATE(MAX(fct_order[order_ts_local]), REMOVEFILTERS())\n"
     "RETURN CALCULATE([Retention Rate], FILTER(agg_cohort_retention, "
     "EOMONTH(EDATE(agg_cohort_retention[cohort_month], agg_cohort_retention[months_since_first]), 0) <= last))", "0.0%", "Biểu đồ"),
    ("Margin Bridge", margin_bridge_dax(), FMT_VND, "Biểu đồ"),
    ("Phiên", "SUM(fct_funnel_daily[sessions])", "#,0", "Biểu đồ"),
    ("Xem sản phẩm", "SUM(fct_funnel_daily[product_views])", "#,0", "Biểu đồ"),
    ("Thêm giỏ", "SUM(fct_funnel_daily[add_to_cart])", "#,0", "Biểu đồ"),
    ("Thanh toán", "SUM(fct_funnel_daily[checkout_start])", "#,0", "Biểu đồ"),
    ("Đặt đơn", "SUM(fct_funnel_daily[orders_placed])", "#,0", "Biểu đồ"),
    ("SKU GMV Rank", "RANKX(ALLSELECTED(dim_product[sku]), [Product Sales], , DESC, Dense)", "#,0", "Thương mại"),
    ("OTD %", "DIVIDE(CALCULATE(COUNTROWS(fct_parcel), fct_parcel[is_on_time] = TRUE()), "
              "CALCULATE(COUNTROWS(fct_parcel), fct_parcel[parcel_status] = \"delivered\"))", "0.0%", "Giao hàng"),
    ("OTD % LY", "CALCULATE([OTD %], SAMEPERIODLASTYEAR(dim_date[date]))", "0.0%", "Giao hàng"),
    ("OTD % by Delivery Date", "CALCULATE([OTD %], USERELATIONSHIP(fct_parcel[delivered_date], dim_date[date]))", "0.0%", "Giao hàng"),
    ("OTD % by Dest Province", "CALCULATE([OTD %], USERELATIONSHIP(fct_parcel[dest_province_code], dim_province[province_code]), "
                               "CROSSFILTER(fct_parcel[order_id], fct_order[order_id], None))", "0.0%", "Giao hàng"),
    ("Delivered Parcels", "CALCULATE(COUNTROWS(fct_parcel), fct_parcel[parcel_status] = \"delivered\")", "#,0", "Giao hàng"),
    ("Avg Last Mile Hours", "CALCULATE(AVERAGE(fct_parcel[last_mile_hours]), fct_parcel[parcel_status] = \"delivered\")", "0.0", "Giao hàng"),
    ("Late Parcels", "CALCULATE(COUNTROWS(fct_parcel), fct_parcel[is_on_time] = FALSE())", "#,0", "Giao hàng"),
    ("Failed Delivery %", "DIVIDE(CALCULATE(COUNTROWS(fct_parcel), fct_parcel[parcel_status] IN {\"failed\", \"returned_to_sender\"}), "
                          "CALCULATE(COUNTROWS(fct_parcel), fct_parcel[parcel_status] IN {\"delivered\", \"failed\", \"returned_to_sender\"}))", "0.0%", "Giao hàng"),
    ("OTD Weekly Parcels", "[Delivered Parcels]", "#,0", "Giao hàng"),
    ("OTD Center Line", "CALCULATE([OTD %], ALLSELECTED(dim_date))", "0.0%", "Giao hàng"),
    ("OTD UCL", "VAR p = [OTD Center Line] VAR n = [Delivered Parcels] RETURN IF(n > 0, MIN(1, p + 3 * SQRT(p * (1 - p) / n)))", "0.0%", "Giao hàng"),
    ("OTD LCL", "VAR p = [OTD Center Line] VAR n = [Delivered Parcels] RETURN IF(n > 0, MAX(0, p - 3 * SQRT(p * (1 - p) / n)))", "0.0%", "Giao hàng"),
    ("Avg Rating", "AVERAGE(fct_review[rating])", "0.00", "Khách hàng"),
    ("Low Rating Share %", "DIVIDE(CALCULATE(COUNTROWS(fct_review), fct_review[rating] <= 2), COUNTROWS(fct_review))", "0.0%", "Khách hàng"),
    ("Retention Rate", "DIVIDE(SUM(agg_cohort_retention[active_customers]), SUM(agg_cohort_retention[cohort_size]))", "0.0%", "Khách hàng"),
    ("Customers Active 90D", "CALCULATE(DISTINCTCOUNT(fct_order[customer_id]), DATESINPERIOD(dim_date[date], MAX(dim_date[date]), -90, DAY))", "#,0", "Khách hàng"),
    ("Churn Prob Avg", "AVERAGE(analytics_customer_scores[churn_prob_180d])", "0.0%", "Khách hàng"),
    ("CLV 12M", "SUM(analytics_customer_scores[clv_12m_vnd])", FMT_VND, "Khách hàng"),
    ("Session Conversion %", "DIVIDE(SUM(fct_funnel_daily[orders_placed]), SUM(fct_funnel_daily[sessions]))", "0.00%", "Phễu"),
    ("Cart Rate %", "DIVIDE(SUM(fct_funnel_daily[add_to_cart]), SUM(fct_funnel_daily[product_views]))", "0.0%", "Phễu"),
    ("Checkout Rate %", "DIVIDE(SUM(fct_funnel_daily[checkout_start]), SUM(fct_funnel_daily[add_to_cart]))", "0.0%", "Phễu"),
    ("Stockout View Share %", "DIVIDE(SUM(fct_funnel_daily[stockout_views]), SUM(fct_funnel_daily[product_views]))", "0.0%", "Phễu"),
    ("Stockout Rate %", "DIVIDE(CALCULATE(COUNTROWS(fct_inventory_daily), fct_inventory_daily[is_stockout] = TRUE()), COUNTROWS(fct_inventory_daily))", "0.0%", "Tồn kho"),
    ("Days of Cover", "AVERAGE(fct_inventory_daily[days_of_cover])", "0.0", "Tồn kho"),
    ("Safety Stock Units", "SUM(analytics_safety_stock[safety_stock_units])", "#,0", "Tồn kho"),
    ("Reorder Point Gap", "SUM(analytics_safety_stock[reorder_point_units]) - SUM(analytics_safety_stock[current_reorder_point_units])", "#,0", "Tồn kho"),
    ("Inbound Ocean Transit Days", "CALCULATE(AVERAGE(fct_inbound_shipment[ocean_transit_days]), fct_inbound_shipment[mode] <> \"truck\")", "0.0", "Nhập khẩu"),
    ("Inbound Transit by Arrival", "CALCULATE([Inbound Ocean Transit Days], USERELATIONSHIP(fct_inbound_shipment[ata_port], dim_date[date]))", "0.0", "Nhập khẩu"),
    ("ETA Delay Days", "AVERAGE(fct_inbound_shipment[eta_delay_days])", "0.0", "Nhập khẩu"),
    ("Avg Port Dwell Days", "AVERAGE(fct_inbound_shipment[port_dwell_days])", "0.0", "Nhập khẩu"),
    ("Freight Cost per TEU", "CALCULATE(DIVIDE(SUM(fct_inbound_shipment[freight_cost_usd]), SUM(fct_inbound_shipment[teu])), fct_inbound_shipment[mode] <> \"truck\")", '"$"#,0', "Nhập khẩu"),
    ("Diversion-era Transit Delta",
     "VAR d = MINX(FILTER(ALL(analytics_chokepoint_events), analytics_chokepoint_events[chokepoint_code] = \"BAB_EL_MANDEB\" "
     "&& analytics_chokepoint_events[direction] = \"drop\"), analytics_chokepoint_events[start_date])\n"
     "VAR ea = CALCULATE([Inbound Ocean Transit Days], dim_lane[is_redsea_exposed] = TRUE(), fct_inbound_shipment[booking_date] >= d)\n"
     "VAR eb = CALCULATE([Inbound Ocean Transit Days], dim_lane[is_redsea_exposed] = TRUE(), fct_inbound_shipment[booking_date] < d)\n"
     "VAR oa = CALCULATE([Inbound Ocean Transit Days], dim_lane[is_redsea_exposed] = FALSE(), fct_inbound_shipment[booking_date] >= d)\n"
     "VAR ob = CALCULATE([Inbound Ocean Transit Days], dim_lane[is_redsea_exposed] = FALSE(), fct_inbound_shipment[booking_date] < d)\n"
     "RETURN IF(NOT ISBLANK(ea) && NOT ISBLANK(eb), (ea - eb) - (oa - ob))",
     "0.0", "Nhập khẩu"),
    ("Chokepoint Transits vs 2023 %", "AVERAGE(fct_chokepoint_daily[pct_vs_2023_baseline])", "0.0%", "Vĩ mô"),
    ("Chokepoint Transits", "SUM(fct_chokepoint_daily[n_total])", "#,0", "Vĩ mô"),
    ("Port Calls 7D", "AVERAGE(fct_port_daily[portcalls_7d_avg])", "0.0", "Vĩ mô"),
    ("GSCPI", "AVERAGE(fct_gscpi_monthly[gscpi])", "0.00", "Vĩ mô"),
    ("Heavy Rain Days", "CALCULATE(COUNTROWS(fct_weather_daily), fct_weather_daily[is_heavy_rain] = TRUE())", "#,0", "Vĩ mô"),
    ("Contribution Margin", "SUM(fct_order[contribution_margin_vnd])", FMT_VND, "Chi phí"),
    ("Net Revenue", "SUM(fct_order[net_revenue_vnd])", FMT_VND, "Chi phí"),
    ("Margin %", "DIVIDE([Contribution Margin], [Net Revenue])", "0.0%", "Chi phí"),
    ("Cost to Serve per Order", "DIVIDE(CALCULATE(SUM(fct_order[cost_to_serve_vnd]), fct_order[is_cancelled] = FALSE()), [Orders])", FMT_VND, "Chi phí"),
    ("Last Mile Cost per Order", "DIVIDE(CALCULATE(SUM(fct_order[last_mile_cost_vnd]), fct_order[is_cancelled] = FALSE()), [Orders])", FMT_VND, "Chi phí"),
    ("Loss-making Orders %", "DIVIDE(CALCULATE([Orders], fct_order[contribution_margin_vnd] < 0), [Orders])", "0.0%", "Chi phí"),
    ("LP Cost Current", "CALCULATE(SUMX(analytics_lp_allocation, analytics_lp_allocation[parcels_per_day] * analytics_lp_allocation[cost_per_parcel_vnd]), analytics_lp_allocation[scenario] = \"current\")", FMT_VND, "Chi phí"),
    ("LP Cost Optimized", "CALCULATE(SUMX(analytics_lp_allocation, analytics_lp_allocation[parcels_per_day] * analytics_lp_allocation[cost_per_parcel_vnd]), analytics_lp_allocation[scenario] = \"optimized\")", FMT_VND, "Chi phí"),
    ("Optimized Cost Saving %", "DIVIDE([LP Cost Current] - [LP Cost Optimized], [LP Cost Current])", "0.0%", "Chi phí"),
    ("Revenue at Risk P50", "CALCULATE(MAX(analytics_scenario_results[p50]), analytics_scenario_results[metric] = \"revenue_at_risk_vnd\")", FMT_VND, "Kịch bản"),
    ("Revenue at Risk P95", "CALCULATE(MAX(analytics_scenario_results[p95]), analytics_scenario_results[metric] = \"revenue_at_risk_vnd\")", FMT_VND, "Kịch bản"),
    ("Revenue at Risk Title",
     "VAR worst = [Revenue at Risk P95]\n"
     "RETURN \"P95: \" & MAXX(FILTER(analytics_scenario_results, analytics_scenario_results[metric] = \"revenue_at_risk_vnd\" "
     "&& analytics_scenario_results[p95] = worst), analytics_scenario_results[scenario_name])", None, "Kịch bản"),
    ("Daily GMV Avg", "AVERAGEX(VALUES(dim_date[date]), [GMV])", FMT_VND, "Kịch bản"),
    ("Scenario Revenue Impact",
     "VAR months = [Diversion Months Value]\nVAR sens = [Stockout Sensitivity Value]\n"
     "RETURN -[Daily GMV Avg] * 30 * months * sens * (1 + [Freight Increase Value])",
     FMT_VND, "Kịch bản"),
    ("Forecast P10", forecast_dax("yhat_p10"), "#,0", "Dự báo"),
    ("Forecast P50", forecast_dax("yhat_p50"), "#,0", "Dự báo"),
    ("Forecast P90", forecast_dax("yhat_p90"), "#,0", "Dự báo"),
    ("Forecast Actual", forecast_dax("actual"), "#,0", "Dự báo"),
    ("Happy Path Share", "CALCULATE(SUM(analytics_process_variants[case_share]), analytics_process_variants[is_happy_path] = TRUE())", "0.0%", "Quy trình"),
    ("Data As Of", "MAX(fct_order[order_ts_local])", "dd/mm/yyyy", "Chất lượng dữ liệu"),
    ("Rows Quarantined", "CALCULATE(COUNTROWS(dq_issue_log), dq_issue_log[action] = \"quarantined\")", "#,0", "Chất lượng dữ liệu"),
    ("DQ Issues", "COUNTROWS(dq_issue_log)", "#,0", "Chất lượng dữ liệu"),
]

WHATIF = [  # (bảng, cột, GENERATESERIES args, mặc định, measure, format, kiểu)
    ("_WhatIf_DiversionMonths", "Diversion Months", "0, 12, 1", "3", "Diversion Months Value", "0", "int64"),
    ("_WhatIf_FreightIncrease", "Freight Increase", "0, 1, 0.05", "0.2", "Freight Increase Value", "0%", "double"),
    ("_WhatIf_StockoutSensitivity", "Stockout Sensitivity", "0, 0.2, 0.01", "0.02", "Stockout Sensitivity Value", "0%", "double"),
]


def measures_tmdl() -> str:
    lines = ["table _Measures", f"\tlineageTag: {tag('table', '_Measures')}", ""]
    for name, dax, fmt, folder in MEASURES:
        body = dax.split("\n")
        if len(body) == 1:
            lines.append(f"\tmeasure {q(name)} = {dax}")
        else:
            lines.append(f"\tmeasure {q(name)} =")
            lines += [f"\t\t\t{b}" for b in body]
        lines += [*([f"\t\tformatString: {fmt}"] if fmt else []), f"\t\tdisplayFolder: {folder}", f"\t\tlineageTag: {tag('measure', name)}", ""]
    lines += ["\tcolumn Dummy", "\t\tdataType: string", "\t\tisHidden", f"\t\tlineageTag: {tag('col', '_Measures', 'Dummy')}",
              "\t\tsummarizeBy: none", "\t\tisNameInferred", "\t\tsourceColumn: [Dummy]", "",
              "\tpartition _Measures = calculated", "\t\tmode: import", '\t\tsource = ROW("Dummy", BLANK())', ""]
    return "\n".join(lines) + "\n"


def whatif_tmdl(table: str, col: str, series: str, default: str, measure: str, fmt: str, dtype: str) -> str:
    return "\n".join([
        f"table {q(table)}", f"\tlineageTag: {tag('table', table)}", "",
        f"\tmeasure {q(measure)} = SELECTEDVALUE({q(table)}[{col}], {default})", f"\t\tformatString: {fmt}",
        f"\t\tlineageTag: {tag('measure', measure)}", "",
        f"\tcolumn {q(col)}", f"\t\tdataType: {dtype}", f"\t\tformatString: {fmt}", f"\t\tlineageTag: {tag('col', table, col)}",
        "\t\tsummarizeBy: none", "\t\tsourceColumn: [Value]", "", "\t\textendedProperty ParameterMetadata =", "\t\t\t\t{", '\t\t\t\t  "version": 0',
        "\t\t\t\t}", "",
        f"\tpartition {q(table)} = calculated", "\t\tmode: import", f"\t\tsource = GENERATESERIES({series})", ""]) + "\n"


def timecalc_tmdl() -> str:
    items = [("Current", "SELECTEDMEASURE()"),
             ("LY", "CALCULATE(SELECTEDMEASURE(), SAMEPERIODLASTYEAR(dim_date[date]))"),
             ("YoY", "SELECTEDMEASURE() - CALCULATE(SELECTEDMEASURE(), SAMEPERIODLASTYEAR(dim_date[date]))"),
             ("YoY %", "VAR ly = CALCULATE(SELECTEDMEASURE(), SAMEPERIODLASTYEAR(dim_date[date])) RETURN DIVIDE(SELECTEDMEASURE() - ly, ly)"),
             ("MTD", "CALCULATE(SELECTEDMEASURE(), DATESMTD(dim_date[date]))"),
             ("YTD", "CALCULATE(SELECTEDMEASURE(), DATESYTD(dim_date[date]))")]
    lines = ["table _TimeCalc", f"\tlineageTag: {tag('table', '_TimeCalc')}", "", "\tcalculationGroup", "\t\tprecedence: 1", ""]
    for i, (n, e) in enumerate(items):
        lines += [f"\t\tcalculationItem {q(n)} = {e}", f"\t\t\tordinal: {i}", ""]
        if n == "YoY %":
            lines[-1:-1] = ['\t\t\tformatStringDefinition = "0.0%"']
    lines += ["\tcolumn 'Time Calc'", "\t\tdataType: string", f"\t\tlineageTag: {tag('col', '_TimeCalc', 'Time Calc')}",
              "\t\tsummarizeBy: none", "\t\tsourceColumn: Name", "\t\tsortByColumn: Ordinal", "",
              "\tcolumn Ordinal", "\t\tdataType: int64", "\t\tisHidden", f"\t\tlineageTag: {tag('col', '_TimeCalc', 'Ordinal')}",
              "\t\tsummarizeBy: sum", "\t\tsourceColumn: Ordinal", ""]
    return "\n".join(lines) + "\n"


FIELD_PARAM = ["GMV", "Orders", "OTD %", "Avg Rating", "Contribution Margin", "Cost to Serve per Order", "Stockout Rate %",
               "Inbound Ocean Transit Days"]


def marginsteps_tmdl() -> str:
    rows = ",\n".join(f'\t\t\t\t    ("{name}", {i})' for i, (name, _) in enumerate(MARGIN_STEPS, 1))
    t = "_MarginSteps"
    return "\n".join([
        f"table {t}", f"\tlineageTag: {tag('table', t)}", "",
        "\tcolumn Step", "\t\tdataType: string", f"\t\tlineageTag: {tag('col', t, 'Step')}", "\t\tsummarizeBy: none",
        "\t\tsourceColumn: [Value1]", "\t\tsortByColumn: 'Step Order'", "",
        "\tcolumn 'Step Order'", "\t\tdataType: int64", "\t\tisHidden", f"\t\tlineageTag: {tag('col', t, 'Step Order')}",
        "\t\tsummarizeBy: none", "\t\tsourceColumn: [Value2]", "",
        f"\tpartition {t} = calculated", "\t\tmode: import", "\t\tsource =", "\t\t\t\t{", rows, "\t\t\t\t}", ""]) + "\n"


def fieldparams_tmdl() -> str:
    rows = ",\n".join(f'\t\t\t\t    ("{m}", NAMEOF(\'_Measures\'[{m}]), {i})' for i, m in enumerate(FIELD_PARAM))
    t = "_FieldParams"
    return "\n".join([
        f"table {t}", f"\tlineageTag: {tag('table', t)}", "",
        "\tcolumn 'KPI'", "\t\tdataType: string", f"\t\tlineageTag: {tag('col', t, 'KPI')}", "\t\tsummarizeBy: none",
        "\t\tsourceColumn: [Value1]", "\t\tsortByColumn: 'KPI Order'", "", "\t\trelatedColumnDetails", "\t\t\tgroupByColumn: 'KPI Fields'", "",
        "\tcolumn 'KPI Fields'", "\t\tdataType: string", "\t\tisHidden", f"\t\tlineageTag: {tag('col', t, 'KPI Fields')}",
        "\t\tsummarizeBy: none", "\t\tsourceColumn: [Value2]", "", "\t\textendedProperty ParameterMetadata =", "\t\t\t\t{",
        '\t\t\t\t  "version": 3,', '\t\t\t\t  "kind": 2', "\t\t\t\t}", "",
        "\tcolumn 'KPI Order'", "\t\tdataType: int64", "\t\tisHidden", f"\t\tlineageTag: {tag('col', t, 'KPI Order')}",
        "\t\tsummarizeBy: sum", "\t\tsourceColumn: [Value3]", "",
        f"\tpartition {t} = calculated", "\t\tmode: import", "\t\tsource =", "\t\t\t\t{", rows, "\t\t\t\t}", ""]) + "\n"


EXPRESSIONS = '''expression DataRoot = "C:\\LogiPulse\\exports\\powerbi\\" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]
\tlineageTag: {t1}
\tqueryGroup: Parameters

\tannotation PBI_ResultType = Text

expression fnLoad =
\t\t(name as text) as table =>
\t\t    if Text.StartsWith(DataRoot, "http")
\t\t    then Parquet.Document(Web.Contents(DataRoot, [RelativePath = name & ".parquet"]))
\t\t    else Parquet.Document(File.Contents(DataRoot & name & ".parquet"))
\tlineageTag: {t2}
\tqueryGroup: Functions

\tannotation PBI_ResultType = Function

'''


def model_tmdl(tables: list[str]) -> str:
    lines = ["model Model", "\tculture: vi-VN", "\tdefaultPowerBIDataSourceVersion: powerBI_V3", "\tdiscourageImplicitMeasures",
             "\tsourceQueryCulture: vi-VN", "\tdataAccessOptions", "\t\tlegacyRedirects", "\t\treturnErrorValuesAsNull", "",
             '\tannotation PBI_QueryOrder = ["DataRoot","fnLoad"]', "",
             "queryGroup Parameters", "", "queryGroup Functions", ""]
    lines += [f"ref table {q(t)}" for t in tables]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- báo cáo (PBIR)

def _field(ref: str, tables: dict[str, dict[str, str]], measures: set[str]) -> dict:
    """'GMV' -> measure; 'dim_date.date' -> column. Kiểm tra tồn tại."""
    if "." in ref and ref.split(".", 1)[0] in tables:
        t, c = ref.split(".", 1)
        assert c in tables[t], f"cột không tồn tại: {ref}"
        return {"Column": {"Expression": {"SourceRef": {"Entity": t}}, "Property": c}}
    if ref.startswith("@"):  # cột của bảng phụ (what-if, field param, calc group): @bảng.cột
        t, c = ref[1:].split(".", 1)
        return {"Column": {"Expression": {"SourceRef": {"Entity": t}}, "Property": c}}
    assert ref in measures, f"measure không tồn tại: {ref}"
    return {"Measure": {"Expression": {"SourceRef": {"Entity": "_Measures"}}, "Property": ref}}


def visual(vid: str, vtype: str, pos: tuple[int, int, int, int], roles: dict[str, list[str]], tables, measures,
           title: str | None = None, extra: dict | None = None) -> dict:
    qs = {}
    for role, refs in roles.items():
        proj, params = [], []
        for r in refs:
            if r == "@_FieldParams.KPI" and vtype != "slicer":
                # field parameter: visual chiếu measure đang chọn, kèm tham chiếu tới cột tham số
                params.append({"parameterExpr": _field(r, tables, measures), "index": len(proj), "length": 1})
                r = FIELD_PARAM[0]
            f = _field(r, tables, measures)
            key = list(f)[0]
            ent = f[key]["Expression"]["SourceRef"]["Entity"]
            prop = f[key]["Property"]
            proj.append({"field": f, "queryRef": f"{ent}.{prop}", "nativeQueryRef": prop})
        qs[role] = {"projections": proj}
        if params:
            qs[role]["fieldParameters"] = params
    v = {"$schema": f"{SCHEMA}/item/report/definition/visualContainer/1.0.0/schema.json", "name": vid,
         "position": {"x": pos[0], "y": pos[1], "z": 0, "width": pos[2], "height": pos[3]},
         "visual": {"visualType": vtype, "query": {"queryState": qs}, "drillFilterOtherVisuals": True}}
    if title:
        v["visual"]["visualContainerObjects"] = {"title": [{"properties": {
            "show": {"expr": {"Literal": {"Value": "true"}}}, "text": {"expr": {"Literal": {"Value": f"'{title}'"}}}}}]}
    extra = dict(extra or {})
    sort = extra.pop("sort", None)
    if sort:
        ref, direction = sort if isinstance(sort, tuple) else (sort, "Descending")
        v["visual"]["query"]["sortDefinition"] = {
            "sort": [{"field": _field(ref, tables, measures), "direction": direction}], "isDefaultSort": False}
    filters = extra.pop("filters", None)
    if filters:
        v["filterConfig"] = {"filters": filters}
    if vtype == "card":  # tiêu đề đã nêu tên chỉ số, bỏ nhãn lặp bên dưới
        extra.setdefault("objects", {"categoryLabels": [{"properties": {"show": _lit("false")}}]})
    v["visual"].update(extra)
    return v


def textbox(vid: str, pos, text: str) -> dict:
    return {"$schema": f"{SCHEMA}/item/report/definition/visualContainer/1.0.0/schema.json", "name": vid,
            "position": {"x": pos[0], "y": pos[1], "z": 0, "width": pos[2], "height": pos[3]},
            "visual": {"visualType": "textbox", "objects": {"general": [{"properties": {"paragraphs": [
                {"textRuns": [{"value": text}]}]}}]}}}


# dropdown bắt buộc chọn đúng một giá trị (các KPI khác đơn vị, không vẽ chung được)
SINGLE_DROPDOWN = {"data": [{"properties": {"mode": {"expr": {"Literal": {"Value": "'Dropdown'"}}}}}],
                   "selection": [{"properties": {"strictSingleSelect": {"expr": {"Literal": {"Value": "true"}}}}}]}


# màu gắn với thực thể (không theo thứ tự nạp); bảng 4 màu đã qua kiểm tra mù màu
BLUE, ORANGE, VIOLET, CYAN, GRAY, INK = "#2563eb", "#ea580c", "#7c3aed", "#0891b2", "#94a3b8", "#111827"


def _lit(value: str) -> dict:
    return {"expr": {"Literal": {"Value": value}}}


def _fill(color: str) -> dict:
    return {"fill": {"solid": {"color": _lit(f"'{color}'")}}}


def series_colors(column: str, colors: dict[str, str]) -> list[dict]:
    """dataPoint cho biểu đồ có Series: column = 'bảng.cột', colors = {giá trị: màu}."""
    t, c = column.split(".", 1)
    ref = {"Column": {"Expression": {"SourceRef": {"Entity": t}}, "Property": c}}
    return [{"properties": _fill(color), "selector": {"data": [{"scopeId": {"Comparison": {
        "ComparisonKind": 0, "Left": ref, "Right": {"Literal": {"Value": f"'{value}'"}}}}}]}}
        for value, color in colors.items()]


def measure_colors(colors: dict[str, str]) -> list[dict]:
    return [{"properties": _fill(color), "selector": {"metadata": f"_Measures.{m}"}} for m, color in colors.items()]


def thin_dashed(*names: str) -> list[dict]:
    """Đường tham chiếu (giới hạn, phân vị): mảnh, đứt nét để đường chính nổi lên."""
    return [{"properties": {"lineStyle": _lit("'dashed'"), "strokeWidth": _lit("1L")},
             "selector": {"metadata": f"_Measures.{m}"}} for m in names]


def keep(column: str, values: list[str]) -> dict:
    """Bộ lọc cấp visual: chỉ giữ các giá trị (literal DAX, vd. "'SUEZ'" hoặc "1L")."""
    t, c = column.split(".", 1)
    return {"name": tag("filter", column + "".join(values))[:20],
            "field": {"Column": {"Expression": {"SourceRef": {"Entity": t}}, "Property": c}}, "type": "Categorical",
            "filter": {"Version": 2, "From": [{"Name": "f", "Entity": t, "Type": 0}], "Where": [{"Condition": {"In": {
                "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "f"}}, "Property": c}}],
                "Values": [[{"Literal": {"Value": v}}] for v in values]}}}]}}


def top_n(column: str, measure: str, n: int) -> dict:
    """Bộ lọc cấp visual: chỉ giữ n giá trị của cột có measure lớn nhất."""
    t, c = column.split(".", 1)
    col = {"Column": {"Expression": {"SourceRef": {"Source": "d"}}, "Property": c}}
    subquery = {"Version": 2,
                "From": [{"Name": "d", "Entity": t, "Type": 0}, {"Name": "m", "Entity": "_Measures", "Type": 0}],
                "Select": [{**col, "Name": "field"}],
                "OrderBy": [{"Direction": 2, "Expression": {"Measure": {"Expression": {"SourceRef": {"Source": "m"}}, "Property": measure}}}],
                "Top": n}
    return {"name": tag("topn", column + measure)[:20],
            "field": {"Column": {"Expression": {"SourceRef": {"Entity": t}}, "Property": c}}, "type": "TopN",
            "filter": {"Version": 2,
                       "From": [{"Name": "subquery", "Expression": {"Subquery": {"Query": subquery}}, "Type": 2},
                                {"Name": "d", "Entity": t, "Type": 0}],
                       "Where": [{"Condition": {"In": {"Expressions": [col], "Table": {"SourceRef": {"Source": "subquery"}}}}}]}}


def heat_cells(measure: str, high: str) -> list[dict]:
    """Tô nền ô ma trận từ trắng tới màu `high` theo giá trị (chữ vẫn phải đọc được nên dùng màu nhạt)."""
    ref = {"Measure": {"Expression": {"SourceRef": {"Entity": "_Measures"}}, "Property": measure}}
    rule = {"linearGradient2": {"min": {"color": {"Literal": {"Value": "'#ffffff'"}}},
                                "max": {"color": {"Literal": {"Value": f"'{high}'"}}},
                                "nullColoringStrategy": {"strategy": {"Literal": {"Value": "'asZero'"}}}}}
    return [{"properties": {"backColor": {"solid": {"color": {"expr": {"FillRule": {"Input": ref, "FillRule": rule}}}}}},
             "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}], "metadata": f"_Measures.{measure}"}}]


def labels_in(unit: int, decimals: int = 1) -> list[dict]:
    """Nhãn số theo đơn vị cố định (1000 = K, 10**6 = M, 10**9 = bn); đơn vị tự động làm tròn mất khác biệt."""
    return [{"properties": {"show": _lit("true"), "labelDisplayUnits": _lit(f"{unit}D"), "labelPrecision": _lit(f"{decimals}L")}}]


def dynamic_title(measure: str) -> dict:
    ref = {"Measure": {"Expression": {"SourceRef": {"Entity": "_Measures"}}, "Property": measure}}
    return {"title": [{"properties": {"show": _lit("true"), "text": {"expr": ref}, "titleWrap": _lit("true")}}]}


DATA_LABELS = [{"properties": {"show": _lit("true")}}]
THREE_CHOKEPOINTS = ["'BAB_EL_MANDEB'", "'SUEZ'", "'CAPE_GOOD_HOPE'"]


def pages_spec() -> list[dict]:
    """Mỗi trang: id, displayName, visuals [(type, pos, roles, title)], binding tùy chọn."""
    G = lambda x, y, w, h: (x, y, w, h)  # noqa: E731
    cards = lambda ms, y=10: [("card", G(10 + i * 210, y, 200, 100), {"Values": [m]}, m) for i, m in enumerate(ms)]  # noqa: E731
    return [
        {"id": "p01_executive", "name": "Executive Overview", "visuals": cards(
            ["GMV", "Orders", "OTD %", "Contribution Margin", "Avg Rating"]) + [
            ("card", G(1060, 10, 210, 100), {"Values": ["Revenue at Risk P95"]}, None,
             {"visualContainerObjects": dynamic_title("Revenue at Risk Title")}),
            ("lineChart", G(10, 120, 820, 300), {"Category": ["dim_date.month_start"], "Y": ["GMV (tháng trọn)", "GMV cùng kỳ (tháng trọn)"]},
             "GMV theo tháng so với cùng kỳ năm trước",
             {"objects": {"dataPoint": measure_colors({"GMV (tháng trọn)": BLUE, "GMV cùng kỳ (tháng trọn)": GRAY})}}),
            ("clusteredColumnChart", G(840, 120, 420, 220), {"Category": ["dim_date.year"], "Y": ["@_FieldParams.KPI"]}, "KPI theo năm (chọn KPI bằng field parameter)"),
            ("slicer", G(840, 345, 420, 75), {"Values": ["@_FieldParams.KPI"]}, "Chọn KPI", {"objects": SINGLE_DROPDOWN}),
            ("text", G(10, 430, 1250, 120), "Câu chuyện 'từ eo biển tới giỏ hàng': Biển Đỏ gián đoạn (dữ liệu thật PortWatch) làm hàng EU về chậm ~12 ngày "
                                            "(DiD), giao trễ làm khách mới ít mua lại hơn (RR ~0.77). Dùng bookmark để đi qua từng bước."),
        ]},
        {"id": "p02_disruption", "name": "Global Disruption Monitor", "visuals": [
            ("lineChart", G(10, 10, 820, 300), {"Category": ["dim_date.month_start"], "Y": ["Chokepoint Transits vs 2023 %"], "Series": ["dim_chokepoint.chokepoint_name"]},
             "Ba tuyến bị ảnh hưởng: lượt tàu so với 2023 (theo tháng)",
             {"filters": [keep("dim_chokepoint.chokepoint_code", THREE_CHOKEPOINTS)], "objects": {"dataPoint": series_colors(
                 "dim_chokepoint.chokepoint_name", {"Bab el-Mandeb Strait": ORANGE, "Suez Canal": VIOLET, "Cape of Good Hope": BLUE})}}),
            ("tableEx", G(840, 10, 420, 300), {"Values": ["analytics_chokepoint_events.chokepoint_code", "analytics_chokepoint_events.start_date",
                                                          "analytics_chokepoint_events.direction", "analytics_chokepoint_events.magnitude_pct"]}, "Sự kiện phát hiện (PELT + STL)"),
            ("clusteredBarChart", G(10, 320, 410, 340), {"Category": ["dim_chokepoint.chokepoint_name"], "Y": ["Eo biển so với 2023 (90 ngày)"]},
             "Cả 9 eo biển: 90 ngày gần nhất so với 2023", {"sort": ("Eo biển so với 2023 (90 ngày)", "Ascending"), "objects": {"labels": DATA_LABELS}}),
            ("lineChart", G(430, 320, 410, 340), {"Category": ["dim_date.month_start"], "Y": ["GSCPI"]}, "GSCPI (NY Fed)"),
            ("lineChart", G(850, 320, 410, 340), {"Category": ["dim_date.month_start"], "Y": ["Port Calls 7D"], "Series": ["dim_port.port_name"]},
             "Lượt tàu 4 cảng Việt Nam (theo tháng)", {"filters": [keep("dim_port.country_iso3", ["'VNM'"])], "objects": {"dataPoint": series_colors(
                 "dim_port.port_name", {"Cát Lái (TP.HCM)": BLUE, "Cái Mép - Thị Vải": ORANGE, "Hải Phòng": VIOLET, "Đà Nẵng (Tiên Sa)": CYAN})}}),
        ]},
        {"id": "p03_inbound", "name": "Inbound Supply", "visuals": cards(["Inbound Ocean Transit Days", "ETA Delay Days", "Freight Cost per TEU", "Avg Port Dwell Days", "Diversion-era Transit Delta"]) + [
            ("lineChart", G(10, 120, 820, 300), {"Category": ["dim_date.month_start"], "Y": ["Transit tuyến qua Biển Đỏ", "Transit tuyến khác"]},
             "Ngày đi biển theo tháng đặt chỗ: tuyến qua Biển Đỏ so với tuyến khác",
             {"objects": {"dataPoint": measure_colors({"Transit tuyến qua Biển Đỏ": ORANGE, "Transit tuyến khác": GRAY})}}),
            ("clusteredBarChart", G(840, 120, 420, 300), {"Category": ["dim_lane.lane_label"], "Y": ["Freight Cost per TEU"]}, "Cước/TEU theo lane"),
            ("clusteredBarChart", G(10, 430, 820, 280), {"Category": ["dim_lane.lane_label"], "Y": ["Transit trước gián đoạn", "Transit từ gián đoạn"]},
             "Ngày đi biển theo tuyến: trước và từ khi gián đoạn",
             {"sort": "Transit từ gián đoạn", "objects": {"dataPoint": measure_colors({"Transit trước gián đoạn": GRAY, "Transit từ gián đoạn": ORANGE})}}),
            ("lineChart", G(840, 430, 420, 280), {"Category": ["dim_date.month_start"], "Y": ["Inbound Transit by Arrival"]}, "Ngày đi biển theo tháng cập cảng"),
        ]},
        {"id": "p04_inventory", "name": "Inventory & Stockout", "visuals": cards(["Stockout Rate %", "Days of Cover", "Safety Stock Units", "Reorder Point Gap"]) + [
            ("pivotTable", G(10, 120, 600, 280), {"Rows": ["analytics_safety_stock.abc_class"], "Columns": ["analytics_safety_stock.xyz_class"], "Values": ["Safety Stock Units"]}, "Ma trận ABC-XYZ"),
            ("lineClusteredColumnComboChart", G(620, 120, 640, 280), {"Category": ["dim_product.sku"], "Y": ["Product Sales"], "Y2": ["Cumulative GMV %"]}, "Pareto SKU (Cumulative GMV %)",
             {"sort": "Product Sales"}),
            ("lineChart", G(10, 410, 1250, 270), {"Category": ["dim_date.month_start"], "Y": ["Stockout Rate %"], "Series": ["dim_warehouse.warehouse_id"]},
             "Tỷ lệ hết hàng theo kho (theo tháng)",
             {"objects": {"dataPoint": series_colors("dim_warehouse.warehouse_id", {"FC_HCM": BLUE, "FC_HN": VIOLET, "FC_DN": ORANGE})}}),
        ]},
        {"id": "p05_lastmile", "name": "Last-Mile Delivery", "visuals": cards(["OTD %", "Avg Last Mile Hours", "Late Parcels", "Failed Delivery %", "Happy Path Share"]) + [
            ("filledMap", G(10, 120, 400, 330), {"Category": ["dim_province.province_name"], "Values": ["OTD % by Dest Province"]}, "OTD theo tỉnh nhận"),
            ("lineChart", G(420, 120, 840, 330), {"Category": ["dim_date.iso_week"], "Y": ["OTD %", "OTD UCL", "OTD LCL"]}, "SPC p-chart OTD theo tuần",
             {"objects": {"dataPoint": measure_colors({"OTD %": BLUE, "OTD UCL": GRAY, "OTD LCL": GRAY}), "lineStyles": thin_dashed("OTD UCL", "OTD LCL")}}),
            ("clusteredBarChart", G(10, 460, 620, 220), {"Category": ["dim_carrier.carrier_name"], "Y": ["OTD %"]}, "OTD theo hãng"),
            ("tableEx", G(640, 460, 620, 220), {"Values": ["analytics_process_variants.variant_path", "analytics_process_variants.case_share",
                                                          "analytics_process_variants.median_hours"]}, "Biến thể quy trình (happy path, MISROUTED)"),
        ]},
        {"id": "p06_customer", "name": "Customer Lifecycle & Funnel", "visuals": cards(["Session Conversion %", "Cart Rate %", "CLV 12M", "Churn Prob Avg"]) + [
            ("card", G(850, 10, 200, 100), {"Values": ["Retention Rate (tháng trọn)"]}, "Quay lại tháng đầu",
             {"filters": [keep("agg_cohort_retention.cohort_group", ["'all'"]),
                          keep("agg_cohort_retention.months_since_first", ["1L"])]}),
            ("pivotTable", G(10, 120, 620, 300), {"Rows": ["agg_cohort_retention.cohort_month"], "Columns": ["agg_cohort_retention.months_since_first"], "Values": ["Retention Rate (tháng trọn)"]},
             "Tỷ lệ quay lại theo cohort, tháng 1-12 (ô đậm hơn = cao hơn)",
             {"filters": [keep("agg_cohort_retention.cohort_group", ["'all'"]),
                          keep("agg_cohort_retention.months_since_first", [f"{m}L" for m in range(1, 13)])],
              "objects": {"values": heat_cells("Retention Rate (tháng trọn)", "#60a5fa")}}),
            ("lineChart", G(640, 120, 620, 300), {"Category": ["agg_cohort_retention.months_since_first"], "Y": ["Retention Rate (tháng trọn)"], "Series": ["agg_cohort_retention.cohort_group"]}, "Retention tháng 1-24: đơn đầu trễ vs đúng hạn",
             {"filters": [keep("agg_cohort_retention.cohort_group", ["'first_late'", "'first_on_time'"]),
                          keep("agg_cohort_retention.months_since_first", [f"{m}L" for m in range(1, 25)])],
              "objects": {"dataPoint": series_colors("agg_cohort_retention.cohort_group", {"first_late": ORANGE, "first_on_time": BLUE})}}),
            ("funnel", G(10, 430, 310, 270), {"Y": ["Phiên", "Xem sản phẩm", "Thêm giỏ", "Thanh toán", "Đặt đơn"]},
             "Phễu từ phiên tới đơn", {"objects": {"labels": labels_in(10**6)}}),
            ("clusteredBarChart", G(330, 430, 300, 270), {"Category": ["fct_funnel_daily.channel"], "Y": ["Session Conversion %"]},
             "Tỷ lệ chuyển đổi theo kênh", {"sort": "Session Conversion %", "objects": {"labels": DATA_LABELS}}),
            ("clusteredBarChart", G(640, 430, 300, 270), {"Category": ["fct_funnel_daily.device"], "Y": ["Cart Rate %", "Stockout View Share %"]},
             "Thêm giỏ & xem hàng hết theo thiết bị"),
            ("clusteredBarChart", G(950, 430, 320, 270), {"Category": ["analytics_customer_scores.cluster_name"], "Y": ["CLV 12M"]},
             "CLV theo phân khúc", {"sort": "CLV 12M"}),
        ]},
        {"id": "p07_rootcause", "name": "Root Cause & What-if", "visuals": [
            ("decompositionTreeVisual", G(10, 10, 620, 330), {"Analyze": ["OTD %"], "ExplainBy": ["dim_carrier.carrier_name", "dim_province.region", "dim_warehouse.warehouse_id"]}, "Decomposition Tree: OTD"),
            ("keyDriversVisual", G(640, 10, 620, 330), {"Target": ["Avg Rating"], "ExplainBy": ["fct_review.is_late_order", "fct_review.is_damaged_order"], "Details": ["fct_review.review_id"]},
             "Key Influencers: rating thấp (tương quan ≠ nhân quả, xem DiD/RDD)"),
            ("slicer", G(10, 350, 300, 100), {"Values": ["@_WhatIf_DiversionMonths.Diversion Months"]}, "Số tháng đi vòng"),
            ("slicer", G(320, 350, 300, 100), {"Values": ["@_WhatIf_FreightIncrease.Freight Increase"]}, "% tăng cước"),
            ("slicer", G(630, 350, 300, 100), {"Values": ["@_WhatIf_StockoutSensitivity.Stockout Sensitivity"]}, "Độ nhạy hết hàng"),
            ("card", G(940, 350, 320, 100), {"Values": ["Scenario Revenue Impact"]}, "Scenario Revenue Impact"),
            ("tableEx", G(10, 460, 1250, 220), {"Values": ["analytics_scenario_results.scenario_name", "analytics_scenario_results.metric", "analytics_scenario_results.p05",
                                                          "analytics_scenario_results.p50", "analytics_scenario_results.p95"]}, "Monte Carlo P05/P50/P95"),
        ]},
        {"id": "p08_cost", "name": "Cost to Serve & Network", "visuals": cards(["Cost to Serve per Order", "Last Mile Cost per Order", "Margin %", "Loss-making Orders %", "Optimized Cost Saving %"]) + [
            ("waterfallChart", G(10, 120, 620, 300), {"Category": ["@_MarginSteps.Step"], "Y": ["Margin Bridge"]},
             "Từ doanh thu thuần tới lợi nhuận góp", {"sort": ("@_MarginSteps.Step", "Ascending"), "objects": {
                 "labels": labels_in(10**9), "valueAxis": [{"properties": {"labelDisplayUnits": _lit("1000000000D")}}],
                 "legend": [{"properties": {"show": _lit("false")}}]}}),
            ("clusteredBarChart", G(640, 120, 620, 300), {"Category": ["dim_province.province_name"], "Y": ["Cost to Serve per Order"]},
             "10 tỉnh có chi phí phục vụ/đơn cao nhất",
             {"sort": "Cost to Serve per Order", "filters": [top_n("dim_province.province_name", "Cost to Serve per Order", 10)],
              "objects": {"labels": labels_in(1000)}}),
            ("clusteredBarChart", G(10, 430, 1250, 250), {"Category": ["analytics_lp_allocation.carrier_code"], "Y": ["LP Cost Current", "LP Cost Optimized"]}, "Phân bổ LP: hiện tại vs tối ưu"),
        ]},
        {"id": "p09_forecast", "name": "Forecasts", "visuals": [
            ("lineChart", G(10, 10, 1250, 330), {"Category": ["analytics_forecast.target_date"], "Y": ["Forecast P10", "Forecast P50", "Forecast P90", "Forecast Actual"]}, "Dự báo đơn 28 ngày (P10-P90) vs thực tế (mặc định: toàn quốc, reconciled)",
             {"objects": {"dataPoint": measure_colors({"Forecast P10": GRAY, "Forecast P90": GRAY, "Forecast P50": BLUE, "Forecast Actual": INK}),
                          "lineStyles": thin_dashed("Forecast P10", "Forecast P90"), "zoom": [{"properties": {"show": _lit("true")}}]}}),
            ("slicer", G(10, 350, 300, 120), {"Values": ["analytics_forecast.level"]}, "Cấp"),
            ("slicer", G(320, 350, 300, 120), {"Values": ["analytics_forecast.model"]}, "Mô hình"),
            ("slicer", G(630, 350, 300, 120), {"Values": ["analytics_forecast.series_id"]}, "Chuỗi"),
            ("tableEx", G(10, 480, 1250, 200), {"Values": ["analytics_forecast.series_id", "analytics_forecast.model", "analytics_forecast.forecast_origin", "analytics_forecast.horizon",
                                                          "analytics_forecast.yhat_p50", "analytics_forecast.actual"]}, None),
        ]},
        {"id": "p10_dq", "name": "Data Quality & Freshness", "visuals": cards(["Data As Of", "Rows Quarantined", "DQ Issues", "GMV", "Orders", "OTD %"]) + [
            ("clusteredBarChart", G(10, 120, 620, 300), {"Category": ["dq_issue_log.defect_type"], "Y": ["DQ Issues"]}, "Lỗi theo loại"),
            ("clusteredBarChart", G(640, 120, 620, 300), {"Category": ["dq_issue_log.action"], "Y": ["DQ Issues"]}, "Lỗi theo hành động"),
            ("text", G(10, 430, 1250, 120), "Đối chiếu GMV, Orders, OTD % (trang này) và Avg Rating (Executive Overview) với reports/kpis/expected_kpis.csv (cùng định nghĩa, cùng mốc cutoff). "
                                            "Lệch > 0.1% -> kiểm tra refresh/DataRoot trước khi chạy gate 8 --confirm-manual."),
        ]},
        {"id": "p11_province_drill", "name": "Province Detail (drill-through)", "binding": "Drillthrough", "visuals": cards(["GMV", "Orders", "OTD %", "Cost to Serve per Order"]) + [
            ("lineChart", G(10, 120, 1250, 300), {"Category": ["dim_date.month_start"], "Y": ["OTD % (tháng trọn)"]}, "OTD theo tháng"),
            ("clusteredBarChart", G(10, 430, 1250, 250), {"Category": ["dim_carrier.carrier_name"], "Y": ["Avg Last Mile Hours"]}, "Giờ giao theo hãng"),
        ]},
        {"id": "p12_map_tooltip", "name": "Map Tooltip", "binding": "Tooltip", "visuals": [
            ("card", G(10, 10, 140, 80), {"Values": ["OTD %"]}, None), ("card", G(160, 10, 140, 80), {"Values": ["Orders"]}, None),
            ("card", G(10, 100, 290, 80), {"Values": ["Avg Last Mile Hours"]}, None)]},
    ]


BOOKMARKS = [("bm1_strait", "1. Eo biển: Bab el-Mandeb sụt giảm", "p02_disruption"),
             ("bm2_inbound", "2. Hàng EU về chậm", "p03_inbound"),
             ("bm3_stock", "3. Hết hàng & phễu", "p04_inventory"),
             ("bm4_lastmile", "4. Giao trễ", "p05_lastmile"),
             ("bm5_customer", "5. Khách không quay lại", "p06_customer")]

THEME = {"name": "LogiPulse", "dataColors": ["#2563eb", "#dc2626", "#16a34a", "#ca8a04", "#7c3aed", "#0891b2", "#ea580c", "#64748b"],
         "background": "#FFFFFF", "foreground": "#1f2937", "tableAccent": "#2563eb", "good": "#16a34a", "bad": "#dc2626", "neutral": "#ca8a04"}


def _write(path: Path, content: str | dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(content, indent=2, ensure_ascii=False) if isinstance(content, dict) else content
    path.write_text(text, encoding="utf-8", newline="\n")


def build(out: Path = PBI) -> dict:
    tables = model_tables()
    measures = {m[0] for m in MEASURES} | {w[4] for w in WHATIF}
    sm, rpt = out / "LogiPulse.SemanticModel", out / "LogiPulse.Report"
    for d in (sm / "definition", rpt / "definition", rpt / "StaticResources"):
        if d.exists():
            shutil.rmtree(d)
    _write(out / "LogiPulse.pbip", {"$schema": f"{SCHEMA}/pbip/pbipProperties/1.0.0/schema.json", "version": "1.0",
                                    "artifacts": [{"report": {"path": "LogiPulse.Report"}}], "settings": {"enableAutoRecovery": True}})
    _write(sm / "definition.pbism", {"$schema": f"{SCHEMA}/item/semanticModel/definitionProperties/1.0.0/schema.json", "version": "4.0", "settings": {}})
    _write(rpt / "definition.pbir", {"$schema": f"{SCHEMA}/item/report/definitionProperties/1.0.0/schema.json", "version": "4.0",
                                     "datasetReference": {"byPath": {"path": "../LogiPulse.SemanticModel"}}})
    d = sm / "definition"
    extra = ["_Measures", "_TimeCalc", "_FieldParams", "_MarginSteps"] + [w[0] for w in WHATIF]
    # thiếu file này Desktop tự gán mức mới nhất, bản cũ hơn (2.144: tối đa 1609) sẽ không mở được
    _write(d / "database.tmdl", "database\n\tcompatibilityLevel: 1600\n")
    _write(d / "model.tmdl", model_tmdl(list(tables) + extra))
    _write(d / "expressions.tmdl", EXPRESSIONS.format(t1=tag("expr", "DataRoot"), t2=tag("expr", "fnLoad")))
    _write(d / "relationships.tmdl", relationships_tmdl())
    for t, cols in tables.items():
        _write(d / "tables" / f"{t}.tmdl", table_tmdl(t, cols))
    _write(d / "tables" / "_Measures.tmdl", measures_tmdl())
    _write(d / "tables" / "_TimeCalc.tmdl", timecalc_tmdl())
    _write(d / "tables" / "_FieldParams.tmdl", fieldparams_tmdl())
    _write(d / "tables" / "_MarginSteps.tmdl", marginsteps_tmdl())
    for w in WHATIF:
        _write(d / "tables" / f"{w[0]}.tmdl", whatif_tmdl(*w))
    for ft, fc, tt, tc, _ in RELATIONSHIPS:
        assert fc in tables[ft] and tc in tables[tt], f"quan hệ sai cột {ft}.{fc} -> {tt}.{tc}"

    # report
    r = rpt / "definition"
    _write(r / "version.json", {"$schema": f"{SCHEMA}/item/report/definition/versionMetadata/1.0.0/schema.json", "version": "2.0.0"})
    _write(r / "report.json", {"$schema": f"{SCHEMA}/item/report/definition/report/1.0.0/schema.json",
                               "themeCollection": {"customTheme": {"name": "LogiPulseTheme.json", "reportVersionAtImport": "5.59", "type": "RegisteredResources"}},
                               "resourcePackages": [{"name": "RegisteredResources", "type": "RegisteredResources",
                                                     "items": [{"name": "LogiPulseTheme.json", "path": "LogiPulseTheme.json", "type": "CustomTheme"}]}],
                               "settings": {"useStylableVisualContainerHeader": True, "defaultDrillFilterOtherVisuals": True},
                               "layoutOptimization": "None"})
    _write(rpt / "StaticResources" / "RegisteredResources" / "LogiPulseTheme.json", THEME)
    pages = pages_spec()
    _write(r / "pages" / "pages.json", {"$schema": f"{SCHEMA}/item/report/definition/pagesMetadata/1.0.0/schema.json",
                                        "pageOrder": [p["id"] for p in pages], "activePageName": pages[0]["id"]})
    n_vis = 0
    for p in pages:
        pj = {"$schema": f"{SCHEMA}/item/report/definition/page/1.0.0/schema.json", "name": p["id"], "displayName": p["name"],
              "displayOption": "FitToPage", "height": 720, "width": 1280}
        if p.get("binding") == "Drillthrough":
            pj["pageBinding"] = {"name": tag("binding", p["id"])[:20], "type": "Drillthrough", "parameters": []}
            pj["filterConfig"] = {"filters": [{"name": "drill_province", "field": _field("dim_province.province_name", tables, measures),
                                               "type": "Categorical", "howCreated": "Drillthrough"}]}
        elif p.get("binding") == "Tooltip":
            pj["pageBinding"] = {"name": tag("binding", p["id"])[:20], "type": "Tooltip", "parameters": []}
            pj["visibility"] = "HiddenInViewMode"
            pj["height"], pj["width"] = 240, 320
        _write(r / "pages" / p["id"] / "page.json", pj)
        for i, v in enumerate(p["visuals"]):
            vid = f"{p['id']}_v{i + 1:02d}"
            if v[0] == "text":
                vj = textbox(vid, v[1], v[2])
            else:
                vj = visual(vid, v[0], v[1], v[2], tables, measures, *v[3:])
            _write(r / "pages" / p["id"] / "visuals" / vid / "visual.json", vj)
            n_vis += 1
    _write(r / "bookmarks" / "bookmarks.json", {"$schema": f"{SCHEMA}/item/report/definition/bookmarksMetadata/1.0.0/schema.json",
                                                "items": [{"name": b[0]} for b in BOOKMARKS]})
    for name, disp, page in BOOKMARKS:
        _write(r / "bookmarks" / f"{name}.bookmark.json", {
            "$schema": f"{SCHEMA}/item/report/definition/bookmark/1.0.0/schema.json", "displayName": disp, "name": name,
            "explorationState": {"version": "1.3", "activeSection": page, "sections": {page: {"visualContainers": {}}}}, "options": {"targetVisualNames": []}})
    return {"tables": len(tables), "measures": len(measures), "relationships": len(RELATIONSHIPS), "pages": len(pages), "visuals": n_vis}


if __name__ == "__main__":
    print(build())
