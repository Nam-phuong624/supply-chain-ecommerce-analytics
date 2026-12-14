"""Unit test cho các bộ ước lượng Phase 6 trên dữ liệu tổng hợp có tham số biết trước."""
import numpy as np
import pandas as pd
import pytest

from logipulse.analysis import causal as C
from logipulse.analysis import customer as K


def test_rdd_recovers_jump_and_density_continuous():
    rng = np.random.default_rng(1)
    x = rng.uniform(-300, 300, 40000)
    y = 2 + 0.001 * x + 1.0 * (x >= 0) + rng.normal(0, 0.5, x.size)
    r = C.rdd_local_linear(x, y, 0.0, 60.0)
    assert abs(r["estimate"] - 1.0) < 0.1
    assert r["ci95"][0] < 1.0 < r["ci95"][1]
    assert C.mccrary_test(x, 0.0, 60.0, 2.0)["pvalue"] > 0.01


def test_mccrary_detects_bunching():
    rng = np.random.default_rng(2)
    x = np.concatenate([rng.uniform(-300, 300, 40000), rng.uniform(0, 20, 4000)])
    assert C.mccrary_test(x, 0.0, 60.0, 2.0)["pvalue"] < 0.01


def test_did_recovers_effect():
    rng = np.random.default_rng(3)
    rows = []
    for lane in ["A", "B", "C", "D"]:
        tr = int(lane in ("C", "D"))
        for t in range(200):
            post = int(t >= 120)
            rows.append({"lane_id": lane, "treated": tr, "post": post * tr, "month": str(t // 10),
                         "cluster": f"{lane}|{t // 5}",
                         "y": 20 + (5 if lane == "B" else 0) + 0.02 * t + 7 * post * tr + rng.normal(0, 1)})
    d = pd.DataFrame(rows)
    res = C.did(d.assign(ocean_transit_days=d.y))
    assert abs(res["estimate"] - 7) < 0.5


def test_gscpi_sensitivity_nls():
    rng = np.random.default_rng(4)
    n = 3000
    g = rng.normal(0.3, 1.0, n)
    div = rng.integers(0, 2, n)
    ratio = 1.3 * np.maximum(0.5, 1 + 0.18 * g) * 1.35 ** div * rng.lognormal(0, 0.05, n)
    df = pd.DataFrame({"ratio": ratio, "gscpi": g, "diverted": div, "lcl": 1})
    r = C.gscpi_sensitivity(df, n_boot=20)
    assert abs(r["estimate"] - 0.18) < 0.02
    assert r["lcl_multiplier"] is None
    assert abs(r["diversion_multiplier"] - 1.35) < 0.05


def test_rain_effect_with_fixed_effects():
    rng = np.random.default_rng(5)
    n = 20000
    zone = rng.choice(["intra", "inter"], n)
    rain = rng.exponential(10, n)
    h = np.where(zone == "intra", 24, 60) + 0.5 * rain + rng.normal(0, 3, n)
    df = pd.DataFrame({"last_mile_hours": h, "rain_mm": rain, "zone": zone, "service_level": "std", "carrier_code": "X"})
    r = C.rain_effect(df)
    assert abs(r["estimate"] - 5.0) < 0.2


def test_bgnbd_recovers_simulated_params():
    rng = np.random.default_rng(6)
    n, T = 4000, 52.0
    lam = rng.gamma(0.8, 1 / 4.0, n)
    p = rng.beta(1.0, 3.0, n)
    x = np.zeros(n)
    tx = np.zeros(n)
    for i in range(n):
        t = 0.0
        while True:
            t += rng.exponential(1 / lam[i])
            if t > T:
                break
            x[i] += 1
            tx[i] = t
            if rng.random() < p[i]:
                break
    fit = K.bgnbd_fit(x, tx, np.full(n, T))
    assert abs(fit["r"] - 0.8) / 0.8 < 0.25
    assert abs(fit["alpha"] - 4.0) / 4.0 < 0.3
    pa = K.bgnbd_p_alive(fit, x, tx, np.full(n, T))
    assert ((0 <= pa) & (pa <= 1)).all()
    e = K.bgnbd_expected(fit, 26, x, tx, np.full(n, T))
    assert (e >= 0).all()


def test_gamma_gamma_and_rfm_segment():
    rng = np.random.default_rng(7)
    x = rng.integers(1, 10, 3000).astype(float)
    nu = rng.gamma(4.0, 1 / 20.0, 3000)
    m = np.array([rng.gamma(3.0 * k, 1 / v, 1)[0] / k for k, v in zip(x, nu, strict=True)])
    gp = K.gg_fit(x, m)
    ev = K.gg_expected_value(gp, x, m, float(m.mean()))
    assert np.corrcoef(ev, m)[0, 1] > 0.8
    s = K.rfm_segment(pd.Series(rng.integers(0, 700, 500)), pd.Series(rng.integers(1, 10, 500)), pd.Series(rng.random(500)))
    assert s.notna().all() and s.nunique() >= 4


def test_churn_features_no_leakage():
    o = pd.DataFrame({
        "customer_id": ["a", "a", "a", "b"],
        "order_date": pd.to_datetime(["2024-01-01", "2024-03-01", "2024-09-01", "2024-02-01"]),
        "gmv_vnd": [100.0, 200.0, 300.0, 50.0],
        "delivered_date": pd.to_datetime(["2024-01-03", "2024-03-10", "2024-09-03", "2024-02-03"]),
        "is_on_time": pd.array([True, False, True, True], dtype="boolean"),
        "is_damaged": pd.array([False, False, False, False], dtype="boolean"),
        "payment_method": ["cod", "card", "cod", "cod"], "is_member": [False] * 4,
        "district_type": ["urban"] * 4, "is_returned": [False] * 4, "rating": [5, 3, 5, 4]})
    o["order_ts_local"] = o["order_date"]
    t0 = pd.Timestamp("2024-03-05")
    f = K.churn_features(o, t0)
    assert f.loc["a", "frequency"] == 2  # đơn 09/2024 không lọt vào
    assert np.isnan(f.loc["a", "avg_rating"]) or f.loc["a", "avg_rating"] == 5  # đơn 03/01 giao sau t0 -> không biết
    assert f.loc["a", "late_share"] == 0  # trễ của đơn 01/03 chỉ biết ngày 10/03 > t0
    y = K.churn_labels(o, f.index, t0, 180)
    assert y["a"] == 0 and y["b"] == 1


@pytest.mark.parametrize("pct", [-50.0])
def test_detect_events_finds_level_shift(pct):
    dates = pd.date_range("2019-01-01", "2024-12-31", freq="D")
    rng = np.random.default_rng(8)
    y = 70 + 5 * np.sin(2 * np.pi * dates.dayofyear.to_numpy() / 365) + rng.normal(0, 3, len(dates))
    y[dates >= "2023-12-18"] *= 1 + pct / 100
    ev = C.detect_events(pd.DataFrame({"chokepoint_code": "X", "date": dates, "n_total": y}))
    hit = ev[(ev.direction == "drop") & (pd.to_datetime(ev.start_date) >= "2023-11-01") & (pd.to_datetime(ev.start_date) <= "2024-02-01")]
    assert len(hit) == 1 and hit.magnitude_pct.iloc[0] < -40


def test_rfm_summary_repeat_value():
    o = pd.DataFrame({"customer_id": ["a", "a", "a", "b"],
                      "order_date": pd.to_datetime(["2024-01-01", "2024-01-15", "2024-02-12", "2024-01-08"]),
                      "value": [10.0, 20.0, 40.0, 5.0]})
    s = K.rfm_summary(o, pd.Timestamp("2024-03-04"))
    assert s.loc["a", "x"] == 2 and s.loc["a", "m"] == 30.0 and s.loc["a", "tx"] == 6.0 and s.loc["a", "T"] == 9.0
    assert s.loc["b", "x"] == 0 and np.isnan(s.loc["b", "m"])


def test_detect_events_on_stable_series_returns_empty_frame_with_columns():
    dates = pd.date_range("2019-01-01", "2024-12-31", freq="D")
    y = 70 + np.random.default_rng(9).normal(0, 2, len(dates))
    ev = C.detect_events(pd.DataFrame({"chokepoint_code": "X", "date": dates, "n_total": y}))
    assert ev.empty
    assert list(ev.columns) == C.EVENT_COLUMNS


def test_disruption_flag_uses_threshold_and_treats_missing_as_normal():
    pct = pd.Series([-0.1, -0.5, -0.4], index=pd.to_datetime(["2024-01-01", "2024-01-02", "2024-01-03"]))
    dates = pd.Series(pd.to_datetime(["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04"]), index=[10, 11, 12, 13])
    flag = C.disruption_flag(dates, pct)
    assert flag.tolist() == [0, 1, 0, 0] and flag.index.tolist() == [10, 11, 12, 13]


def test_event_study_flat_before_and_jump_after():
    rng = np.random.default_rng(10)
    event = pd.Timestamp("2024-01-01")
    rows = []
    for lane in ["A", "B", "C", "D"]:
        treated = int(lane in ("C", "D"))
        for atd in pd.date_range("2022-07-01", "2025-06-30", freq="3D"):
            y = 20 + rng.normal(0, 1) + (8 if treated and atd >= event else 0)
            rows.append({"lane_id": lane, "treated": treated, "atd": atd, "month": str(atd.to_period("M")),
                         "cluster": f"{lane}|{atd.to_period('M')}", "ocean_transit_days": y})
    coefs, pretrend_p = C.event_study(pd.DataFrame(rows), event)
    before = coefs[coefs.period < -1].estimate
    after = coefs[coefs.period >= 0].estimate
    assert before.abs().max() < 1.0 and pretrend_p > 0.01
    assert after.between(7, 9).all()
    assert -1 not in coefs.period.tolist()  # quý tham chiếu
    assert coefs.period.max() == 5          # dữ liệu dừng ở quý +5: không có hệ số 0 giả cho +6


def test_campaign_glm_recovers_multiplier():
    rng = np.random.default_rng(11)
    dates = pd.date_range("2022-01-01", "2024-12-31", freq="D")
    code = np.where(dates.month == dates.day, "DD", None)
    mu = 100 * np.where(code == "DD", 3.0, 1.0) * np.where(dates.dayofweek == 6, 1.2, 1.0)
    orders = rng.poisson(mu * rng.gamma(50, 1 / 50, len(dates)))
    table, _ = C.campaign_glm(pd.DataFrame({"date": dates, "orders": orders, "campaign_code": code}))
    row = table.set_index("campaign_code").loc["DD"]
    assert row.ci_low < 3.0 < row.ci_high and abs(row.multiplier - 3.0) < 0.3
    assert row.n_days == 36
