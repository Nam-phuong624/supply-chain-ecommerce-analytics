"""Suy luận nhân quả (Phase 6): phát hiện sự kiện chokepoint, DiD/event study, hồi quy cước, mưa, rating,
GLM chiến dịch, RDD tại cutoff. Mọi tham số ước lượng hoàn toàn từ dữ liệu marts."""
from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf
from scipy import optimize, stats

# ---------------------------------------------------------------- C1: sự kiện chokepoint
EVENT_COLUMNS = ["chokepoint_code", "start_date", "end_date", "direction", "magnitude_pct", "method",
                 "stl_abs_z_first4w"]


def detect_events(df: pd.DataFrame, min_pct: float = 25.0, min_weeks: int = 4, pen: float | None = None) -> pd.DataFrame:
    """df: chokepoint_code, date, n_total. Chuỗi tuần -> PELT (ruptures, chi phí l2) tìm điểm gãy;
    mỗi đoạn so với baseline = trung vị 52 tuần trước điểm gãy; xác nhận bằng z-score phần dư STL (chu kỳ 52 tuần).
    Trả các đoạn lệch >= min_pct%: direction drop/surge, magnitude_pct, method."""
    import ruptures as rpt
    from statsmodels.tsa.seasonal import STL

    out = []
    for code, g in df.groupby("chokepoint_code"):
        w = g.assign(date=pd.to_datetime(g["date"])).set_index("date")["n_total"].resample("W-MON").mean().dropna()
        if len(w) < 120:
            continue
        y = w.to_numpy(float)
        sd = np.std(np.diff(y)) / np.sqrt(2) or 1.0
        algo = rpt.Pelt(model="l2", min_size=min_weeks).fit((y / sd).reshape(-1, 1))
        bkps = algo.predict(pen=pen if pen is not None else 3.0 * np.log(len(y)) * 4)
        resid = STL(w, period=52, robust=True).fit().resid
        z = (resid - resid.rolling(52, min_periods=26).mean().shift(1)) / resid.rolling(52, min_periods=26).std().shift(1)
        start = 0
        for end in bkps:
            if start >= 26:
                base = np.median(y[max(0, start - 52):start])
                seg = y[start:end]
                pct = (seg.mean() / base - 1) * 100 if base > 0 else 0.0
                if abs(pct) >= min_pct and len(seg) >= min_weeks:
                    zz = z.iloc[start:min(end, start + 4)].abs().mean()
                    out.append({
                        "chokepoint_code": code, "start_date": w.index[start].date(),
                        "end_date": (w.index[end - 1] + pd.Timedelta(days=6)).date(),
                        "direction": "drop" if pct < 0 else "surge", "magnitude_pct": round(float(pct), 2),
                        "method": "pelt_l2+stl_zscore" + ("(confirmed)" if zz > 2 else ""),
                        "stl_abs_z_first4w": float(zz) if pd.notna(zz) else None,
                    })
            start = end
    return pd.DataFrame(out, columns=EVENT_COLUMNS)


# ---------------------------------------------------------------- C2: DiD Biển Đỏ


def disruption_flag(dates: pd.Series, bab_pct: pd.Series, threshold: float = -0.40) -> pd.Series:
    """1 nếu TB 14 ngày lượt tàu Bab el-Mandeb tại ngày đó thấp hơn baseline 2023 quá |threshold|."""
    m = bab_pct.reindex(pd.to_datetime(dates)).to_numpy()
    return pd.Series(np.where(np.isnan(m), 0, (m < threshold).astype(int)), index=dates.index)


def did(df: pd.DataFrame, y: str = "ocean_transit_days", controls: str = "") -> dict:
    """df: treated, post, lane_id, month, cluster. y ~ treated:post + lane FE + month FE (+ controls); SE cụm."""
    f = f"{y} ~ treated:post + C(lane_id) + C(month)" + (f" + {controls}" if controls else "")
    m = smf.ols(f, data=df).fit(cov_type="cluster", cov_kwds={"groups": pd.factorize(df["cluster"])[0]})
    b = m.params["treated:post"]
    lo, hi = m.conf_int().loc["treated:post"]
    return {"estimate": float(b), "ci95": [float(lo), float(hi)], "se": float(m.bse["treated:post"]),
            "n": int(m.nobs), "pvalue": float(m.pvalues["treated:post"])}


def event_study(df: pd.DataFrame, event_date: pd.Timestamp, y: str = "ocean_transit_days", controls: str = "",
                k_min: int = -6, k_max: int = 6, ref: int = -1) -> tuple[pd.DataFrame, float]:
    """Hệ số treated × quý tương đối (k) so với quý ref; kiểm định đồng thời các hệ số trước sự kiện = 0."""
    d = df.copy()
    q = (pd.to_datetime(d["atd"]).dt.to_period("Q") - pd.Timestamp(event_date).to_period("Q")).apply(lambda x: x.n)
    d["k"] = q.clip(k_min, k_max)
    terms = []
    for k in range(k_min, k_max + 1):
        if k == ref:
            continue
        nm = f"ev_{'m' if k < 0 else 'p'}{abs(k)}"
        d[nm] = ((d["k"] == k) & (d["treated"] == 1)).astype(int)
        if d[nm].any():  # quý không có quan sát -> không báo hệ số 0 giả
            terms.append((k, nm))
    f = f"{y} ~ " + " + ".join(n for _, n in terms) + " + C(lane_id) + C(month)" + (f" + {controls}" if controls else "")
    m = smf.ols(f, data=d).fit(cov_type="cluster", cov_kwds={"groups": pd.factorize(d["cluster"])[0]})
    ci = m.conf_int()
    rows = [{"period": k, "estimate": float(m.params[n]), "ci95": [float(ci.loc[n, 0]), float(ci.loc[n, 1])]}
            for k, n in terms]
    pre = [n for k, n in terms if k < ref]
    pt_p = float(m.f_test(" , ".join(f"{n} = 0" for n in pre)).pvalue) if pre else float("nan")
    return pd.DataFrame(rows), pt_p


# ---------------------------------------------------------------- C3: GSCPI -> cước


def gscpi_sensitivity(df: pd.DataFrame, n_boot: int = 300, seed: int = 0) -> dict:
    """ratio = cước/TEU ÷ cước gốc lane. Mô hình: log ratio = a + log(1 + γ·GSCPI) + δ·diverted + λ·LCL.
    Bình phương tối thiểu phi tuyến; CI bootstrap theo lô."""
    d = df.dropna(subset=["ratio", "gscpi"]).query("ratio > 0")
    yv = np.log(d["ratio"].to_numpy())
    X = d[["gscpi", "diverted", "lcl"]].to_numpy(float)
    if X[:, 2].min() == X[:, 2].max():  # không có biến thiên LCL/FCL -> bỏ (hấp thụ vào hệ số chặn)
        X[:, 2] = 0.0

    def fit(ix):
        def res(p):
            a, g, dl, ll = p
            inner = 1 + g * X[ix, 0]
            return yv[ix] - (a + np.log(np.clip(inner, 1e-6, None)) + dl * X[ix, 1] + ll * X[ix, 2])
        return optimize.least_squares(res, x0=[0.0, 0.1, 0.2, 0.2]).x

    idx = np.arange(len(d))
    p = fit(idx)
    rng = np.random.default_rng(seed)
    boots = np.array([fit(rng.choice(idx, len(idx)))[1] for _ in range(n_boot)])
    lo, hi = np.percentile(boots, [2.5, 97.5])
    return {"estimate": float(p[1]), "ci_low": float(lo), "ci_high": float(hi), "intercept": float(p[0]),
            "diversion_multiplier": float(np.exp(p[2])), "lcl_multiplier": float(np.exp(p[3])) if X[:, 2].any() else None, "n": int(len(d))}


# ---------------------------------------------------------------- C4/C5: mưa & rating


def rain_effect(df: pd.DataFrame, max_rain: float = 80.0) -> dict:
    """last_mile_hours ~ rain_10mm + FE zone×service×carrier (kiện giao lần 1, mưa <= max_rain); SE HC1."""
    d = df[(df["rain_mm"] <= max_rain)].copy()
    d["rain_10mm"] = d["rain_mm"] / 10.0
    d["cell"] = d["zone"] + "|" + d["service_level"] + "|" + d["carrier_code"]
    m = smf.ols("last_mile_hours ~ rain_10mm + C(cell)", data=d).fit(cov_type="HC1")
    lo, hi = m.conf_int().loc["rain_10mm"]
    return {"estimate": float(m.params["rain_10mm"]), "ci_low": float(lo), "ci_high": float(hi), "n": int(m.nobs)}


def rating_drop(df: pd.DataFrame) -> dict:
    """rating ~ is_late + is_damaged (OLS, HC1) -> mức giảm khi trễ (dương = giảm)."""
    d = df.astype({"is_late": int, "is_damaged": int})
    m = smf.ols("rating ~ is_late + is_damaged", data=d).fit(cov_type="HC1")
    lo, hi = m.conf_int().loc["is_late"]
    return {"estimate": float(-m.params["is_late"]), "ci_low": float(-hi), "ci_high": float(-lo), "n": int(m.nobs),
            "damaged_effect": float(m.params["is_damaged"])}


# ---------------------------------------------------------------- C6: GLM chiến dịch


def campaign_glm(daily: pd.DataFrame, k_fourier: int = 3) -> tuple[pd.DataFrame, object]:
    """daily: date, orders, campaign_code. NB GLM: log μ = xu hướng + thứ + Fourier năm + dummy chiến dịch.
    Trả bảng multiplier exp(β) + CI cho từng chiến dịch."""
    d = daily.copy()
    d["date"] = pd.to_datetime(d["date"])
    t = (d["date"] - d["date"].min()).dt.days / 365.25
    X = pd.DataFrame({"t": t, "t2": t ** 2}, index=d.index)
    X = X.join(pd.get_dummies(d["date"].dt.dayofweek, prefix="dow", drop_first=True, dtype=float))
    doy = d["date"].dt.dayofyear / 365.25
    for k in range(1, k_fourier + 1):
        X[f"s{k}"] = np.sin(2 * np.pi * k * doy)
        X[f"c{k}"] = np.cos(2 * np.pi * k * doy)
    X = X.join(pd.get_dummies(d["campaign_code"], prefix="camp", dtype=float))
    X = sm.add_constant(X)
    nb = sm.NegativeBinomial(d["orders"].to_numpy(float), X.astype(float)).fit(disp=0, maxiter=500)
    ci = nb.conf_int()
    rows = [{"campaign_code": c[5:], "multiplier": float(np.exp(nb.params[c])),
             "ci_low": float(np.exp(ci.loc[c, 0])), "ci_high": float(np.exp(ci.loc[c, 1])),
             "n_days": int(X[c].sum())} for c in X.columns if c.startswith("camp_")]
    return pd.DataFrame(rows).sort_values("multiplier", ascending=False), nb


# ---------------------------------------------------------------- C7: RDD


def tri_kernel(u: np.ndarray) -> np.ndarray:
    return np.clip(1 - np.abs(u), 0, None)


def rot_bandwidth(x: np.ndarray) -> float:
    """Bandwidth quy tắc ngón tay cái MSE cho local linear với kernel tam giác (Fan & Gijbels): 3.56·σ·n^(-1/5)."""
    return float(3.56 * np.std(x) * len(x) ** (-0.2))


def rdd_local_linear(x: np.ndarray, y: np.ndarray, c: float = 0.0, h: float = 60.0) -> dict:
    """Ước lượng bước nhảy tại c bằng local linear 2 phía, kernel tam giác, SE HC1."""
    m = np.abs(x - c) <= h
    xs, ys = x[m] - c, y[m]
    w = tri_kernel(xs / h)
    D = (xs >= 0).astype(float)
    X = np.column_stack([np.ones_like(xs), D, xs, D * xs])
    fit = sm.WLS(ys, X, weights=w).fit(cov_type="HC1")
    lo, hi = fit.conf_int()[1]
    return {"estimate": float(fit.params[1]), "ci95": [float(lo), float(hi)], "se": float(fit.bse[1]),
            "n_effective": int(m.sum()), "bandwidth": float(h)}


def mccrary_test(x: np.ndarray, c: float = 0.0, h: float = 60.0, b: float = 2.0) -> dict:
    """Kiểm định mật độ McCrary (2008): histogram bin b, hồi quy local linear (tam giác) mật độ mỗi phía,
    θ = ln f+ − ln f−, SE xấp xỉ theo McCrary."""
    n = len(x)
    lo_edge = c - h - b
    edges = np.arange(lo_edge, c + h + b + 1e-9, b)
    edges = edges - (edges[np.argmin(np.abs(edges - c))] - c)  # cutoff trùng biên bin
    cnt, e = np.histogram(x, bins=edges)
    mid = (e[:-1] + e[1:]) / 2
    dens = cnt / (n * b)

    def side(mask):
        xs = mid[mask] - c
        w = tri_kernel(xs / h)
        X = np.column_stack([np.ones_like(xs), xs])
        return sm.WLS(dens[mask], X, weights=w).fit().params[0]

    fl, fr = side((mid < c) & (mid >= c - h)), side((mid >= c) & (mid <= c + h))
    theta = np.log(fr) - np.log(fl)
    se = np.sqrt((1 / (n * h)) * (24 / 5) * (1 / fr + 1 / fl))
    z = theta / se
    return {"theta_log_diff": float(theta), "se": float(se), "z": float(z),
            "pvalue": float(2 * (1 - stats.norm.cdf(abs(z)))), "f_left": float(fl), "f_right": float(fr)}
