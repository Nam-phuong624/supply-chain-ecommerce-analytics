"""Unit test cho dự báo, tồn kho, LP, Monte Carlo, process mining (Phase 7) trên dữ liệu tổng hợp."""
import numpy as np
import pandas as pd
import pytest

from logipulse.analysis import forecast as F
from logipulse.analysis import ops as O


def test_metrics_and_naive():
    hist = np.arange(14, dtype=float)
    assert list(F.seasonal_naive(hist, 9, 7)) == [7, 8, 9, 10, 11, 12, 13, 7, 8]
    assert F.wape([10, 10], [8, 12]) == pytest.approx(0.2)
    assert F.mase([2, 2], [1, 3], [0, 1, 2, 3, 4], 1) == pytest.approx(1.0)
    assert F.coverage([1, 5, 9], [0, 0, 0], [6, 6, 6]) == pytest.approx(2 / 3)


def test_ols_reconcile_is_coherent():
    S, names = F.summing_matrix(["a1", "a2", "b1"], {"tot": ["a1", "a2", "b1"], "A": ["a1", "a2"], "B": ["b1"]})
    assert names[:3] == ["tot", "A", "B"] and S.shape == (6, 3)
    rng = np.random.default_rng(0)
    yhat = rng.uniform(1, 10, (6, 4))
    r = F.ols_reconcile(S, yhat)
    np.testing.assert_allclose(r[0], r[3] + r[4] + r[5])
    np.testing.assert_allclose(r[1], r[3] + r[4])
    coherent = S @ rng.uniform(1, 5, (3, 4))
    np.testing.assert_allclose(F.ols_reconcile(S, coherent), coherent)


def test_glm_forecast_beats_naive_with_campaigns():
    dates = pd.date_range("2022-01-01", "2024-12-31")
    rng = np.random.default_rng(1)
    camp = pd.Series(np.where((dates.month == 11) & (dates.day == 11), "DD11", None), index=dates)
    mu = 100 * np.exp(0.2 * (dates - dates[0]).days / 365) * np.where(dates.dayofweek == 6, 0.8, 1.0)
    mu = mu * np.where(camp.notna(), 4.0, 1.0)
    y = pd.Series(rng.poisson(mu), index=dates)
    origin = pd.Timestamp("2024-10-31")
    fc = F.glm_forecast(y, camp, origin, 28)
    act = y.loc[fc.index].to_numpy()
    naive = F.seasonal_naive(y.loc[:origin].to_numpy(), 28, 7)
    assert F.wape(act, fc.yhat) < 0.8 * F.wape(act, naive)
    assert fc.loc["2024-11-11", "yhat"] > 3 * fc.loc["2024-11-04", "yhat"]
    assert (fc.lq10 < 0).all() and (fc.lq90 > 0).all()


def test_ses_forecast_flat_with_quantiles():
    rng = np.random.default_rng(2)
    y = 50 + rng.normal(0, 5, 300)
    r = F.ses_forecast(y, 8)
    assert r["yhat"].shape == (8,) and abs(r["yhat"][0] - 50) < 4
    lo, hi = r["q"][4]
    assert lo < 0 < hi


def test_abc_xyz_and_safety_stock():
    v = pd.Series([50.0, 30.0, 10.0, 6.0, 4.0], index=list("abcde"))
    assert list(O.abc_class(v)) == ["A", "A", "B", "B", "C"]  # d bắt đầu ở 90% lũy kế -> B
    assert list(O.xyz_class(pd.Series([0.2, 0.7, 1.5]))) == ["X", "Y", "Z"]
    ss, rop = O.safety_stock([10.0], [3.0], [20.0], [4.0], [0.95], review_days=7)
    z = 1.6448536
    assert ss[0] == pytest.approx(z * np.sqrt(27 * 9 + 100 * 16), rel=1e-4)
    assert rop[0] == pytest.approx(270 + ss[0], rel=1e-6)


def test_simulate_policy_higher_rop_higher_fill():
    lo = O.simulate_policy(10, 4, 20, 4, rop=200, order_qty=300, unit_cost=1.0, n_sims=50, seed=1)
    hi = O.simulate_policy(10, 4, 20, 4, rop=330, order_qty=300, unit_cost=1.0, n_sims=50, seed=1)
    assert hi["fill_rate"] > lo["fill_rate"]
    assert hi["avg_inventory_value"] > lo["avg_inventory_value"]
    assert 0 < lo["fill_rate"] <= 1


def test_solve_allocation_respects_capacity_and_otd():
    opt = pd.DataFrame({
        "province_code": ["P1", "P1", "P2", "P2"], "warehouse_id": ["W1", "W1", "W1", "W1"],
        "carrier_code": ["C1", "C2", "C1", "C2"], "cost_per_parcel_vnd": [10.0, 20.0, 10.0, 20.0],
        "expected_otd": [0.80, 0.95, 0.80, 0.95]})
    demand = pd.Series({"P1": 100.0, "P2": 100.0})
    cap = pd.Series({("W1", "C1"): 150.0, ("W1", "C2"): 500.0})
    alloc, info = O.solve_allocation(opt, demand, cap, pd.Series({"W1": 1000.0}), min_otd=0.85, late_penalty_vnd=0.0)
    assert info["status"] == "Optimal"
    s = O.allocation_summary(alloc, 0.0)
    assert s["otd"] >= 0.85 - 1e-9
    assert alloc[alloc.carrier_code == "C1"].parcels_per_day.sum() <= 150 + 1e-6
    assert alloc.groupby("province_code").parcels_per_day.sum().tolist() == pytest.approx([100.0, 100.0])


def test_monte_carlo_helpers():
    rows = O.summarize_draws("S1", "x", {"revenue_at_risk_vnd": np.arange(1000.0)})
    assert rows[0]["p05"] <= rows[0]["p50"] <= rows[0]["p95"] and rows[0]["n_sims"] == 1000
    sd = O.stockout_days(np.array([10.0, 3.0]), np.array([5.0, 5.0]), np.array([2.0, 2.0]))
    assert list(sd) == [10.0, 0.0]


def test_variant_table():
    p = pd.DataFrame({"parcel_id": range(5), "variant_path": ["A > B", "A > B", "A > B", "A > X > B", "A > B > B"],
                      "duration_hours": [1.0, 2.0, 3.0, 10.0, 5.0]})
    v = O.variant_table(p)
    assert v.is_happy_path.sum() == 1 and v.iloc[0].variant_path == "A > B"
    assert v.case_share.sum() == pytest.approx(1.0) and v.iloc[0].median_hours == 2.0


def _two_carriers(cap_c1: float, cap_c2: float, penalty: float = 0.0):
    opt = pd.DataFrame({
        "province_code": ["P1", "P1"], "warehouse_id": ["W1", "W1"], "carrier_code": ["C1", "C2"],
        "cost_per_parcel_vnd": [10.0, 20.0], "expected_otd": [0.80, 0.95]})
    cap = pd.Series({("W1", "C1"): cap_c1, ("W1", "C2"): cap_c2})
    return O.solve_allocation(opt, pd.Series({"P1": 100.0}), cap, pd.Series({"W1": 1000.0}), 0.0, penalty)


def test_infeasible_allocation_raises_instead_of_returning_zeros():
    with pytest.raises(RuntimeError, match="LP"):
        _two_carriers(30.0, 30.0)  # công suất 60 < nhu cầu 100


def test_late_penalty_moves_volume_to_the_more_punctual_carrier():
    cheap, info = _two_carriers(200.0, 200.0, penalty=0.0)
    careful, _ = _two_carriers(200.0, 200.0, penalty=1000.0)
    assert info["status"] == "Optimal"
    assert cheap.set_index("carrier_code").parcels_per_day.to_dict() == pytest.approx({"C1": 100.0, "C2": 0.0})
    assert careful.set_index("carrier_code").parcels_per_day.to_dict() == pytest.approx({"C1": 0.0, "C2": 100.0})


def test_simulate_policy_is_reproducible_and_handles_zero_demand():
    args = dict(d_mean=10, d_sd=4, lt_mean=20, lt_sd=4, rop=260, order_qty=300, unit_cost=2.0, n_sims=30)
    assert O.simulate_policy(**args, seed=3) == O.simulate_policy(**args, seed=3)
    assert O.simulate_policy(0, 0, 20, 4, rop=0, order_qty=1, unit_cost=1.0) == {
        "fill_rate": 1.0, "avg_inventory_value": 0.0}


@pytest.mark.parametrize("call", [
    lambda: F.seasonal_naive(np.arange(5.0), 3, 7),       # ít hơn 1 chu kỳ
    lambda: F.ses_forecast(np.arange(8.0), 8),            # không đủ để đo sai số h bước
])
def test_too_short_history_gives_clear_error(call):
    with pytest.raises(ValueError, match="quá ngắn"):
        call()
