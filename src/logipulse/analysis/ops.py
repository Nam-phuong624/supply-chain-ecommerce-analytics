"""Vận hành (Phase 7): ABC-XYZ & safety stock, mô phỏng chính sách tồn kho, LP phân bổ, Monte Carlo, process mining."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

# ---------------------------------------------------------------- ABC-XYZ & safety stock

SERVICE_BY_ABC = {"A": 0.98, "B": 0.95, "C": 0.90}


def abc_class(value: pd.Series, a: float = 0.8, b: float = 0.95) -> pd.Series:
    """ABC theo tỷ trọng lũy kế giá trị (giảm dần): A tới 80%, B tới 95%, còn lại C."""
    s = value.sort_values(ascending=False)
    cum = s.cumsum() / s.sum()
    prev = cum.shift(fill_value=0.0)
    cls = np.where(prev < a, "A", np.where(prev < b, "B", "C"))
    return pd.Series(cls, index=s.index).reindex(value.index)


def xyz_class(cv: pd.Series, x: float = 0.5, y: float = 1.0) -> pd.Series:
    return pd.Series(np.where(cv <= x, "X", np.where(cv <= y, "Y", "Z")), index=cv.index)


def safety_stock(d_mean, d_sd, lt_mean, lt_sd, service, review_days: float = 7.0):
    """SS = z·sqrt((L+R)·σd² + d²·σL²); ROP = d·(L+R) + SS (chu kỳ xem xét R ngày, nhu cầu & lead time độc lập)."""
    z = stats.norm.ppf(np.asarray(service, float))
    L = np.asarray(lt_mean, float) + review_days
    ss = z * np.sqrt(L * np.asarray(d_sd, float) ** 2 + np.asarray(d_mean, float) ** 2 * np.asarray(lt_sd, float) ** 2)
    ss = np.maximum(ss, 0.0)
    return ss, np.asarray(d_mean, float) * L + ss


def simulate_policy(d_mean: float, d_sd: float, lt_mean: float, lt_sd: float, rop: float, order_qty: float,
                    unit_cost: float, n_sims: int = 200, days: int = 365, warmup: int = 60,
                    review_days: int = 7, seed: int = 0) -> dict:
    """Mô phỏng chính sách (R, s, Q): mỗi R ngày, nếu vị thế tồn (on-hand + đang về) <= s thì đặt n·Q đủ vượt s.
    Nhu cầu ngày ~ Gamma(mean, sd) làm tròn Poisson; lead time ~ Gamma(mean, sd). Thiếu hàng = mất doanh số.
    Trả fill rate & giá trị tồn TB (bỏ warmup)."""
    rng = np.random.default_rng(seed)
    T = days + warmup
    if d_mean <= 0:
        return {"fill_rate": 1.0, "avg_inventory_value": 0.0}
    k = (d_mean / max(d_sd, 1e-6)) ** 2
    lam = rng.gamma(k, d_mean / k, size=(n_sims, T))
    dem = rng.poisson(lam)
    lt_k = (lt_mean / max(lt_sd, 0.5)) ** 2
    max_lt = int(np.ceil(lt_mean + 6 * max(lt_sd, 0.5))) + 2
    arrivals = np.zeros((n_sims, T + max_lt + 1))
    on_hand = np.full(n_sims, rop + order_qty / 2)
    on_order = np.zeros(n_sims)
    served = lost = 0.0
    inv_sum = 0.0
    q = max(order_qty, 1.0)
    rows = np.arange(n_sims)
    for t in range(T):
        on_hand += arrivals[:, t]
        on_order -= arrivals[:, t]
        sale = np.minimum(on_hand, dem[:, t])
        on_hand -= sale
        if t >= warmup:
            served += sale.sum()
            lost += (dem[:, t] - sale).sum()
            inv_sum += on_hand.sum()
        if t % review_days == 0:
            ip = on_hand + on_order
            need = ip <= rop
            if need.any():
                n_q = np.ceil((rop - ip[need]) / q + 1e-9)
                n_q = np.maximum(n_q, 1)
                qty = n_q * q
                lt = np.clip(np.rint(rng.gamma(lt_k, lt_mean / lt_k, size=need.sum())), 1, max_lt).astype(int)
                arrivals[rows[need], t + lt] += qty
                on_order[need] += qty
    tot = served + lost
    return {"fill_rate": float(served / tot) if tot else 1.0,
            "avg_inventory_value": float(inv_sum / (n_sims * days) * unit_cost)}


# ---------------------------------------------------------------- LP phân bổ tỉnh -> kho -> hãng


def solve_allocation(options: pd.DataFrame, demand: pd.Series, carrier_cap: pd.Series, wh_cap: pd.Series,
                     min_otd: float, late_penalty_vnd: float) -> tuple[pd.DataFrame, dict]:
    """options: province_code, warehouse_id, carrier_code, cost_per_parcel_vnd, expected_otd.
    min Σ x·(cost + penalty·(1-otd)) s.t. Σ_wc x[p] = demand[p]; Σ_p x[w,c] <= carrier_cap[w,c];
    Σ_{p,c} x[w] <= wh_cap[w]; Σ x·otd >= min_otd·Σ demand; x >= 0. Giải bằng HiGHS (scipy.optimize.linprog)."""
    from scipy.optimize import linprog
    from scipy.sparse import lil_matrix

    opt = options.reset_index(drop=True).copy()
    n = len(opt)
    c = (opt["cost_per_parcel_vnd"] + late_penalty_vnd * (1 - opt["expected_otd"])).to_numpy(float)
    provs = list(opt.groupby("province_code").groups.items())
    A_eq = lil_matrix((len(provs), n))
    b_eq = np.zeros(len(provs))
    for r, (p, g) in enumerate(provs):
        A_eq[r, list(g)] = 1.0
        b_eq[r] = float(demand[p])
    ub_rows, b_ub = [], []
    for (w, cc), g in opt.groupby(["warehouse_id", "carrier_code"]).groups.items():
        if (w, cc) in carrier_cap.index:
            ub_rows.append((list(g), 1.0))
            b_ub.append(float(carrier_cap[(w, cc)]))
    for w, g in opt.groupby("warehouse_id").groups.items():
        if w in wh_cap.index:
            ub_rows.append((list(g), 1.0))
            b_ub.append(float(wh_cap[w]))
    A_ub = lil_matrix((len(ub_rows) + 1, n))
    for r, (idx, v) in enumerate(ub_rows):
        A_ub[r, idx] = v
    A_ub[len(ub_rows), :] = -opt["expected_otd"].to_numpy(float)  # -Σ x·otd <= -min_otd·Σd
    b_ub.append(-min_otd * float(demand.sum()))
    res = linprog(c, A_ub=A_ub.tocsr(), b_ub=np.array(b_ub), A_eq=A_eq.tocsr(), b_eq=b_eq,
                  bounds=(0, None), method="highs")
    if res.status != 0:  # vô nghiệm/không hội tụ: không được ghi phân bổ 0 kiện như một kết quả
        raise RuntimeError(f"LP phân bổ không giải được: {res.message}")
    opt["parcels_per_day"] = res.x
    cons = ["đáp ứng đủ nhu cầu từng tỉnh (đẳng thức theo tỉnh)",
            "công suất hãng theo kho (carrier_capacity.csv, tăng trưởng theo năm)",
            "công suất xuất kho/ngày (dim_warehouse.daily_capacity_orders)",
            f"OTD bình quân >= {min_otd:.4f}"]
    info = {"solver": "HiGHS (scipy.optimize.linprog)", "status": "Optimal", "objective": float(res.fun),
            "constraints": cons, "n_variables": n}
    return opt, info


def allocation_summary(alloc: pd.DataFrame, late_penalty_vnd: float) -> dict:
    x = alloc["parcels_per_day"]
    tot = x.sum()
    return {"parcels_per_day": float(tot),
            "shipping_cost_per_day_vnd": float((x * alloc["cost_per_parcel_vnd"]).sum()),
            "expected_late_penalty_per_day_vnd": float((x * late_penalty_vnd * (1 - alloc["expected_otd"])).sum()),
            "otd": float((x * alloc["expected_otd"]).sum() / tot)}


# ---------------------------------------------------------------- Monte Carlo


def summarize_draws(scenario_id: str, name: str, draws: dict[str, np.ndarray]) -> list[dict]:
    out = []
    for metric, v in draws.items():
        v = np.asarray(v, float)
        p05, p50, p95 = np.percentile(v, [5, 50, 95])
        out.append({"scenario_id": scenario_id, "scenario_name": name, "metric": metric,
                    "p05": float(p05), "p50": float(p50), "p95": float(p95), "n_sims": int(v.size)})
    return out


def stockout_days(extra_delay: np.ndarray, buffer_days: np.ndarray, n_cycles: np.ndarray) -> np.ndarray:
    """Số ngày hết hàng khi mỗi chu kỳ bổ sung bị trễ extra_delay ngày nhưng có đệm buffer_days ngày tồn an toàn."""
    return np.maximum(0.0, extra_delay - buffer_days) * n_cycles


# ---------------------------------------------------------------- process mining


def variant_table(paths: pd.DataFrame) -> pd.DataFrame:
    """paths: parcel_id, variant_path, duration_hours. Trả bảng biến thể; happy path = biến thể phổ biến nhất."""
    g = paths.groupby("variant_path")["duration_hours"]
    v = pd.DataFrame({"cases": g.size(), "median_hours": g.median(), "p90_hours": g.quantile(0.9)})
    v = v.sort_values("cases", ascending=False).reset_index()
    v["case_share"] = v["cases"] / v["cases"].sum()
    v["variant_id"] = [f"V{i + 1:04d}" for i in range(len(v))]
    v["is_happy_path"] = v.index == 0
    return v[["variant_id", "variant_path", "cases", "case_share", "median_hours", "p90_hours", "is_happy_path"]]
