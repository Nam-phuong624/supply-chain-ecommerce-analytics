"""Vòng đời khách hàng (Phase 6): churn (KM/Cox/phân loại), BG/NBD + Gamma-Gamma tự cài bằng scipy, RFM, phân khúc."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import optimize, special

# ---------------------------------------------------------------- BG/NBD (Fader, Hardie & Lee 2005)


def bgnbd_ll(params: np.ndarray, x: np.ndarray, tx: np.ndarray, T: np.ndarray) -> float:
    r, alpha, a, b = np.exp(params)
    A1 = special.gammaln(r + x) - special.gammaln(r) + r * np.log(alpha)
    A2 = special.gammaln(a + b) + special.gammaln(b + x) - special.gammaln(b) - special.gammaln(a + b + x)
    A3 = -(r + x) * np.log(alpha + T)
    with np.errstate(divide="ignore", invalid="ignore"):
        A4 = np.where(x > 0, np.log(a) - np.log(np.maximum(b + x - 1, 1e-12)) - (r + x) * np.log(alpha + tx), -np.inf)
    return -float(np.sum(A1 + A2 + np.logaddexp(A3, A4)))


def bgnbd_fit(x: np.ndarray, tx: np.ndarray, T: np.ndarray) -> dict:
    best = None
    bounds = [(-7.0, 7.0)] * 4  # giới hạn log-tham số: tránh a, b -> vô cùng (hyp2f1 rất chậm, kết quả tương đương)
    for x0 in ([0.0, 1.0, 0.0, 0.0], [-0.5, 2.0, -0.5, 0.5]):
        res = optimize.minimize(bgnbd_ll, np.array(x0), args=(x, tx, T), method="L-BFGS-B", bounds=bounds)
        if best is None or res.fun < best.fun:
            best = res
    r, alpha, a, b = np.exp(best.x)
    return {"r": r, "alpha": alpha, "a": a, "b": b, "ll": -best.fun}


def bgnbd_p_alive(p: dict, x, tx, T) -> np.ndarray:
    r, alpha, a, b = p["r"], p["alpha"], p["a"], p["b"]
    x, tx, T = map(np.asarray, (x, tx, T))
    term = np.where(x > 0, a / np.maximum(b + x - 1, 1e-12) * ((alpha + T) / (alpha + tx)) ** (r + x), 0.0)
    return 1.0 / (1.0 + term)


def bgnbd_expected(p: dict, t: float, x, tx, T) -> np.ndarray:
    """Số giao dịch kỳ vọng trong (T, T+t] cho từng khách."""
    r, alpha, a, b = p["r"], p["alpha"], p["a"], p["b"]
    x, tx, T = map(lambda v: np.asarray(v, float), (x, tx, T))
    z = t / (alpha + T + t)
    hyp = special.hyp2f1(r + x, b + x, a + b + x - 1, z)
    num = (a + b + x - 1) / (a - 1) * (1 - ((alpha + T) / (alpha + T + t)) ** (r + x) * hyp)
    den = 1 + np.where(x > 0, a / np.maximum(b + x - 1, 1e-12) * ((alpha + T) / (alpha + tx)) ** (r + x), 0.0)
    return num / den


def rfm_summary(orders: pd.DataFrame, end: pd.Timestamp, unit_days: float = 7.0) -> pd.DataFrame:
    """orders: customer_id, order_date, value. Trả x (số lần mua lặp), tx, T (theo tuần), m (giá trị TB lần lặp)."""
    o = orders[pd.to_datetime(orders["order_date"]) <= end].copy()
    o["order_date"] = pd.to_datetime(o["order_date"])
    g = o.groupby("customer_id")
    first, last, n = g["order_date"].min(), g["order_date"].max(), g.size()
    s = pd.DataFrame({"first": first, "last": last, "n": n})
    s["x"] = s["n"] - 1
    s["tx"] = (s["last"] - s["first"]).dt.days / unit_days
    s["T"] = (end - s["first"]).dt.days / unit_days
    first_val = o.sort_values("order_date", kind="stable").groupby("customer_id")["value"].first()
    tot = g["value"].sum()
    s["m"] = ((tot - first_val) / s["x"]).where(s["x"] > 0)  # giá trị TB các lần mua lặp (bỏ đơn đầu)
    return s


# ---------------------------------------------------------------- Gamma-Gamma (Fader & Hardie 2005)


def gg_fit(x: np.ndarray, m: np.ndarray) -> dict:
    def nll(lp):
        p, q, v = np.exp(lp)
        ll = (special.gammaln(p * x + q) - special.gammaln(p * x) - special.gammaln(q) + q * np.log(v)
              + (p * x - 1) * np.log(m) + p * x * np.log(x) - (p * x + q) * np.log(x * m + v))
        return -float(np.sum(ll))
    res = optimize.minimize(nll, np.zeros(3), method="Nelder-Mead", options={"maxiter": 4000})
    p, q, v = np.exp(res.x)
    return {"p": p, "q": q, "v": v}


def gg_expected_value(gp: dict, x, m, pop_mean: float) -> np.ndarray:
    p, q, v = gp["p"], gp["q"], gp["v"]
    x = np.asarray(x, float)
    m = np.asarray(m, float)
    val = (p * (v + x * np.nan_to_num(m)) / (p * x + q - 1))
    return np.where(x > 0, val, pop_mean)


# ---------------------------------------------------------------- RFM segment


def rfm_segment(r: pd.Series, f: pd.Series, m: pd.Series) -> pd.Series:
    rs = pd.qcut(r.rank(method="first", ascending=False), 5, labels=False) + 1
    fs = pd.qcut(f.rank(method="first"), 5, labels=False) + 1
    ms = pd.qcut(m.rank(method="first"), 5, labels=False) + 1
    fm = (fs + ms) / 2
    seg = np.select(
        [(rs >= 4) & (fm >= 4), (rs >= 3) & (fm >= 3), (rs >= 4) & (fm < 2.5), (rs <= 2) & (fm >= 3.5),
         (rs <= 2) & (fm >= 2), (rs <= 2)],
        ["Champions", "Loyal", "New/Promising", "Can't Lose", "At Risk", "Hibernating"], default="Need Attention")
    return pd.Series(seg, index=r.index)


def auc(y: np.ndarray, s: np.ndarray) -> float:
    from sklearn.metrics import roc_auc_score
    return float(roc_auc_score(y, s))


# ---------------------------------------------------------------- churn features (tại mốc t0, chỉ dùng dữ liệu <= t0)

CHURN_FEATURES = ["recency_days", "frequency", "monetary_avg_vnd", "tenure_days", "avg_gap_days", "late_share",
                  "first_order_late", "damaged_any", "cod_share", "is_member", "is_rural", "n_returns",
                  "orders_last_90d", "avg_rating", "last_order_late", "last_order_damaged", "recency_gap_ratio",
                  "orders_per_year", "single_order_late"]


def churn_features(orders: pd.DataFrame, t0: pd.Timestamp, active_days: int = 365) -> pd.DataFrame:
    """orders: customer_id, order_date, order_ts_local, gmv_vnd, delivered_date, is_on_time, is_damaged, payment_method,
    is_member, district_type, is_returned, rating. Khách có >= 1 đơn trước t0 và mua trong active_days ngày trước t0."""
    o = orders[orders["order_date"] <= t0].sort_values("order_ts_local")
    g = o.groupby("customer_id")
    last = g["order_date"].max()
    keep = last[(t0 - last).dt.days <= active_days].index
    o = o[o["customer_id"].isin(keep)]
    g = o.groupby("customer_id")
    known = o["delivered_date"].notna() & (o["delivered_date"] <= t0)
    ok = o.assign(late=np.where(known, (~o["is_on_time"].fillna(True)).astype(float), np.nan),
                  dmg=np.where(known, o["is_damaged"].fillna(False).astype(float), np.nan),
                  ret=(o["is_returned"] & known).astype(float),
                  rat=np.where(known, o["rating"], np.nan))
    gg = ok.groupby("customer_id")
    first = gg.head(1).set_index("customer_id")
    f = pd.DataFrame({
        "recency_days": (t0 - g["order_date"].max()).dt.days,
        "frequency": g.size(),
        "monetary_avg_vnd": g["gmv_vnd"].mean(),
        "tenure_days": (t0 - g["order_date"].min()).dt.days,
        "late_share": gg["late"].mean(),
        "damaged_any": gg["dmg"].max(),
        "cod_share": (o["payment_method"] == "cod").groupby(o["customer_id"]).mean(),
        "is_member": g["is_member"].first().astype(float),
        "is_rural": (g["district_type"].first() == "rural").astype(float),
        "n_returns": gg["ret"].sum(),
        "orders_last_90d": o[(t0 - o["order_date"]).dt.days <= 90].groupby("customer_id").size(),
        "avg_rating": gg["rat"].mean(),
    })
    f["first_order_late"] = first["late"].reindex(f.index)
    f["avg_gap_days"] = np.where(f["frequency"] > 1, (f["tenure_days"] - f["recency_days"]) / (f["frequency"] - 1), np.nan)
    f["orders_last_90d"] = f["orders_last_90d"].fillna(0)
    last = gg.tail(1).set_index("customer_id")
    f["last_order_late"] = last["late"].reindex(f.index)
    f["last_order_damaged"] = last["dmg"].reindex(f.index)
    f["recency_gap_ratio"] = f["recency_days"] / f["avg_gap_days"]
    f["orders_per_year"] = f["frequency"] / np.maximum(f["tenure_days"], 30) * 365
    f["single_order_late"] = np.where(f["frequency"] == 1, f["first_order_late"], np.nan)
    return f[CHURN_FEATURES]


def churn_labels(orders: pd.DataFrame, customers: pd.Index, t0: pd.Timestamp, horizon: int = 180) -> pd.Series:
    nxt = orders[(orders["order_date"] > t0) & (orders["order_date"] <= t0 + pd.Timedelta(days=int(horizon)))]
    buyers = set(nxt["customer_id"])
    return pd.Series([0 if c in buyers else 1 for c in customers], index=customers, name="churned")
