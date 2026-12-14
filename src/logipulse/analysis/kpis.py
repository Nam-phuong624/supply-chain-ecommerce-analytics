"""KPI chuẩn (docs/04_ANALYSIS_SPEC.md mục 1) theo toàn kỳ và theo năm -> reports/kpis/expected_kpis.csv."""
from __future__ import annotations

import logging

import duckdb
import pandas as pd

from logipulse.config import REPORTS_DIR

log = logging.getLogger(__name__)

# name: (sql với {f} = điều kiện năm trên cột ngày tương ứng, unit, definition)
KPIS: dict[str, tuple[str, str, str]] = {
    "orders_total": ("select count(*) from marts.fct_order where not is_cancelled {f:order_date}", "orders",
                     "Số đơn không hủy"),
    "gmv_vnd_total": ("select sum(gmv_vnd) from marts.fct_order where not is_cancelled {f:order_date}", "VND",
                      "Tổng gmv_vnd (subtotal - discount) của đơn không hủy"),
    "aov_vnd": ("select avg(gmv_vnd) from marts.fct_order where not is_cancelled {f:order_date}", "VND",
                "Giá trị đơn trung bình (gmv) của đơn không hủy"),
    "cancel_rate": ("select avg(case when is_cancelled then 1.0 else 0 end) from marts.fct_order where true {f:order_date}",
                    "ratio", "Tỷ lệ đơn bị hủy / tổng đơn"),
    "otd_rate": ("select avg(case when is_on_time then 1.0 else 0 end) from marts.fct_parcel "
                 "where parcel_status='delivered' {f:cast(order_ts_local as date)}", "ratio",
                 "Tỷ lệ kiện giao đúng hạn (delivered_date <= promised) trên kiện đã giao"),
    "avg_last_mile_hours": ("select avg(last_mile_hours) from marts.fct_parcel where parcel_status='delivered' "
                            "{f:cast(order_ts_local as date)}", "hours", "TB giờ từ bàn giao tới giao thành công"),
    "failed_delivery_rate": ("select avg(case when parcel_status in ('failed','returned_to_sender') then 1.0 else 0 end) "
                             "from marts.fct_parcel where parcel_status in ('delivered','failed','returned_to_sender') "
                             "{f:cast(order_ts_local as date)}", "ratio",
                             "Kiện failed/returned_to_sender trên kiện ở trạng thái kết thúc"),
    "return_rate": ("select avg(case when is_returned then 1.0 else 0 end) from marts.fct_order "
                    "where order_status in ('delivered','returned') {f:order_date}", "ratio",
                    "Tỷ lệ đơn có trả hàng trên đơn delivered/returned"),
    "avg_rating": ("select avg(rating) from marts.fct_review where true {f:review_date}", "stars", "Điểm đánh giá TB"),
    "stockout_rate": ("select avg(case when is_stockout then 1.0 else 0 end) from marts.fct_inventory_daily "
                      "where true {f:snapshot_date}", "ratio", "Tỷ lệ dòng kho-SKU-ngày hết hàng (available <= 0)"),
    "inbound_avg_ocean_transit_days": ("select avg(ocean_transit_days) from marts.fct_inbound_shipment "
                                       "where mode <> 'truck' and ata_port is not null {f:atd}", "days",
                                       "TB ngày vận chuyển biển (ata_port - atd)"),
    "freight_cost_per_teu_usd": ("select sum(freight_cost_usd)/sum(teu) from marts.fct_inbound_shipment "
                                 "where mode <> 'truck' and teu > 0 {f:booking_date}", "USD/TEU",
                                 "Tổng cước biển / tổng TEU"),
    "cost_to_serve_per_order_vnd": ("select avg(cost_to_serve_vnd) from marts.fct_order where not is_cancelled "
                                    "{f:order_date}", "VND", "TB chi phí phục vụ / đơn không hủy"),
    "contribution_margin_total_vnd": ("select sum(contribution_margin_vnd) from marts.fct_order where not is_cancelled "
                                      "{f:order_date}", "VND", "Tổng lợi nhuận góp của đơn không hủy"),
    "session_conversion_rate": ("select sum(orders_placed)*1.0/sum(sessions) from marts.fct_funnel_daily "
                                "where true {f:session_date}", "ratio", "Σ đơn / Σ phiên"),
    "repeat_customer_rate": ("select avg(case when lifetime_orders >= 2 then 1.0 else 0 end) from marts.dim_customer "
                             "where lifetime_orders >= 1", "ratio",
                             "Tỷ lệ khách có >= 2 đơn trên khách có >= 1 đơn (toàn kỳ)"),
}
# KPI theo năm cho repeat_customer_rate: khách mua >= 2 đơn trong năm / khách mua trong năm
REPEAT_BY_YEAR = """select avg(case when n >= 2 then 1.0 else 0 end) from (
    select customer_id, count(*) n from marts.fct_order where not is_cancelled and year(order_date) = {y} group by 1)"""


def _render(sql: str, year: int | None) -> str:
    import re

    def rep(m: re.Match) -> str:
        return "" if year is None else f"and year({m.group(1)}) = {year}"
    return re.sub(r"\{f:([^}]+)\}", rep, sql)


def compute(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    years = [r[0] for r in con.execute("select distinct year(order_date) from marts.fct_order order by 1").fetchall()]
    rows = []
    for name, (sql, unit, definition) in KPIS.items():
        rows.append({"kpi_name": name, "scope": "all", "value": con.execute(_render(sql, None)).fetchone()[0],
                     "unit": unit, "definition": definition})
        for y in years:
            s = REPEAT_BY_YEAR.format(y=y) if name == "repeat_customer_rate" else _render(sql, y)
            rows.append({"kpi_name": name, "scope": f"year={y}", "value": con.execute(s).fetchone()[0],
                         "unit": unit, "definition": definition + (" (trong năm)" if name == "repeat_customer_rate" else "")})
    df = pd.DataFrame(rows)
    df["value"] = df["value"].astype(float)
    return df


def write(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    df = compute(con)
    out = REPORTS_DIR / "kpis"
    out.mkdir(parents=True, exist_ok=True)
    df.to_csv(out / "expected_kpis.csv", index=False, float_format="%.10g", encoding="utf-8")
    log.info("KPI: %d dòng -> reports/kpis/expected_kpis.csv", len(df))
    return df
