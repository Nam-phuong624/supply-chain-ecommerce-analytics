"""Dự báo (Phase 7): baseline seasonal naive, GLM Poisson có lịch chiến dịch, SES cho lượt tàu,
hòa hợp phân cấp OLS, khoảng dự báo theo phân vị sai số h bước (conformal thực nghiệm), backtest rolling-origin."""
from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.api as sm

# ---------------------------------------------------------------- metric


def wape(actual: np.ndarray, fc: np.ndarray) -> float:
    a, f = np.asarray(actual, float), np.asarray(fc, float)
    return float(np.abs(a - f).sum() / np.abs(a).sum())


def mase(actual: np.ndarray, fc: np.ndarray, insample: np.ndarray, season: int) -> float:
    ins = np.asarray(insample, float)
    scale = np.mean(np.abs(ins[season:] - ins[:-season]))
    return float(np.mean(np.abs(np.asarray(actual, float) - np.asarray(fc, float))) / scale)


def seasonal_naive(history: np.ndarray, h: int, season: int) -> np.ndarray:
    last = np.asarray(history, float)[-season:]
    if len(last) < season:
        raise ValueError(f"Lịch sử quá ngắn: {len(last)} điểm, cần >= 1 chu kỳ ({season})")
    return np.array([last[i % season] for i in range(h)])


def coverage(actual, lo, hi) -> float:
    a = np.asarray(actual, float)
    return float(np.mean((a >= np.asarray(lo)) & (a <= np.asarray(hi))))


# ---------------------------------------------------------------- hòa hợp phân cấp


def summing_matrix(bottom: list[str], parents: dict[str, list[str]]) -> tuple[np.ndarray, list[str]]:
    """parents: {tên nút tổng: [các bottom con]}. Trả S (n_all × n_bottom), thứ tự [tổng..., bottom...]."""
    names = list(parents) + list(bottom)
    idx = {b: i for i, b in enumerate(bottom)}
    S = np.zeros((len(names), len(bottom)))
    for r, (_, kids) in enumerate(parents.items()):
        for k in kids:
            S[r, idx[k]] = 1.0
    for j in range(len(bottom)):
        S[len(parents) + j, j] = 1.0
    return S, names


def ols_reconcile(S: np.ndarray, yhat: np.ndarray) -> np.ndarray:
    """yhat: (n_all × h) dự báo cơ sở mọi cấp. Trả dự báo nhất quán S·(S'S)^-1·S'·yhat (Hyndman et al. 2011)."""
    P = np.linalg.solve(S.T @ S, S.T)
    return S @ (P @ yhat)


# ---------------------------------------------------------------- mô hình nhu cầu ngày


def calendar_features(dates: pd.DatetimeIndex, campaigns: pd.Series, t0: pd.Timestamp, k_fourier: int = 3) -> pd.DataFrame:
    """Đặc trưng biết trước: xu hướng, thứ, Fourier năm, dummy chiến dịch (lịch chiến dịch công bố trước)."""
    X = pd.DataFrame(index=dates)
    X["t"] = (dates - t0).days / 365.25
    for d in range(1, 7):
        X[f"dow{d}"] = (dates.dayofweek == d).astype(float)
    doy = dates.dayofyear.to_numpy() / 365.25
    for k in range(1, k_fourier + 1):
        X[f"s{k}"] = np.sin(2 * np.pi * k * doy)
        X[f"c{k}"] = np.cos(2 * np.pi * k * doy)
    camp = campaigns.reindex(dates)
    for c in sorted(campaigns.dropna().unique()):
        X[f"camp_{c}"] = (camp == c).astype(float).to_numpy()
    X.insert(0, "const", 1.0)
    return X


def glm_forecast(y: pd.Series, campaigns: pd.Series, origin: pd.Timestamp, h: int, train_days: int = 730,
                 resid_days: int = 365) -> pd.DataFrame:
    """Poisson GLM log-link trên train_days ngày trước origin (gồm origin). Trả yhat + phân vị log-sai số h bước
    (lấy từ phần dư trong mẫu resid_days ngày gần nhất, cộng thêm bất định tham số xu hướng theo h)."""
    tr = y.loc[origin - pd.Timedelta(days=int(train_days) - 1):origin]
    t0 = tr.index[0]
    Xtr = calendar_features(tr.index, campaigns, t0)
    keep = Xtr.columns[(Xtr != 0).any()]
    Xtr = Xtr[keep]
    m = sm.GLM(tr.to_numpy(float), Xtr.to_numpy(float), family=sm.families.Poisson()).fit(maxiter=100)
    fut = pd.date_range(origin + pd.Timedelta(days=1), periods=int(h), freq="D")
    Xf = calendar_features(fut, campaigns, t0).reindex(columns=keep, fill_value=0.0)
    yhat = m.predict(Xf.to_numpy(float))
    fit_in = m.predict(Xtr.to_numpy(float))
    r = np.log((tr.to_numpy(float) + 1) / (fit_in + 1))[-resid_days:]
    q10, q90 = np.quantile(r, [0.1, 0.9])
    return pd.DataFrame({"target_date": fut, "horizon": np.arange(1, h + 1), "yhat": yhat,
                         "lq10": q10, "lq90": q90}, index=fut)


# ---------------------------------------------------------------- lượt tàu tuần (SES)


def ses_forecast(y: np.ndarray, h: int, alpha: float | None = None) -> dict:
    """Simple exponential smoothing; alpha tối ưu SSE 1 bước. Phân vị theo sai số h bước trong mẫu."""
    y = np.asarray(y, float)
    if len(y) <= max(h, 8):
        raise ValueError(f"Chuỗi quá ngắn: {len(y)} điểm, cần > {max(h, 8)} để khởi tạo và đo sai số {h} bước")

    def levels(a):
        lv = np.empty_like(y)
        lv[0] = y[:8].mean()
        for t in range(1, len(y)):
            lv[t] = a * y[t] + (1 - a) * lv[t - 1]
        return lv

    if alpha is None:
        grid = np.linspace(0.02, 0.6, 30)
        sse = [np.sum((y[1:] - levels(a)[:-1]) ** 2) for a in grid]
        alpha = float(grid[int(np.argmin(sse))])
    lv = levels(alpha)
    q = {}
    for k in range(1, h + 1):
        err = y[k:] - lv[:-k]
        err = err[-104:]
        q[k] = (float(np.quantile(err, 0.1)), float(np.quantile(err, 0.9)))
    return {"yhat": np.full(h, lv[-1]), "alpha": alpha, "q": q}
