"""Phase 5 - EDA & KPI. FILE KHÓA (LOCKED).

reports/kpis/expected_kpis.csv: kpi_name, scope, value, unit, definition
scope = 'all' (toàn bộ lịch sử vận hành) hoặc 'year=YYYY'.
Các KPI 'all' dưới đây được tính lại độc lập từ marts để đối chiếu (định nghĩa: docs/04_ANALYSIS_SPEC.md).
"""
import json

import pandas as pd
import pytest

from acc_helpers import REPORTS, ROOT

KPI_SQL = {
    "orders_total": "select count(*) from marts.fct_order where not is_cancelled",
    "gmv_vnd_total": "select sum(gmv_vnd) from marts.fct_order where not is_cancelled",
    "aov_vnd": "select avg(gmv_vnd) from marts.fct_order where not is_cancelled",
    "cancel_rate": "select avg(case when is_cancelled then 1.0 else 0 end) from marts.fct_order",
    "otd_rate": "select avg(case when is_on_time then 1.0 else 0 end) from marts.fct_parcel where parcel_status='delivered'",
    "avg_last_mile_hours": "select avg(last_mile_hours) from marts.fct_parcel where parcel_status='delivered'",
    "failed_delivery_rate": "select avg(case when parcel_status in ('failed','returned_to_sender') then 1.0 else 0 end) from marts.fct_parcel where parcel_status in ('delivered','failed','returned_to_sender')",
    "return_rate": "select avg(case when is_returned then 1.0 else 0 end) from marts.fct_order where order_status in ('delivered','returned')",
    "avg_rating": "select avg(rating) from marts.fct_review",
    "stockout_rate": "select avg(case when is_stockout then 1.0 else 0 end) from marts.fct_inventory_daily",
    "inbound_avg_ocean_transit_days": "select avg(ocean_transit_days) from marts.fct_inbound_shipment where mode <> 'truck' and ata_port is not null",
    "freight_cost_per_teu_usd": "select sum(freight_cost_usd)/sum(teu) from marts.fct_inbound_shipment where mode <> 'truck' and teu > 0",
    "cost_to_serve_per_order_vnd": "select avg(cost_to_serve_vnd) from marts.fct_order where not is_cancelled",
    "contribution_margin_total_vnd": "select sum(contribution_margin_vnd) from marts.fct_order where not is_cancelled",
    "session_conversion_rate": "select sum(orders_placed)*1.0/sum(sessions) from marts.fct_funnel_daily",
    "repeat_customer_rate": "select avg(case when lifetime_orders >= 2 then 1.0 else 0 end) from marts.dim_customer where lifetime_orders >= 1",
}


@pytest.fixture(scope="module")
def kpis():
    p = REPORTS / "kpis" / "expected_kpis.csv"
    assert p.exists(), "Thiếu reports/kpis/expected_kpis.csv"
    df = pd.read_csv(p)
    assert {"kpi_name", "scope", "value", "unit", "definition"} <= set(df.columns)
    return df


@pytest.mark.parametrize("name", list(KPI_SQL))
def test_kpi_reconciles(wh, kpis, name):
    row = kpis[(kpis.kpi_name == name) & (kpis.scope == "all")]
    assert len(row) == 1, f"expected_kpis.csv thiếu KPI {name} (scope=all)"
    expected = float(wh.execute(KPI_SQL[name]).fetchone()[0])
    got = float(row.value.iloc[0])
    assert abs(got - expected) <= 1e-6 * max(1.0, abs(expected)), f"{name}: file={got} != SQL={expected}"


def test_kpis_by_year(kpis):
    years = kpis[kpis.scope.str.startswith("year=")]
    assert years.scope.nunique() >= 4, "Cần KPI theo từng năm (>= 4 năm)"
    assert years.kpi_name.nunique() >= 8


def test_notebooks_executed_without_error():
    nb_dir = REPORTS / "notebooks"
    nbs = sorted(nb_dir.glob("05_*.ipynb"))
    assert len(nbs) >= 3, "Cần >= 3 notebook EDA đã thực thi trong reports/notebooks/05_*.ipynb"
    for nb in nbs:
        data = json.loads(nb.read_text(encoding="utf-8"))
        code_cells = [c for c in data["cells"] if c["cell_type"] == "code"]
        assert len(code_cells) >= 5, f"{nb.name}: quá ít cell code"
        errs = [o for c in code_cells for o in c.get("outputs", []) if o.get("output_type") == "error"]
        assert not errs, f"{nb.name}: có cell lỗi"
        assert any(c.get("outputs") for c in code_cells), f"{nb.name}: chưa được thực thi"


def test_eda_findings_written():
    p = ROOT / "reports" / "phase5" / "eda_findings.md"
    assert p.exists(), "Thiếu reports/phase5/eda_findings.md"
    txt = p.read_text(encoding="utf-8")
    bullets = [ln for ln in txt.splitlines() if ln.strip().startswith(("-", "*")) and any(ch.isdigit() for ch in ln)]
    assert len(bullets) >= 10, "Cần >= 10 phát hiện có số liệu cụ thể"


def test_figures_exported():
    figs = list((REPORTS / "figures").glob("05_*.png"))
    assert len(figs) >= 8, "Cần >= 8 biểu đồ EDA xuất PNG trong reports/figures/05_*.png"
