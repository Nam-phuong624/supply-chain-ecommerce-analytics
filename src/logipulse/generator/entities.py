"""Thực thể tĩnh sinh từ seed (không phụ thuộc ngày): tham chiếu, nhà cung cấp, SKU, khách hàng ban đầu."""
from __future__ import annotations

import datetime as dt
import math
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from logipulse.config import load_reference

WAREHOUSES = ["FC_HCM", "FC_HN", "FC_DN"]
LM_CARRIERS = ["LM_A", "LM_B", "LM_C", "LM_D", "LM_E"]
SERVICES = ["standard", "express", "same_day"]
ZONES = ["intra_city", "intra_region", "inter_region", "remote"]
REGIONS = ["north", "central", "south"]
CHANNELS = ["web", "app", "marketplace_a", "marketplace_b", "social_commerce"]
PAYMENTS = ["cod", "ewallet", "card", "bank_transfer", "bnpl"]
DISTRICTS = ["urban", "suburban", "rural"]
ACQ_CHANNELS = ["organic", "paid_search", "social", "marketplace", "referral"]
COUNTRY_OFFSET_MIN = {"VN": 420, "CN": 480, "KR": 540, "JP": 540, "US": -480, "EU": 60}


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dphi = p2 - p1
    dl = np.radians(lon2) - np.radians(lon1)
    a = np.sin(dphi / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    return 2 * r * np.arcsin(np.sqrt(a))


@dataclass
class Refs:
    prov: pd.DataFrame
    prov_codes: np.ndarray
    prov_names: np.ndarray
    prov_region: np.ndarray            # idx REGIONS
    prov_wh: np.ndarray                # idx WAREHOUSES (kho phục vụ mặc định)
    prov_weight: np.ndarray
    legacy_names: dict[int, list[str]]  # prov idx -> tên cũ (merged) + ascii
    aliases: dict[int, list[str]]
    wh: pd.DataFrame
    wh_prov: np.ndarray
    wh_region: np.ndarray
    wh_capacity: np.ndarray
    wh_opened: list[dt.date]
    dist_km: np.ndarray                # [wh, prov]
    base_zone: np.ndarray              # [wh, prov] idx ZONES (chưa xét rural)
    carriers_by_service: dict[str, list[str]]
    rate_card: dict[tuple[str, str, str], tuple[np.ndarray, np.ndarray]]
    capacity: dict[tuple[str, str], tuple[float, float, float]]
    lanes: pd.DataFrame
    categories: pd.DataFrame
    campaigns: pd.DataFrame
    cost_rates: pd.DataFrame
    ports: pd.DataFrame


def load_refs() -> Refs:
    prov = load_reference("provinces")
    wh = load_reference("warehouses").set_index("warehouse_id").loc[WAREHOUSES].reset_index()
    code_idx = {c: i for i, c in enumerate(prov.province_code)}
    legacy = load_reference("province_legacy_map")
    legacy_names: dict[int, list[str]] = {}
    for r in legacy[legacy.change_type == "merged"].itertuples():
        names = legacy_names.setdefault(code_idx[r.province_code], [])
        for n in (r.legacy_name, r.legacy_name_ascii):
            if n not in names:
                names.append(n)
    aliases: dict[int, list[str]] = {}
    for r in load_reference("province_aliases").itertuples():
        aliases.setdefault(code_idx[r.province_code], []).append(r.alias)
    wh_prov = np.array([code_idx[c] for c in wh.province_code])
    wh_region = np.array([REGIONS.index(r) for r in wh.region])
    prov_region = np.array([REGIONS.index(r) for r in prov.region])
    dist = np.vstack([haversine_km(w.lat, w.lon, prov.lat.to_numpy(), prov.lon.to_numpy()) * 1.25
                      for w in wh.itertuples()])
    base_zone = np.empty((len(WAREHOUSES), len(prov)), dtype=int)
    for i in range(len(WAREHOUSES)):
        for j in range(len(prov)):
            base_zone[i, j] = 0 if wh_prov[i] == j else (1 if wh_region[i] == prov_region[j] else 2)
    carriers = load_reference("carriers")
    by_service = {s: [r.carrier_code for r in carriers.itertuples()
                      if r.carrier_type == "last_mile" and s in str(r.service_levels).split(";")] for s in SERVICES}
    rc = load_reference("rate_card_last_mile")
    rate_card = {}
    for (c, s, z), g in rc.groupby(["carrier_code", "service_level", "zone"]):
        g = g.sort_values("max_weight_kg")
        rate_card[(c, s, z)] = (g.max_weight_kg.to_numpy(float), g.price_vnd.to_numpy(float))
    cap = {(r.warehouse_id, r.carrier_code): (r.base_parcels_per_day, r.annual_growth_rate, r.campaign_surge_multiplier)
           for r in load_reference("carrier_capacity").itertuples()}
    w = prov.demand_weight.to_numpy(float)
    return Refs(
        prov=prov, prov_codes=prov.province_code.to_numpy(), prov_names=prov.province_name.to_numpy(),
        prov_region=prov_region, prov_wh=np.array([WAREHOUSES.index(x) for x in prov.serving_warehouse_id]),
        prov_weight=w / w.sum(), legacy_names=legacy_names, aliases=aliases, wh=wh, wh_prov=wh_prov,
        wh_region=wh_region, wh_capacity=wh.daily_capacity_orders.to_numpy(float),
        wh_opened=[dt.date.fromisoformat(x) for x in wh.opened_date], dist_km=dist, base_zone=base_zone,
        carriers_by_service=by_service, rate_card=rate_card, capacity=cap,
        lanes=load_reference("lanes").set_index("lane_id"), categories=load_reference("categories"),
        campaigns=load_reference("campaigns").set_index("campaign_code"), cost_rates=load_reference("cost_rates"),
        ports=load_reference("ports").set_index("port_code"),
    )


def shipping_cost(refs: Refs, carrier: str, service: str, zone: str, weight: float) -> int:
    key = (carrier, service, zone)
    if key not in refs.rate_card:  # dịch vụ không có biểu phí riêng -> dùng standard
        key = (carrier, "standard", zone) if (carrier, "standard", zone) in refs.rate_card else ("LM_A", service, zone)
    ws, ps = refs.rate_card[key]
    i = int(np.searchsorted(ws, weight, side="left"))
    if i < len(ws):
        return int(ps[i])
    step = (ps[-1] - ps[-2]) / (ws[-1] - ws[-2])
    return int(round(ps[-1] + math.ceil(weight - ws[-1]) * step, -2))


# ------------------------------------------------------------------ suppliers / products
@dataclass
class Catalog:
    suppliers: pd.DataFrame                 # bảng xuất + cột nội bộ
    sku: np.ndarray
    category: np.ndarray                    # tên ngành
    cat_idx: np.ndarray
    subcategory: np.ndarray
    supplier_idx: np.ndarray
    price: np.ndarray                       # list_price_vnd
    cost_usd: np.ndarray
    weight: np.ndarray
    volume_cm3: np.ndarray
    fragile: np.ndarray
    bulky: np.ndarray
    launch: np.ndarray                      # ordinal ngày mở bán
    pop: np.ndarray                         # trọng số phổ biến toàn cục (tổng = 1)
    return_rate: np.ndarray
    products: pd.DataFrame                  # bảng xuất
    extra: dict = field(default_factory=dict)


def build_catalog(seed: int, scale: dict, refs: Refs) -> Catalog:
    rng = np.random.default_rng([seed, 1, 1])
    n_sup = scale["n_suppliers"]
    lane_by_origin = {"CN_SHANGHAI": "L01", "CN_NINGBO": "L02", "CN_SHENZHEN": "L03", "KR_BUSAN": "L05",
                      "JP_YOKOHAMA": "L06", "US_LOSANGELES": "L07", "NL_ROTTERDAM": "L08", "DE_HAMBURG": "L09"}
    origin_cycle = {"CN": ["CN_SHANGHAI", "CN_NINGBO", "CN_SHENZHEN"], "KR": ["KR_BUSAN"], "JP": ["JP_YOKOHAMA"],
                    "US": ["US_LOSANGELES"], "EU": ["NL_ROTTERDAM", "DE_HAMBURG"]}
    rows = []
    i = 0
    for country_key in ["domestic", "CN", "KR", "JP", "US", "EU"]:
        for k in range(int(n_sup[country_key])):
            i += 1
            country = "VN" if country_key == "domestic" else country_key
            origin = None if country == "VN" else origin_cycle[country][k % len(origin_cycle[country])]
            rows.append({
                "supplier_id": f"S{i:03d}",
                "supplier_name": f"{country} Supplier {i:03d} Co., Ltd (hư cấu)",
                "country_code": country,
                "supply_mode": "domestic_truck" if country == "VN" else "ocean_import",
                "origin_port_code": origin,
                "default_lane_id": None if origin is None else lane_by_origin[origin],
                "production_lead_days": int(max(3, round(rng.normal(10, 3)))),
                "on_time_ready_rate": float(np.clip(rng.normal(0.85, 0.07), 0.5, 0.99)),
                "payment_terms": str(rng.choice(["NET30", "NET45", "NET60", "TT_ADVANCE"], p=[0.35, 0.3, 0.2, 0.15])),
                "incoterm": "DAP" if country == "VN" else str(rng.choice(["FOB", "EXW", "CIF"], p=[0.6, 0.15, 0.25])),
            })
    sup = pd.DataFrame(rows)
    sup_by_country = {c: np.flatnonzero(sup.country_code.to_numpy() == c) for c in sup.country_code.unique()}

    cats = refs.categories
    n = int(scale["n_skus"])
    shares = cats.sku_share.to_numpy(float)
    raw = shares / shares.sum() * n
    counts = np.floor(raw).astype(int)
    for j in np.argsort(-(raw - counts))[: n - counts.sum()]:
        counts[j] += 1
    cat_idx = np.repeat(np.arange(len(cats)), counts)
    src_cols = ["src_domestic", "src_CN", "src_KR", "src_JP", "src_US", "src_EU"]
    src_country = ["VN", "CN", "KR", "JP", "US", "EU"]
    sku, subcat, sup_idx, price, cost, weight, vol, fragile, bulky, launch, pop_in_cat, origin = ([] for _ in range(12))
    hist_start = dt.date(2022, 1, 1).toordinal()
    for j, c in enumerate(cats.itertuples()):
        m = counts[j]
        subs = str(c.subcategories).split(";")
        probs = np.array([getattr(c, s) for s in src_cols], float)
        probs = probs / probs.sum()
        ranks = rng.permutation(m) + 1
        for k in range(m):
            country = src_country[int(rng.choice(6, p=probs))]
            cands = sup_by_country[country]
            sup_idx.append(int(cands[rng.integers(len(cands))]))
            origin.append(country)
            subcat.append(subs[int(rng.integers(len(subs)))])
            p = float(np.exp(rng.normal(np.log(c.price_vnd_median), c.price_log_sd)))
            p = float(max(19000, round(p, -3)))
            price.append(p)
            cost.append(p / 25000 * float(rng.uniform(0.35, 0.55)))
            is_bulky = bool(rng.random() < c.bulky_share)
            w = float(np.exp(rng.normal(np.log(c.weight_kg_median), 0.5))) * (3.0 if is_bulky else 1.0)
            w = float(np.clip(round(w, 2), 0.05, 60))
            weight.append(w)
            dens = float(rng.uniform(0.12, 0.45)) if not is_bulky else float(rng.uniform(0.05, 0.15))
            vol.append(w * 1000 / dens)
            fragile.append(bool(rng.random() < c.fragile_share))
            bulky.append(is_bulky)
            if rng.random() < 0.10:
                launch.append(hist_start + int(rng.integers(30, 1600)))
            else:
                launch.append(dt.date(2019, 1, 1).toordinal() + int(rng.integers(0, 1090)))
            pop_in_cat.append(1.0 / ranks[k] ** 1.1)
    cat_idx = np.asarray(cat_idx)
    pop_in_cat = np.asarray(pop_in_cat)
    pop = np.zeros(n)
    for j in range(len(cats)):
        msk = cat_idx == j
        pop[msk] = shares[j] / shares.sum() * pop_in_cat[msk] / pop_in_cat[msk].sum()
    perm_ids = rng.permutation(np.arange(10000, 99999))[:n]
    sku_ids = np.array([f"SKU-{x:05d}" for x in np.sort(perm_ids)])
    vol_arr = np.asarray(vol)
    dims = np.cbrt(vol_arr)
    length = np.round(dims * rng.uniform(1.1, 1.6, n), 1)
    width = np.round(dims * rng.uniform(0.7, 1.0, n), 1)
    height = np.round(vol_arr / (length * width), 1)
    brands = [f"Brand {chr(65 + int(x) % 26)}{int(x) % 7}" for x in rng.integers(0, 200, n)]
    cat_names = cats.category.to_numpy()[cat_idx]
    products = pd.DataFrame({
        "sku": sku_ids,
        "product_name": [f"{cat_names[k].replace('_', ' ').title()} {subcat[k].replace('_', ' ')} #{k + 1}" for k in range(n)],
        "category": cat_names, "subcategory": subcat, "brand": brands,
        "supplier_id": sup.supplier_id.to_numpy()[sup_idx], "origin_country": origin,
        "unit_cost_usd": np.round(cost, 2), "list_price_vnd": np.asarray(price).astype(np.int64),
        "weight_kg": weight, "length_cm": length, "width_cm": width, "height_cm": height,
        "is_fragile": fragile, "is_bulky": bulky,
        "launch_date": [dt.date.fromordinal(x) for x in launch],
    })
    return Catalog(
        suppliers=sup, sku=sku_ids, category=cat_names, cat_idx=cat_idx, subcategory=np.asarray(subcat),
        supplier_idx=np.asarray(sup_idx), price=np.asarray(price), cost_usd=np.round(cost, 2),
        weight=np.asarray(weight), volume_cm3=vol_arr, fragile=np.asarray(fragile), bulky=np.asarray(bulky),
        launch=np.asarray(launch), pop=pop / pop.sum(), return_rate=cats.base_return_rate.to_numpy(float)[cat_idx],
        products=products,
    )


def initial_customers(seed: int, n: int, refs: Refs, lifecycle: dict, district_mix: dict) -> dict[str, np.ndarray]:
    """25.000 khách ban đầu (customer_since 2019-2021). lambda_i ~ Gamma(shape, mean) đơn/năm, độc lập tỉnh/kênh."""
    rng = np.random.default_rng([seed, 1, 2])
    shape = float(lifecycle["purchase_rate_per_year"]["gamma_shape"])
    mean = float(lifecycle["purchase_rate_per_year"]["gamma_mean"])
    since0 = dt.date(2019, 1, 1).toordinal()
    span = dt.date(2021, 12, 31).toordinal() - since0
    return {
        "since": since0 + rng.integers(0, span + 1, n),
        "prov": rng.choice(len(refs.prov_codes), n, p=refs.prov_weight),
        "district": rng.choice(3, n, p=[district_mix[k] for k in DISTRICTS]),
        "acq": rng.choice(len(ACQ_CHANNELS), n, p=[0.34, 0.22, 0.2, 0.16, 0.08]),
        "member": rng.random(n) < 0.25,
        "lam": rng.gamma(shape, mean / shape, n),
        "u_alive": rng.random(n),
    }
