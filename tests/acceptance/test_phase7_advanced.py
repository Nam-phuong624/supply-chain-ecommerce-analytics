"""Phase 7 - Dự báo, tối ưu hóa, mô phỏng, process mining, cost-to-serve, ML. FILE KHÓA (LOCKED)."""
import datetime as dt

import pytest

from acc_helpers import check_contract_table, executed_notebooks, load_csv, load_yaml, read_json

AC = load_yaml("contracts/analytics_contract.yml")
LEAKY = {"delivered_ts_local", "delivered_date", "last_mile_hours", "days_late", "is_on_time",
         "order_to_delivery_hours", "attempts", "parcel_status"}


@pytest.mark.parametrize("t", [t for t, s in AC["tables"].items() if s["phase"] == 7])
def test_analytics_tables(wh, t):
    check_contract_table(wh, AC, t)


# ---------------- Dự báo ----------------
@pytest.mark.parametrize("series", ["port_calls", "demand"])
def test_forecast_beats_baseline(series):
    r = read_json("reports/phase7/forecast_backtest.json")[series]
    for k in ("model", "metric", "model_score", "baseline_name", "baseline_score", "n_origins", "horizon", "interval_coverage_p10_p90"):
        assert k in r, f"{series}: thiếu {k}"
    assert r["n_origins"] >= 6 and "naive" in r["baseline_name"].lower()
    assert r["model_score"] < 0.95 * r["baseline_score"], f"{series}: không thắng baseline >= 5%"
    assert 0.70 <= r["interval_coverage_p10_p90"] <= 0.92, "Khoảng dự báo P10-P90 hiệu chỉnh kém"


def test_hierarchical_coherence(wh):
    q = """with r as (select * from analytics.forecast where model='reconciled')
           select max(abs(n.yhat - w.s)) from
             (select forecast_origin, target_date, yhat from r where level='national') n
             join (select forecast_origin, target_date, sum(yhat) s from r where level='warehouse' group by 1,2) w
             using (forecast_origin, target_date)"""
    gap = wh.execute(q).fetchone()[0]
    assert gap is not None and gap < 1e-3, f"Dự báo reconciled không nhất quán national = Σ warehouse (lệch {gap})"
    q2 = """with r as (select * from analytics.forecast where model='reconciled')
            select max(abs(w.yhat - c.s)) from
              (select series_id, forecast_origin, target_date, yhat from r where level='warehouse') w
              join (select split_part(series_id,'|',1) wh, forecast_origin, target_date, sum(yhat) s
                    from r where level='warehouse_category' group by 1,2,3) c
              on c.wh = w.series_id and c.forecast_origin = w.forecast_origin and c.target_date = w.target_date"""
    gap2 = wh.execute(q2).fetchone()[0]
    assert gap2 is not None and gap2 < 1e-3, "warehouse ≠ Σ warehouse_category"


def test_safety_stock(wh):
    n, bad = wh.execute("""select count(*), sum(case when reorder_point_units < safety_stock_units or safety_stock_units < 0 then 1 else 0 end)
                           from analytics.safety_stock""").fetchone()
    assert n >= 300 and bad == 0
    classes = {r[0] for r in wh.execute("select distinct abc_class||xyz_class from analytics.safety_stock").fetchall()}
    assert len(classes) >= 6, "Phân loại ABC-XYZ quá ít nhóm"
    s = read_json("reports/phase7/inventory_policy.json")
    for k in ("service_level_target", "simulated_fill_rate_current", "simulated_fill_rate_recommended",
              "avg_inventory_value_current_vnd", "avg_inventory_value_recommended_vnd", "n_sims"):
        assert k in s
    assert s["n_sims"] >= 200
    assert s["simulated_fill_rate_recommended"] >= s["simulated_fill_rate_current"] - 0.005 or \
        s["avg_inventory_value_recommended_vnd"] < s["avg_inventory_value_current_vnd"], "Chính sách đề xuất không tốt hơn"


# ---------------- Tối ưu hóa ----------------
def test_lp_allocation(wh):
    r = read_json("reports/phase7/lp_allocation.json")
    for k in ("solver", "status", "objective", "constraints", "current_cost_per_day_vnd", "optimized_cost_per_day_vnd",
              "current_otd", "optimized_otd", "min_otd_constraint"):
        assert k in r
    assert r["status"].lower() == "optimal"
    assert r["optimized_cost_per_day_vnd"] <= r["current_cost_per_day_vnd"]
    assert r["optimized_otd"] >= r["min_otd_constraint"] - 1e-6
    cap = load_csv("carrier_capacity.csv")
    over = wh.execute("""select warehouse_id, carrier_code, sum(parcels_per_day) p from analytics.lp_allocation
                         where scenario='optimized' group by 1,2""").df().merge(cap, on=["warehouse_id", "carrier_code"])
    assert len(over) > 0
    # công suất đã tăng trưởng theo năm: cho phép tới base*(1+g)^5
    assert (over.p <= over.base_parcels_per_day * (1 + over.annual_growth_rate) ** 5 + 1e-6).all(), "Vi phạm công suất hãng"
    provs = wh.execute("select count(distinct province_code) from analytics.lp_allocation where scenario='optimized'").fetchone()[0]
    assert provs == 34


# ---------------- Mô phỏng ----------------
def test_monte_carlo_scenarios(wh):
    df = wh.execute("select * from analytics.scenario_results").df()
    assert df.scenario_id.nunique() >= 3
    assert (df.n_sims >= 1000).all()
    assert ((df.p05 <= df.p50) & (df.p50 <= df.p95)).all()
    assert "revenue_at_risk_vnd" in set(df.metric)
    s = read_json("reports/phase7/scenarios.json")
    for sc in s["scenarios"]:
        for k in ("scenario_id", "description", "assumptions", "random_inputs"):
            assert k in sc


# ---------------- Process mining ----------------
def test_process_mining(wh):
    v = wh.execute("select * from analytics.process_variants").df()
    assert len(v) >= 5 and abs(v.case_share.sum() - 1) < 0.01
    assert v.is_happy_path.sum() == 1
    hp = v[v.is_happy_path].iloc[0]
    assert hp.case_share > 0.6, "Luồng chuẩn phải chiếm đa số"
    assert any("MISROUTED" in p for p in v.variant_path) and any("ADDRESS_CORRECTED" in p for p in v.variant_path)
    r = read_json("reports/phase7/process_mining.json")
    for k in ("n_cases", "bottlenecks", "conformance_rate", "rework_rate", "dfg_edges"):
        assert k in r
    assert len(r["bottlenecks"]) >= 3


# ---------------- Cost-to-serve ----------------
def test_cost_to_serve(wh):
    r = read_json("reports/phase7/cost_to_serve.json")
    for k in ("cost_to_serve_per_order_vnd", "contribution_margin_per_order_vnd", "by_province", "by_payment_method",
              "by_zone", "loss_making_share", "drivers"):
        assert k in r
    assert len(r["by_province"]) == 34 and len(r["by_payment_method"]) == 5
    a = wh.execute("select avg(cost_to_serve_vnd) from marts.fct_order where not is_cancelled").fetchone()[0]
    assert abs(r["cost_to_serve_per_order_vnd"] - a) / a < 1e-6


# ---------------- ML: rủi ro giao trễ ----------------
def test_delay_model_valid(wh):
    d = read_json("reports/phase7/delay_model.json")
    for k in ("target", "split", "train_end", "test_start", "auc_model", "auc_baseline", "features", "calibration_brier"):
        assert k in d
    assert d["split"] == "temporal"
    assert dt.date.fromisoformat(d["train_end"]) < dt.date.fromisoformat(d["test_start"])
    assert not (set(d["features"]) & LEAKY), "Rò rỉ dữ liệu tương lai"
    assert d["auc_model"] >= d["auc_baseline"] + 0.02 and d["auc_model"] >= 0.65
    n = wh.execute("select count(*) from analytics.shap_importance where model = ?", [d.get("model_name", d["target"])]).fetchone()[0]
    assert n >= 5, "Thiếu SHAP importance cho mô hình trễ (analytics.shap_importance.model = model_name)"


def test_notebooks_executed():
    nbs = executed_notebooks("07")
    assert len(nbs) >= 5, "Cần >= 5 notebook 07_*.ipynb đã thực thi"
    for name, n_code, has_err, ran in nbs:
        assert ran and not has_err, f"{name} lỗi hoặc chưa chạy"
