"""Lõi mô phỏng day-step của LP Commerce (xem docs/03_GENERATOR_SPEC.md).

Nguyên tắc: mọi quyết định tại ngày d chỉ dùng dữ liệu vĩ mô <= d; sự kiện phụ thuộc tương lai được lên lịch
(self.S['sched'][ordinal]) và chốt khi mô phỏng tới ngày đó. RNG theo ngày: default_rng([seed, yyyymmdd, stream]).
Không xuất sự thật ẩn (routing/diversion, multiplier, trạng thái sống/chết của khách...).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import logging
import math
from collections import defaultdict

import numpy as np

from logipulse.generator import entities as E
from logipulse.generator.calendar import day_info
from logipulse.generator.macro import MacroSignals
from logipulse.generator.writer import Writer

log = logging.getLogger(__name__)
H = dt.timedelta(hours=1)
MIN = dt.timedelta(minutes=1)
DAY = dt.timedelta(days=1)
WD = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
FX = 25000
CUTOFF_HOUR = 16
EV_ORDER_WH = ["ORDER_RELEASED", "PICK_STARTED", "PICKED", "PACKED", "HANDED_OVER"]


def ts_raw(ts: dt.datetime, offset_min: int = 420) -> str:
    sign = "+" if offset_min >= 0 else "-"
    a = abs(offset_min)
    return f"{ts:%Y-%m-%dT%H:%M:%S}{sign}{a // 60:02d}:{a % 60:02d}"


def ymd(d: dt.date) -> int:
    return d.year * 10000 + d.month * 100 + d.day


class Sim:
    def __init__(self, cfg: dict, refs: E.Refs, cat: E.Catalog, macro: MacroSignals, seed: int,
                 state: dict | None, writer: Writer):
        self.cfg, self.refs, self.cat, self.macro, self.seed, self.w = cfg, refs, cat, macro, seed, writer
        self.mult_key = tuple(sorted((k, float(v)) for k, v in cfg["campaign_demand_multipliers"].items()))
        self.n_sku = len(cat.sku)
        sup = cat.suppliers
        self.sup_ids = sup.supplier_id.to_numpy()
        self.sup_country = sup.country_code.to_numpy()
        self.sup_prod = sup.production_lead_days.to_numpy()
        self.sup_ontime = sup.on_time_ready_rate.to_numpy()
        self.sup_origin = sup.origin_port_code.to_numpy()
        self.sup_skus = {s: np.flatnonzero(cat.supplier_idx == s) for s in range(len(sup))}
        lm = cfg["last_mile"]
        self.base_hours = lm["base_delivery_hours"]
        self.speed = lm["carrier_speed_multiplier"]
        self.cmix = lm["carrier_mix"]
        self.promised = lm["promised_days"]
        self.defects = {k: v for k, v in cfg["defects"].items() if k != "fx_rate_usd_vnd"}
        legacy_share = refs.prov_weight[list(refs.legacy_names)].sum()
        alias_share = refs.prov_weight[list(refs.aliases)].sum()
        self.p_legacy = min(1.0, self.defects["legacy_province_name"]["rate"] / legacy_share)
        self.p_alias = min(1.0, self.defects["province_alias_variant"]["rate"] / alias_share)
        self.S = state if state is not None else None
        self.stats: dict[str, int] = defaultdict(int)
        self._rngs: dict = {}
        self.pay_rates = {r.applies_to: float(r.rate) for r in refs.cost_rates.itertuples()
                          if r.cost_type == "payment_fee"}
        dmg = cfg["customer_experience"]["damage_prob"]
        self.p_damage = (float(dmg["base"]), float(dmg["fragile"]))
        self.boot_batch = None
        self.load_today: dict = {}
        self.day_mf: list = []
        self.touched = {k: set() for k in ("orders", "parcels", "ships", "pos")}

    # ================================================================== helpers
    def rng(self, d: dt.date, stream: int) -> np.random.Generator:
        """RNG theo (ngày, luồng), dùng tuần tự trong ngày (thứ tự xử lý tất định) -> tái lập được."""
        key = (d.toordinal(), stream)
        g = self._rngs.get(key)
        if g is None:
            g = self._rngs[key] = np.random.default_rng([self.seed, ymd(d), stream])
        return g

    def hu(self, table: str, key: str, what: str) -> float:
        h = hashlib.blake2b(f"{self.seed}|{table}|{key}|{what}".encode(), digest_size=8).digest()
        return int.from_bytes(h, "little") / 2.0**64

    def sched(self, d: dt.date, *action) -> None:
        self.S["sched"].setdefault(d.toordinal(), []).append(action)

    def new_id(self, kind: str) -> int:
        self.S["ctr"][kind] += 1
        return self.S["ctr"][kind]

    def wh_open(self, wi: int, d: dt.date) -> bool:
        return d >= self.refs.wh_opened[wi]

    def default_wh(self, prov: int, d: dt.date) -> int:
        wi = int(self.refs.prov_wh[prov])
        return wi if self.wh_open(wi, d) else 0

    def zone_of(self, wi: int, prov: int, district: int) -> int:
        z = int(self.refs.base_zone[wi, prov])
        if district == 2 and z != 0:
            return 3
        return z

    def demand_factor(self, d: dt.date, info) -> float:
        sc = self.cfg["scale"]
        doy = d.timetuple().tm_yday
        seas = 1 + float(sc["yearly_seasonality_amplitude"]) * math.sin(2 * math.pi * (doy - 244) / 365)
        return float(sc["weekly_multipliers"][WD[d.weekday()]]) * seas * info.campaign_mult

    def base_level(self, d: dt.date) -> float:
        sc = self.cfg["scale"]
        t = (d - dt.date.fromisoformat(self.cfg["meta"]["ops_history_start"])).days
        return float(sc["orders_per_day_base"]) * (1 + float(sc["annual_growth_rate"])) ** (t / 365.0)

    def province_raw(self, table: str, key: str, prov: int, mf: list, col: str) -> str:
        """Giá trị tỉnh (sạch = province_name) + cài lỗi tên cũ/biến thể nhất quán theo khóa."""
        if prov in self.refs.legacy_names and self.hu(table, key, "legacy") < self.p_legacy:
            names = self.refs.legacy_names[prov]
            mf.append((table, key, "legacy_province_name", col))
            return names[int(self.hu(table, key, "legacy_pick") * len(names))]
        if prov in self.refs.aliases and self.hu(table, key, "alias") < self.p_alias:
            names = self.refs.aliases[prov]
            mf.append((table, key, "province_alias_variant", col))
            return names[int(self.hu(table, key, "alias_pick") * len(names))]
        return str(self.refs.prov_names[prov])

    def manifest(self, entries: list, d: dt.date) -> None:
        for table, key, dtype, col in entries:
            self.w.add("_defects", {"source_table": table, "record_key": key, "defect_type": dtype,
                                    "column_name": col, "injected_date": d}, d)
            self.stats[f"defect:{dtype}"] += 1

    # ================================================================== cold start
    def cold_start(self, d0: dt.date) -> None:
        cfg = self.cfg
        n0 = int(cfg["scale"]["n_customers_initial"])
        c = E.initial_customers(self.seed, n0, self.refs, cfg["customer_lifecycle"], cfg["scale"]["district_type_mix"])
        # khách ban đầu "đang sống" với xác suất p0 để tốc độ mua tổng ≈ 72% nhu cầu đầu kỳ (phần còn lại: khách mới)
        p0 = min(1.0, 0.72 * self.base_level(d0) * 365.0 / c["lam"].sum())
        self.S = {
            "seed": self.seed, "start": d0.toordinal(), "last": None,
            "ctr": defaultdict(int),
            "cust": {"since": c["since"], "prov": c["prov"], "district": c["district"], "acq": c["acq"],
                     "member": c["member"], "lam": c["lam"], "alive": c["u_alive"] < p0,
                     "open": np.zeros(n0, dtype=np.int32), "norders": np.ones(n0, dtype=np.int32)},
            "inv": {k: np.zeros((3, self.n_sku), dtype=np.int64)
                    for k in ("on_hand", "reserved", "inbound_open", "backorder")},
            "ewma": np.zeros((3, self.n_sku)), "last_act": np.full((3, self.n_sku), -10**6, dtype=np.int64),
            "wh_init": [False, False, False],
            "held": {}, "orders": {}, "parcels": {}, "pos": {}, "ships": {}, "returns": {},
            "sched": {}, "cap_used": {},
            "lead_plan": np.zeros((len(self.sup_ids), 3)),
        }
        self.S["ctr"]["customer"] = n0
        exp_units = self.expected_units(d0)
        self.S["ewma"][:] = exp_units
        for s in range(len(self.sup_ids)):
            for wi in range(3):
                self.S["lead_plan"][s, wi] = self.nominal_lead(s, wi)
        for wi in range(3):
            if self.wh_open(wi, d0):
                self.init_wh_stock(wi, d0, record=False)
        # bảng tĩnh
        ts0 = dt.datetime.combine(d0, dt.time(0, 0, 1))
        for r in self.cat.suppliers.to_dict("records"):
            self.w.add("suppliers", r, d0)
        mf = []
        for r in self.cat.products.to_dict("records"):
            r["updated_at"] = ts0
            if self.hu("products", r["sku"], "missing_weight") < self.defects["missing_weight"]["rate"]:
                r["weight_kg"] = None
                mf.append(("products", r["sku"], "missing_weight", "weight_kg"))
            self.w.add("products", r, d0)
        for i in range(n0):
            self.emit_customer(i, d0, ts0, mf)
        self.manifest(mf, d0)
        self.bootstrap_pipeline(d0)
        for sid in sorted(self.touched["ships"]):
            if sid in self.S["ships"]:
                sh = self.S["ships"][sid]
                self.emit_changed("inbound_shipments", sh, sh["rec"], d0)
        for pid in sorted(self.touched["pos"]):
            if pid in self.S["pos"]:
                po = self.S["pos"][pid]
                self.emit_changed("purchase_orders", po, po["rec"], d0)
        self.manifest(self.day_mf, d0)
        self.day_mf = []

    def expected_units(self, d: dt.date) -> np.ndarray:
        """Nhu cầu kỳ vọng (đơn vị/ngày) theo (kho, SKU) - dùng khởi tạo tồn kho & dự báo ban đầu."""
        units_per_order = (1 + 0.65) * (1 + 0.25)
        tot = self.base_level(d) * units_per_order
        whw = np.zeros(3)
        for p, wv in enumerate(self.refs.prov_weight):
            whw[self.default_wh(p, d)] += wv
        launched = (self.cat.launch <= d.toordinal() + 60).astype(float)
        pop = self.cat.pop * launched
        pop = pop / pop.sum()
        return np.outer(whw, pop) * tot

    def nominal_lead(self, s: int, wi: int) -> float:
        prod = float(self.sup_prod[s])
        if self.sup_country[s] == "VN":
            return prod + 3.0
        lane = self.lane_for(s, wi)
        lr = self.refs.lanes.loc[lane]
        return prod + 3.0 + float(lr.base_transit_days) + 4.5 + self.port_to_wh(lr.dest_port_code, wi)

    def lane_for(self, s: int, wi: int) -> str:
        origin = self.sup_origin[s]
        wh = E.WAREHOUSES[wi]
        if self.sup_country[s] == "EU":
            return {"FC_HCM": "L08", "FC_HN": "L09", "FC_DN": "L10"}[wh]
        if origin == "CN_SHENZHEN":
            return "L04" if wh == "FC_HN" else "L03"
        return {"CN_SHANGHAI": "L01", "CN_NINGBO": "L02", "KR_BUSAN": "L05", "JP_YOKOHAMA": "L06",
                "US_LOSANGELES": "L07"}[origin]

    def port_to_wh(self, port: str, wi: int) -> float:
        base = float(self.cfg["inbound"]["destination_port"]["port_to_wh_days"][port])
        served = str(self.refs.wh.inbound_port_codes.iloc[wi]).split(";")
        return base if port in served else base + 2.5

    def init_wh_stock(self, wi: int, d: dt.date, record: bool) -> None:
        exp = self.expected_units(d)[wi]
        cover = int(self.cfg["inventory"]["initial_days_of_cover"])
        qty = np.ceil(exp * cover).astype(np.int64)
        qty[self.cat.launch > d.toordinal()] = 0
        self.S["inv"]["on_hand"][wi] += qty
        if record:
            self.received_today[wi] += qty
        self.S["wh_init"][wi] = True

    def bootstrap_pipeline(self, d0: dt.date) -> None:
        """Đường ống hàng nhập đang chạy tại cold start: PO hằng tuần trong khoảng lead time trước d0
        (mô phỏng như thật, xử lý các mốc < d0 ngay; bản ghi phát hành với _batch_date = d0)."""
        exp = self.expected_units(d0)
        first = None
        for s in range(len(self.sup_ids)):
            if self.sup_country[s] == "VN":
                continue
            for wi in range(3):
                if not self.wh_open(wi, d0):
                    continue
                skus = self.sup_skus[s]
                skus = skus[self.cat.launch[skus] <= d0.toordinal()]
                if len(skus) == 0:
                    continue
                lead = int(round(self.nominal_lead(s, wi)))
                for back in range(lead - 7, 0, -7):
                    po_date = d0 - dt.timedelta(days=back)
                    qty = np.ceil(exp[wi, skus] * 7).astype(int)
                    lines = [(int(k), int(q)) for k, q in zip(skus, qty, strict=False) if q > 0]
                    if lines:
                        self.create_po(s, wi, po_date, lines, batch=d0)
                        first = po_date if first is None else min(first, po_date)
        if first is None:
            return
        # xử lý các mốc đã xảy ra trước d0 theo thứ tự ngày
        self.boot_batch = d0
        dd = first
        while dd < d0:
            self.cur = dd
            self.run_actions(dd, kinds=None, boot=True)
            dd += DAY
        self.boot_batch = None

    # ================================================================== day loop
    def run_day(self, d: dt.date) -> None:
        self.cur = d
        self.boot_batch = None
        self.w.month_boundary(d)
        self.received_today = np.zeros((3, self.n_sku), dtype=np.int64)
        self.shipped_today = np.zeros((3, self.n_sku), dtype=np.int64)
        self.adjust_today = np.zeros((3, self.n_sku), dtype=np.int64)
        self.touched = {k: set() for k in ("orders", "parcels", "ships", "pos")}
        self.day_orders: list[dict] = []
        self.load_today = {}
        info = day_info(d, self.mult_key)
        for wi in range(3):
            if not self.S["wh_init"][wi] and self.wh_open(wi, d):
                self.init_wh_stock(wi, d, record=True)
        self.run_actions(d, kinds={"wh_arrival"})
        self.process_held(d)
        self.avail0 = self.S["inv"]["on_hand"] - self.S["inv"]["reserved"]
        self.new_orders(d, info)
        self.run_actions(d, kinds=None)
        self.replenish(d)
        self.inventory_snapshot(d)
        self.sessions(d, info)
        self.emit_cdc(d)
        self.S["last"] = d.toordinal()
        for k in [k for k in self.S["cap_used"] if k[0] < d.toordinal() - 3]:
            del self.S["cap_used"][k]

    def run_actions(self, d: dt.date, kinds: set | None, boot: bool = False) -> None:
        o = d.toordinal()
        guard = 0
        while True:
            acts = self.S["sched"].get(o, [])
            if kinds is not None:
                todo = [a for a in acts if a[0] in kinds]
                rest = [a for a in acts if a[0] not in kinds]
            else:
                todo, rest = acts, []
            if boot:
                rest += [a for a in todo if a[0] not in self.BOOT_KINDS]
                todo = [a for a in todo if a[0] in self.BOOT_KINDS]
            if not todo:
                break
            self.S["sched"][o] = rest
            for a in todo:
                getattr(self, "act_" + a[0])(d, *a[1:])
            guard += 1
            if guard > 50:
                raise RuntimeError("vòng lặp hành động không hội tụ")
        if not self.S["sched"].get(o):
            self.S["sched"].pop(o, None)
        elif boot:  # hành động không thuộc pha bootstrap (phát hành sự kiện...) dời sang d0
            moved = self.S["sched"].pop(o)
            self.S["sched"].setdefault(self.boot_batch.toordinal(), []).extend(moved)

    BOOT_KINDS = {"po_ready", "ship_atd", "ship_ata", "ship_upd", "po_upd", "wh_arrival", "emit_ev"}

    def batch(self, d: dt.date) -> dt.date:
        return self.boot_batch or d

    # ================================================================== customers
    def emit_customer(self, i: int, d: dt.date, ts: dt.datetime, mf: list) -> None:
        C = self.S["cust"]
        cid = f"C{i + 1:07d}"
        row = {
            "customer_id": cid, "customer_since": dt.date.fromordinal(int(C["since"][i])),
            "province_raw": self.province_raw("customers", cid, int(C["prov"][i]), mf, "province_raw"),
            "district_type": E.DISTRICTS[int(C["district"][i])], "acquisition_channel": E.ACQ_CHANNELS[int(C["acq"][i])],
            "is_member": bool(C["member"][i]), "updated_at": ts,
        }
        self.w.add("customers", row, d)

    def add_customers(self, n: int, d: dt.date, rng: np.random.Generator) -> np.ndarray:
        C = self.S["cust"]
        lc = self.cfg["customer_lifecycle"]["purchase_rate_per_year"]
        shape, mean = float(lc["gamma_shape"]), float(lc["gamma_mean"])
        dm = self.cfg["scale"]["district_type_mix"]
        start = len(C["lam"])
        new = {
            "since": np.full(n, d.toordinal()), "prov": rng.choice(34, n, p=self.refs.prov_weight),
            "district": rng.choice(3, n, p=[dm[k] for k in E.DISTRICTS]),
            "acq": rng.choice(5, n, p=[0.3, 0.24, 0.22, 0.17, 0.07]), "member": rng.random(n) < 0.15,
            "lam": rng.gamma(shape, mean / shape, n), "alive": np.ones(n, bool),
            "open": np.zeros(n, np.int32), "norders": np.zeros(n, np.int32),
        }
        for k, v in new.items():
            C[k] = np.concatenate([C[k], v.astype(C[k].dtype)])
        self.S["ctr"]["customer"] = len(C["lam"])
        return np.arange(start, start + n)

    # ================================================================== demand & orders
    def order_minutes(self, rng: np.random.Generator, n: int, campaign_peak: bool) -> np.ndarray:
        """Giờ đặt hàng: hỗn hợp liên tục (không nhảy bậc tại 16:00) - đỉnh 20-22h, ngày chiến dịch có đỉnh 0-1h."""
        comps = [("u", 360, 1440, 0.27), ("u", 0, 360, 0.03), ("n", 630, 90, 0.17), ("n", 780, 70, 0.13),
                 ("n", 1260, 85, 0.40)]
        if campaign_peak:
            comps.append(("n", 30, 40, 0.30))
        wts = np.array([c[3] for c in comps])
        k = rng.choice(len(comps), n, p=wts / wts.sum())
        out = np.empty(n)
        for j, (typ, a, b, _) in enumerate(comps):
            m = k == j
            cnt = int(m.sum())
            if not cnt:
                continue
            out[m] = rng.uniform(a, b, cnt) if typ == "u" else rng.normal(a, b, cnt)
        return np.sort(np.mod(out, 1440.0))

    def new_orders(self, d: dt.date, info) -> None:
        rng = self.rng(d, 1)
        sc = self.cfg["scale"]
        lam_d = self.base_level(d) * self.demand_factor(d, info)
        k = 40.0
        n = int(rng.negative_binomial(k, k / (k + lam_d)))
        if n == 0:
            return
        peak = bool(info.campaign_code and info.campaign_code.startswith(("DD", "BLACK")))
        mins = self.order_minutes(rng, n, peak)
        C = self.S["cust"]
        elig = np.flatnonzero(C["alive"] & (C["open"] == 0) & (C["since"] <= d.toordinal()))
        lam = C["lam"][elig]
        e_ex = lam.sum() / 365.0 * self.demand_factor(d, info)
        n_ex = int(min(n, rng.poisson(e_ex), len(elig)))
        if n_ex > 0:  # lấy mẫu không hoàn lại theo trọng số lambda (Gumbel top-k, O(n))
            keys = np.log(lam) + rng.gumbel(size=len(lam))
            chosen = elig[np.argpartition(-keys, n_ex - 1)[:n_ex]]
            chosen = np.sort(chosen)
        else:
            chosen = np.array([], int)
        newc = self.add_customers(n - n_ex, d, rng)
        custs = np.concatenate([chosen, newc])
        rng.shuffle(custs)
        new_ts = dt.datetime.combine(d, dt.time(0, 0))
        for ci in newc:
            self.emit_customer(int(ci), d, new_ts + dt.timedelta(minutes=float(mins[0])), self.day_mf)
        # thuộc tính đơn (vector hóa)
        ch = rng.choice(5, n, p=[sc["channel_mix"][c] for c in E.CHANNELS])
        mob_nonapp = (sc["device_mix"]["mobile"] - sc["channel_mix"]["app"]) / (1 - sc["channel_mix"]["app"])
        dev_mobile = np.where(ch == 1, True, rng.random(n) < mob_nonapp)
        pay = rng.choice(5, n, p=[sc["payment_mix"][p] for p in E.PAYMENTS])
        svc = rng.choice(3, n, p=[sc["service_mix"][s] for s in E.SERVICES])
        other_addr = rng.random(n) < 0.05
        oprov = rng.choice(34, n, p=self.refs.prov_weight)
        odist = rng.choice(3, n, p=[sc["district_type_mix"][k] for k in E.DISTRICTS])
        n_items = np.minimum(1 + rng.poisson(0.65, n), 8)
        u_cancel = rng.random(n)
        u_misc = rng.random((n, 4))
        launched = self.cat.launch <= d.toordinal()
        p_sku = self.cat.pop * launched
        p_sku = p_sku / p_sku.sum()
        tot_lines = int(n_items.sum())
        sku_draw = rng.choice(self.n_sku, tot_lines, p=p_sku)
        qty_draw = np.minimum(1 + rng.poisson(0.25, tot_lines), 5)
        u_line = rng.random((tot_lines, 3))
        load = defaultdict(int)
        prov_arr = np.where(other_addr, oprov, C["prov"][custs])
        for p in prov_arr:
            load[self.default_wh(int(p), d)] += 1
        self.load_today = load
        pos = 0
        for j in range(n):
            ci = int(custs[j])
            m = int(n_items[j])
            self.create_order(d, info, rng, ci, float(mins[j]), int(ch[j]), bool(dev_mobile[j]), int(pay[j]),
                              int(svc[j]), bool(other_addr[j]), int(oprov[j]), int(odist[j]),
                              sku_draw[pos:pos + m], qty_draw[pos:pos + m], u_line[pos:pos + m],
                              float(u_cancel[j]), u_misc[j], p_sku, launched)
            pos += m

    def pick_lines(self, skus: np.ndarray, rng: np.random.Generator, p_sku: np.ndarray, u: np.ndarray,
                   launched: np.ndarray) -> list[int]:
        out: list[int] = []
        for i, s in enumerate(skus):
            s = int(s)
            if i == 1 and len(skus) >= 2 and u[i, 0] < 0.30:  # basket affinity: cùng subcategory
                same = np.flatnonzero((self.cat.subcategory == self.cat.subcategory[out[0]]) & launched)
                same = same[same != out[0]]
                if len(same):
                    w = self.cat.pop[same]
                    s = int(same[min(int(u[i, 1] * len(same)), len(same) - 1)] if w.sum() == 0 else
                            rng.choice(same, p=w / w.sum()))
            tries = 0
            while s in out and tries < 3:
                s = int(rng.choice(self.n_sku, p=p_sku))
                tries += 1
            if s not in out:
                out.append(s)
        return out

    def shipping_fee(self, zone: int, svc: int, goods: int) -> int:
        if svc == 2:
            return 40000
        base = [15000, 22000, 30000, 38000][zone] + (15000 if svc == 1 else 0)
        if svc == 0 and goods >= 499000 and zone != 3:
            return 0
        return base

    def promised_date(self, d: dt.date, svc: int, zone: int, after: bool) -> tuple[dt.date, int]:
        days = int(self.promised[E.SERVICES[svc]][E.ZONES[zone]]) + (1 if after else 0)
        extra = 0
        for k in range(0, days + 1):
            if day_info(d + dt.timedelta(days=k), self.mult_key).is_tet_off:
                extra += 1
        days += extra
        return d + dt.timedelta(days=days), days

    def create_order(self, d, info, rng, ci, minute, ch, mobile, pay, svc, other, oprov, odist, skus, qtys, ul,
                     u_cancel, um, p_sku, launched) -> None:
        C = self.S["cust"]
        oid_n = self.new_id("order")
        oid = f"OD{oid_n:010d}"
        prov = oprov if other else int(C["prov"][ci])
        dist = odist if other else int(C["district"][ci])
        wi = self.default_wh(prov, d)
        zone = self.zone_of(wi, prov, dist)
        if svc == 2 and zone != 0:
            svc = 1
        ots = dt.datetime.combine(d, dt.time(0)) + dt.timedelta(minutes=minute)
        after = ots.hour >= CUTOFF_HOUR
        promised, pdays = self.promised_date(d, svc, zone, after)
        line_skus = self.pick_lines(skus, rng, p_sku, ul, launched)
        lines = []
        for i, s in enumerate(line_skus):
            q = int(qtys[i])
            price = int(self.cat.price[s])
            disc = int(round(q * price * info.discount_pct, -2)) if info.discount_pct > 0 and ul[i, 2] < 0.7 else 0
            lines.append([s, q, price, disc, "fulfilled"])
        subtotal = sum(ln[1] * ln[2] for ln in lines)
        discount = sum(ln[3] for ln in lines)
        fee = self.shipping_fee(zone, svc, subtotal - discount)
        total = subtotal - discount + fee
        is_cod = pay == 0
        mf = self.day_mf
        rec = {
            "order_id": oid, "customer_id": f"C{ci + 1:07d}", "order_ts_raw": ts_raw(ots),
            "channel": E.CHANNELS[ch], "device": "mobile" if mobile else "desktop",
            "campaign_code": info.campaign_code if info.discount_pct > 0 else None,
            "payment_method": E.PAYMENTS[pay],
            "ship_to_province_raw": self.province_raw("orders", oid, prov, mf, "ship_to_province_raw"),
            "ship_to_district_type": E.DISTRICTS[dist], "warehouse_id": E.WAREHOUSES[wi],
            "service_level": E.SERVICES[svc], "promised_delivery_date": promised,
            "subtotal_vnd": subtotal, "discount_vnd": discount, "shipping_fee_vnd": fee, "total_vnd": total,
            "order_status": "placed", "cancel_reason": None, "updated_at": ots,
        }
        first = int(C["norders"][ci]) == 0
        C["norders"][ci] += 1
        C["open"][ci] += 1
        o = {"rec": rec, "ci": ci, "first": first, "lines": lines, "wh": wi, "prov": prov, "dist": dist,
             "zone": zone, "svc": svc, "cod": is_cod, "ots": ots, "np": 0, "new": True, "mf": [],
             "promised": promised, "fee": fee, "pdays": pdays, "ch": ch, "mobile": mobile}
        self.S["orders"][oid] = o
        self.touched["orders"].add(oid)
        # order_items: ghi 1 lần khi đặt (có lỗi sku_format / non_positive_qty)
        # thanh toán
        rates = self.pay_rates
        o["pay"] = {"order_id": oid, "payment_method": E.PAYMENTS[pay], "amount_vnd": total,
                    "payment_fee_vnd": int(round(float(rates.get(E.PAYMENTS[pay], 0.0)) * total)),
                    "cod_fee_vnd": int(round(0.008 * total)) if is_cod else 0,
                    "payment_status": "pending" if is_cod else "captured", "updated_at": ots}
        self.day_orders.append(o)
        # hủy không do hết hàng
        reason = None
        if u_cancel < 0.03:
            reason = "customer_request"
        elif u_cancel < 0.03 + 0.015 and not is_cod:
            reason = "payment_failed"
        elif u_cancel < 0.048:
            reason = "fraud_check"
        elif u_cancel < 0.053:
            reason = "address_issue"
        if reason:
            cts = min(ots + dt.timedelta(minutes=10 + 230 * float(um[0])), dt.datetime.combine(d, dt.time(23, 59)))
            for ln in lines:
                ln[4] = "cancelled_other"
            self.emit_items(o, d)
            self.cancel_order(o, d, cts, reason)
            return
        self.allocate(o, d, rng, float(um[1]))

    def emit_items(self, o: dict, d: dt.date) -> None:
        oid = o["rec"]["order_id"]
        mf = self.day_mf
        for i, (s, q, price, disc, st) in enumerate(o["lines"]):
            key = f"{oid}|{i + 1}"
            sku = str(self.cat.sku[s])
            if self.hu("order_items", key, "sku_format") < self.defects["sku_format"]["rate"]:
                v = self.hu("order_items", key, "sku_variant")
                sku = sku.lower() if v < 0.4 else (f" {sku} " if v < 0.7 else f"{sku.lower()}  ")
                mf.append(("order_items", key, "sku_format", "sku"))
            qq = q
            if self.hu("order_items", key, "non_positive_qty") < self.defects["non_positive_qty"]["rate"]:
                qq = 0 if self.hu("order_items", key, "npq_variant") < 0.5 else -q
                mf.append(("order_items", key, "non_positive_qty", "qty"))
            self.w.add("order_items", {"order_id": oid, "item_no": i + 1, "sku": sku, "qty": qq,
                                       "unit_price_vnd": price, "discount_vnd": disc, "item_status": st}, d)

    def cancel_order(self, o: dict, d: dt.date, cts: dt.datetime, reason: str) -> None:
        r = o["rec"]
        r["order_status"], r["cancel_reason"], r["updated_at"] = "cancelled", reason, cts
        p = o["pay"]
        p["payment_status"] = "failed" if (reason == "payment_failed" or o["cod"]) else "refunded"
        p["updated_at"] = cts
        self.touched["orders"].add(r["order_id"])
        self.complete_customer(o, d, outcome="cancelled")

    def allocate(self, o: dict, d: dt.date, rng: np.random.Generator, u_cross: float) -> None:
        inv = self.S["inv"]
        avail = inv["on_hand"] - inv["reserved"]
        wi = o["wh"]
        for ln in o["lines"]:
            self.demand_today[wi, ln[0]] += ln[1]
        short = [ln for ln in o["lines"] if avail[wi, ln[0]] < ln[1]]
        if short and u_cross < float(self.cfg["last_mile"]["cross_warehouse_fulfillment"]["prob_ship_from_other_wh"]):
            for wj in np.argsort(self.refs.dist_km[:, o["prov"]]):
                wj = int(wj)
                if wj == wi or not self.wh_open(wj, d):
                    continue
                if all(avail[wj, ln[0]] >= ln[1] for ln in o["lines"]):
                    o["ship_wh"], o["cross"] = wj, True
                    for ln in o["lines"]:
                        inv["reserved"][wj, ln[0]] += ln[1]
                    self.emit_items(o, d)
                    self.release(o, d, self.release_ts(o["ots"], d))
                    return
        o["ship_wh"], o["cross"] = wi, False
        p_cancel = float(self.cfg["inventory"]["stockout_item_cancel_prob"])
        bo = []
        for i, ln in enumerate(o["lines"]):
            if avail[wi, ln[0]] >= ln[1]:
                inv["reserved"][wi, ln[0]] += ln[1]
                avail[wi, ln[0]] -= ln[1]
            elif rng.random() < p_cancel:
                ln[4] = "cancelled_stockout"
            else:
                ln[4] = "backordered"
                inv["backorder"][wi, ln[0]] += ln[1]
                bo.append(i)
        self.emit_items(o, d)
        live = [ln for ln in o["lines"] if ln[4] != "cancelled_stockout"]
        if not live:
            self.cancel_order(o, d, o["ots"] + dt.timedelta(minutes=5), "stockout")
            return
        if bo:
            self.S["held"][o["rec"]["order_id"]] = {"since": d.toordinal(), "bo": bo}
            return
        self.release(o, d, self.release_ts(o["ots"], d))

    def release_ts(self, ots: dt.datetime, d: dt.date) -> dt.datetime:
        if ots.date() == d and ots.hour < CUTOFF_HOUR:
            return ots
        nxt = d + DAY if ots.date() == d else d
        return dt.datetime.combine(nxt, dt.time(7, 0))

    def process_held(self, d: dt.date) -> None:
        inv = self.S["inv"]
        wait = int(self.cfg["inventory"]["backorder_max_wait_days"])
        rng = self.rng(d, 6)
        for oid in list(self.S["held"]):
            h = self.S["held"][oid]
            o = self.S["orders"][oid]
            wi = o["wh"]
            remaining = []
            for i in h["bo"]:
                ln = o["lines"][i]
                if inv["on_hand"][wi, ln[0]] - inv["reserved"][wi, ln[0]] >= ln[1]:
                    inv["reserved"][wi, ln[0]] += ln[1]
                    inv["backorder"][wi, ln[0]] -= ln[1]
                    ln[4] = "fulfilled"
                else:
                    remaining.append(i)
            h["bo"] = remaining
            expired = d.toordinal() - h["since"] > wait
            if remaining and expired:
                for i in remaining:
                    ln = o["lines"][i]
                    inv["backorder"][wi, ln[0]] -= ln[1]
                    ln[4] = "cancelled_stockout"
                remaining = []
                if not any(ln[4] == "fulfilled" for ln in o["lines"]):
                    del self.S["held"][oid]
                    self.cancel_order(o, d, dt.datetime.combine(d, dt.time(8, 0)), "stockout")
                    continue
            if not remaining:
                del self.S["held"][oid]
                rts = dt.datetime.combine(d, dt.time(7, 0)) + dt.timedelta(minutes=float(rng.uniform(0, 90)))
                self.release(o, d, rts)

    # ================================================================== warehouse & last-mile
    def carrier_cap(self, wi: int, c: str, hd: dt.date) -> float:
        base, g, surge = self.refs.capacity[(E.WAREHOUSES[wi], c)]
        t = (hd - dt.date(2022, 1, 1)).days / 365.0
        info = day_info(hd, self.mult_key)
        m = surge if info.campaign_code and info.campaign_mult > 1.5 else 1.0
        return base * (1 + g) ** t * m

    def release(self, o: dict, d: dt.date, rts: dt.datetime) -> None:
        rng = self.rng(d, 2)
        oid = o["rec"]["order_id"]
        pid = "PC" + oid[2:]
        wi = o["ship_wh"]
        zone = self.zone_of(wi, o["prov"], o["dist"])
        svc = o["svc"]
        if svc == 2 and zone != 0:
            svc = 1
        lines = [ln for ln in o["lines"] if ln[4] == "fulfilled"]
        # --- trong kho
        evs = [("ORDER_RELEASED", rts)]
        t = rts + dt.timedelta(minutes=float(rng.uniform(5, 90)))
        evs.append(("PICK_STARTED", t))
        t = t + dt.timedelta(minutes=float(max(5.0, rng.normal(25, 10))))
        evs.append(("PICKED", t))
        if rng.random() < float(self.cfg["last_mile"]["warehouse_process"]["repick_prob"]):
            t = t + dt.timedelta(minutes=float(rng.uniform(5, 20)))
            evs.append(("PICK_STARTED", t))
            t = t + dt.timedelta(minutes=float(max(5.0, rng.normal(25, 10))))
            evs.append(("PICKED", t))
        load = self.load_today.get(wi, 0) / self.refs.wh_capacity[wi] if rts.date() == d else 0.0
        pack_h = max(0.5, rng.normal(6, 3)) + 10.0 * max(0.0, load - 1.0)
        packed = max(rts + dt.timedelta(hours=float(pack_h)), t + 10 * MIN)
        evs.append(("PACKED", packed))
        ho = packed + dt.timedelta(hours=float(rng.uniform(0.3, 2.0)))
        if ho.hour >= 22:
            ho = dt.datetime.combine(ho.date() + DAY, dt.time(6)) + dt.timedelta(minutes=float(rng.uniform(0, 60)))
        elif ho.hour < 6:
            ho = dt.datetime.combine(ho.date(), dt.time(6)) + dt.timedelta(minutes=float(rng.uniform(0, 60)))
        hinfo = day_info(ho.date(), self.mult_key)
        while hinfo.is_holiday and hinfo.is_tet_off:
            ho = dt.datetime.combine(ho.date() + DAY, dt.time(8)) + dt.timedelta(minutes=float(rng.uniform(0, 120)))
            hinfo = day_info(ho.date(), self.mult_key)
        # --- chọn hãng + công suất
        cands = self.refs.carriers_by_service[E.SERVICES[svc]]
        w = np.array([self.cmix[c] for c in cands], float)
        first = cands[int(rng.choice(len(cands), p=w / w.sum()))]
        order = [first] + [c for c in sorted(cands, key=lambda c: -self.cmix[c]) if c != first]
        carrier = None
        for _ in range(2):
            for c in order:
                key = (ho.date().toordinal(), wi, c)
                if self.S["cap_used"].get(key, 0) < self.carrier_cap(wi, c, ho.date()):
                    carrier = c
                    self.S["cap_used"][key] = self.S["cap_used"].get(key, 0) + 1
                    break
            if carrier:
                break
            ho = ho + DAY
        carrier = carrier or first
        evs.append(("HANDED_OVER", ho))
        # --- kế hoạch giao chặng cuối
        h0 = float(self.base_hours[E.SERVICES[svc]][E.ZONES[zone]]) * float(self.speed[carrier]) * \
            float(np.exp(rng.normal(0, 0.25)))
        hub = zone >= 2
        extra = 0.0
        tail = []
        if hub:
            tail.append(("ARRIVED_HUB", ho + dt.timedelta(hours=0.45 * h0), str(self.refs.prov_codes[o["prov"]])))
        if rng.random() < float(self.cfg["last_mile"]["hub_process"]["misroute_prob"]):
            wrong = str(self.refs.prov_codes[int(rng.integers(34))])
            tail.append(("MISROUTED", ho + dt.timedelta(hours=0.55 * h0), wrong))
            extra += float(rng.uniform(18, 30))
        p_addr = self.cfg["last_mile"]["hub_process"]["address_correction_prob"]["cod" if o["cod"] else "prepaid"]
        if rng.random() < float(p_addr):
            tail.append(("ADDRESS_CORRECTED", ho + dt.timedelta(hours=0.65 * h0 + extra),
                         str(self.refs.prov_codes[o["prov"]])))
            extra += 12.0
        ts0 = ho + dt.timedelta(hours=h0 + extra)
        if ts0.hour < 8:
            ts0 = dt.datetime.combine(ts0.date(), dt.time(8)) + dt.timedelta(minutes=float(rng.uniform(0, 180)))
        elif ts0.hour >= 21:
            ts0 = dt.datetime.combine(ts0.date() + DAY, dt.time(8)) + dt.timedelta(minutes=float(rng.uniform(0, 180)))
        weight = sum(self.cat.weight[ln[0]] * ln[1] for ln in lines) + 0.1
        zname = E.ZONES[zone]
        ship_cost = E.shipping_cost(self.refs, carrier, E.SERVICES[svc], zname, weight)
        prec = {
            "parcel_id": pid, "order_id": oid, "carrier_code": carrier, "service_level": E.SERVICES[svc],
            "warehouse_id": E.WAREHOUSES[wi], "is_cross_warehouse": bool(o["cross"]),
            "dest_province_raw": self.province_raw("parcels", pid, o["prov"], o["mf"], "dest_province_raw"),
            "zone": zname, "distance_km": round(float(self.refs.dist_km[wi, o["prov"]]), 1),
            "weight_kg": round(float(weight), 2), "cod_amount_vnd": o["rec"]["total_vnd"] if o["cod"] else 0,
            "shipping_cost_vnd": ship_cost, "packed_ts_raw": None, "handover_ts_raw": None,
            "first_attempt_ts_raw": None, "delivered_ts_raw": None, "attempts": 0, "parcel_status": "created",
            "fail_reason": None, "is_damaged": False, "updated_at": rts,
        }
        if self.hu("parcels", pid, "missing_weight") < self.defects["missing_weight"]["rate"]:
            prec["weight_kg"] = None
            o["mf"].append(("parcels", pid, "missing_weight", "weight_kg"))
        if self.hu("parcels", pid, "missing_carrier") < self.defects["missing_carrier"]["rate"]:
            prec["carrier_code"] = None
            o["mf"].append(("parcels", pid, "missing_carrier", "carrier_code"))
        o["parcel"] = prec
        o["pid"] = pid
        o["carrier"] = carrier
        o["ts0"] = ts0
        o["ho"] = ho
        o["zone_ship"] = zone
        o["events"] = []
        res_wh = "WH_WAVE_AM" if rts.hour < 12 else "WH_WAVE_PM"
        for et, ts in evs:
            self.parcel_event(o, et, ts, E.WAREHOUSES[wi], carrier if et == "HANDED_OVER" else res_wh)
        for et, ts, hubc in tail:
            self.parcel_event(o, et, ts, hubc, carrier)
        # trạng thái theo ngày
        self.upd(o, "parcel", rts, {"parcel_status": "created"})
        self.upd(o, "parcel", packed, {"packed_ts_raw": ts_raw(packed)})
        self.upd(o, "order", packed, {"order_status": "packed"})
        self.upd(o, "parcel", ho, {"handover_ts_raw": ts_raw(ho), "parcel_status": "in_transit"})
        self.upd(o, "order", ho, {"order_status": "shipped"})
        self.sched(ho.date(), "ship_units", oid, wi, [(ln[0], ln[1]) for ln in lines])
        o["np"] += 1
        o["attempt"] = 1
        self.sched_ofd(o, ts0, rng)

    def sched_ofd(self, o: dict, ts0: dt.datetime, rng: np.random.Generator) -> None:
        last = o["events"][-1][1] if o["events"] else ts0 - H
        ofd = max(ts0 - dt.timedelta(hours=float(rng.uniform(0.5, 3.0))),
                  dt.datetime.combine(ts0.date(), dt.time(6)), last + MIN)
        ofd = min(ofd, ts0 - MIN) if ofd >= ts0 else ofd
        o["ts0"] = ts0
        o["ofd_ts"] = ofd
        self.sched(ofd.date(), "ofd", o["rec"]["order_id"])
        o["np"] += 1

    def parcel_event(self, o: dict, et: str, ts: dt.datetime, hub: str | None, resource: str | None) -> None:
        seq = len(o["events"]) + 1
        eid = f"{o['pid']}-{seq:02d}"
        prev = o["events"][-1][1] if o["events"] else None
        o["events"].append((et, ts))
        self.emit_event("parcel_events", eid, {"event_id": eid, "parcel_id": o["pid"], "event_type": et,
                                               "hub_code": hub, "resource": resource}, ts, prev,
                        ooo_ok=et in ("ARRIVED_HUB", "OUT_FOR_DELIVERY"), offset=420)

    def emit_event(self, table: str, eid: str, row: dict, ts: dt.datetime, prev: dt.datetime | None,
                   ooo_ok: bool, offset: int, loc_key: str = "") -> None:
        mf = []
        raw = ts_raw(ts, offset)
        if ooo_ok and prev is not None and table == "parcel_events" and \
                self.hu(table, eid, "out_of_order") < self.defects["out_of_order_event"]["rate"] * 6:
            shifted = prev - dt.timedelta(hours=1 + 5 * self.hu(table, eid, "ooo_h"))
            raw = ts_raw(shifted, offset)
            mf.append((table, eid, "out_of_order_event", "event_ts_raw"))
        if not mf and self.hu(table, eid, "missing_tz") < self.defects["timestamp_missing_tz"]["rate"]:
            base = dt.datetime.fromisoformat(raw)
            raw = (base.astimezone(dt.UTC).replace(tzinfo=None)).strftime("%Y-%m-%dT%H:%M:%S")
            mf.append((table, eid, "timestamp_missing_tz", "event_ts_raw"))
        dup = self.hu(table, eid, "duplicate") < self.defects["duplicate_record"]["rate"]
        if dup:
            mf.append((table, eid, "duplicate_record", None))
        lag = 0
        if self.hu(table, eid, "late") < 0.03:
            lag = 1 + int(self.hu(table, eid, "late_d") * 2)
        local_date = (dt.datetime.fromisoformat(ts_raw(ts, offset)).astimezone(
            dt.timezone(dt.timedelta(minutes=420))).date())
        pub = max(local_date, ts.date()) + dt.timedelta(days=lag)
        row = dict(row)
        row["event_ts_raw"] = raw
        row["published_date"] = pub
        self.sched(pub, "emit_ev", table, row, dup, mf)

    def act_emit_ev(self, d: dt.date, table: str, row: dict, dup: bool, mf: list) -> None:
        b = self.batch(d)
        self.w.add(table, dict(row), b)
        if dup:
            self.w.add(table, dict(row), b)
        self.manifest(mf, b)
        self.stats[table] += 1 + int(dup)

    def upd(self, o: dict, what: str, ts: dt.datetime, fields: dict) -> None:
        self.sched(ts.date(), "upd", o["rec"]["order_id"], what, ts, fields)
        o["np"] += 1

    def act_upd(self, d: dt.date, oid: str, what: str, ts: dt.datetime, fields: dict) -> None:
        o = self.S["orders"][oid]
        o["np"] -= 1
        rec = o["rec"] if what == "order" else (o["parcel"] if what == "parcel" else o["pay"])
        rec.update(fields)
        rec["updated_at"] = max(rec["updated_at"], ts)
        self.touched["orders"].add(oid)
        if what == "parcel":
            o["parcel_touched"] = True

    def act_ship_units(self, d: dt.date, oid: str, wi: int, lines: list) -> None:
        inv = self.S["inv"]
        for s, q in lines:
            inv["on_hand"][wi, s] -= q
            inv["reserved"][wi, s] -= q
            self.shipped_today[wi, s] += q
            self.S["last_act"][wi, s] = d.toordinal()
        o = self.S["orders"][oid]
        o["np"] -= 1

    def act_ofd(self, d: dt.date, oid: str) -> None:
        o = self.S["orders"][oid]
        o["np"] -= 1
        rng = self.rng(d, 3)
        k = o["attempt"]
        rain = float(self.macro.rain_mm(d, np.array([self.refs.prov_codes[o["prov"]]]))[0])
        self.parcel_event(o, "OUT_FOR_DELIVERY", o["ofd_ts"], str(self.refs.prov_codes[o["prov"]]), o["carrier"])
        delay = float(self.cfg["ground_truth"]["rain_lastmile_delay_hours_per_10mm"]["value"]) * min(rain, 80.0) / 10.0 \
            if k == 1 else 0.0
        att = o["ts0"] + dt.timedelta(hours=delay)
        fp = self.cfg["last_mile"]["failed_attempt_prob"]
        p = float(fp["cod"] if o["cod"] else fp["prepaid"]) + (float(fp["rain_gt_30mm_extra"]) if rain > 30 else 0.0)
        fail = rng.random() < p
        reason = None
        if fail:
            if rain > 30 and rng.random() < 0.5:
                reason = "weather"
            else:
                reason = str(rng.choice(["customer_unreachable", "refused", "wrong_address"], p=[0.6, 0.25, 0.15]))
        self.sched(att.date(), "resolve", oid, k, att, fail, reason)
        o["np"] += 1

    def act_resolve(self, d: dt.date, oid: str, k: int, att: dt.datetime, fail: bool, reason: str | None) -> None:
        o = self.S["orders"][oid]
        o["np"] -= 1
        rng = self.rng(d, 4)
        pf = {"attempts": k}
        if k == 1:
            pf["first_attempt_ts_raw"] = ts_raw(att)
        if not fail:
            self.parcel_event(o, "DELIVERED", att, str(self.refs.prov_codes[o["prov"]]), o["carrier"])
            damaged = rng.random() < (self.p_damage[1] if any(self.cat.fragile[ln[0]] for ln in o["lines"])
                                      else self.p_damage[0])
            pf.update({"delivered_ts_raw": ts_raw(att), "parcel_status": "delivered", "is_damaged": bool(damaged),
                       "fail_reason": None})
            self.act_upd_now(o, "parcel", att, pf)
            self.act_upd_now(o, "order", att, {"order_status": "delivered"})
            if o["cod"]:
                self.act_upd_now(o, "pay", att, {"payment_status": "cod_collected"})
            late = att.date() > o["promised"]
            self.after_delivery(o, d, att, late, damaged, rng)
            self.complete_customer(o, d, outcome="delivered", late=late, damaged=damaged)
            return
        self.parcel_event(o, "DELIVERY_ATTEMPT_FAILED", att, str(self.refs.prov_codes[o["prov"]]), o["carrier"])
        pf.update({"parcel_status": "failed", "fail_reason": reason})
        self.act_upd_now(o, "parcel", att, pf)
        if k < int(self.cfg["last_mile"]["max_attempts"]):
            o["attempt"] = k + 1
            nxt = att + dt.timedelta(hours=24)
            if nxt.hour >= 21:
                nxt = dt.datetime.combine(nxt.date() + DAY, dt.time(9))
            self.sched_ofd(o, nxt, rng)
            return
        rts_ts = att + dt.timedelta(hours=float(rng.uniform(1, 4)))
        self.parcel_event(o, "RETURN_TO_SENDER", rts_ts, o["parcel"]["warehouse_id"], o["carrier"])
        self.upd(o, "parcel", rts_ts, {"parcel_status": "returned_to_sender"})
        self.upd(o, "order", rts_ts, {"order_status": "failed_delivery"})
        self.upd(o, "pay", rts_ts, {"payment_status": "cod_failed" if o["cod"] else "refunded"})
        self.sched(rts_ts.date(), "complete_rts", oid)
        o["np"] += 1

    def act_complete_rts(self, d: dt.date, oid: str) -> None:
        o = self.S["orders"][oid]
        o["np"] -= 1
        self.complete_customer(o, d, outcome="rts")

    def act_upd_now(self, o: dict, what: str, ts: dt.datetime, fields: dict) -> None:
        if ts.date() <= self.cur:
            rec = o["rec"] if what == "order" else (o["parcel"] if what == "parcel" else o["pay"])
            rec.update(fields)
            rec["updated_at"] = max(rec["updated_at"], ts)
            self.touched["orders"].add(o["rec"]["order_id"])
            if what == "parcel":
                o["parcel_touched"] = True
        else:
            self.upd(o, what, ts, fields)

    def complete_customer(self, o: dict, d: dt.date, outcome: str, late: bool = False, damaged: bool = False) -> None:
        """Vòng đời khách: khi đơn kết thúc, khách 'rời bỏ' với xác suất theo trải nghiệm (sự thật ẩn)."""
        C = self.S["cust"]
        ci = o["ci"]
        C["open"][ci] = max(0, C["open"][ci] - 1)
        o["done"] = True
        if outcome == "cancelled":  # đơn hủy không phải một lần mua -> không áp xác suất rời bỏ
            return
        lc = self.cfg["customer_lifecycle"]
        p = float(lc["dropout_after_purchase"]["base"])
        if o["first"] and (late or outcome == "rts"):
            p = float(lc["dropout_after_first_order_late"])
        if damaged:
            p = float(lc["dropout_after_damaged"])
        if C["member"][ci]:
            p *= 0.8
        if self.hu("lifecycle", o["rec"]["order_id"], "dropout") < p:
            C["alive"][ci] = False
        o["done"] = True

    def after_delivery(self, o: dict, d: dt.date, att: dt.datetime, late: bool, damaged: bool,
                       rng: np.random.Generator) -> None:
        cx = self.cfg["customer_experience"]
        oid = o["rec"]["order_id"]
        ddate = att.date()
        if rng.random() < float(cx["review_prob"]["late" if late else "on_time"]):
            dist = cx["rating_distribution"]["damaged" if damaged else ("late" if late else "on_time")]
            rating = int(rng.choice(5, p=np.array(dist) / sum(dist))) + 1
            tags = []
            if late:
                tags.append("late")
            if damaged:
                tags.append("damaged")
            if not late and (att - o["ots"]).total_seconds() < 0.6 * (o["pdays"] + 0.5) * 86400:
                tags.append("fast")
            if rng.random() < (0.25 if rating >= 4 else 0.05):
                tags.append("good_packaging")
            if rating <= 2 and rng.random() < 0.3:
                tags.append("poor_support")
            rid = f"RV{self.new_id('review'):08d}"
            rdate = ddate + dt.timedelta(days=int(rng.choice(8, p=[0.3, 0.25, 0.15, 0.1, 0.08, 0.05, 0.04, 0.03])))
            self.sched(rdate, "review", {"review_id": rid, "order_id": oid, "customer_id": o["rec"]["customer_id"],
                                         "rating": rating, "review_date": rdate, "review_tags": ";".join(tags) or None})
        lines = [ln for ln in o["lines"] if ln[4] == "fulfilled"]
        base = max(float(self.cat.return_rate[ln[0]]) for ln in lines)
        pr = min(0.95, base + (float(cx["return_prob_extra"]["late"]) if late else 0.0)
                 + (float(cx["return_prob_extra"]["damaged"]) if damaged else 0.0))
        if rng.random() < pr:
            ln = max(lines, key=lambda x: x[1] * x[2] - x[3])
            if damaged:
                reason = "damaged"
            elif late and rng.random() < float(cx["return_prob_extra"]["late"]) / pr:
                reason = "late_delivery"
            else:
                mix = cx["return_reason_mix_normal"]
                reason = str(rng.choice(list(mix), p=np.array(list(mix.values())) / sum(mix.values())))
            rid = f"RT{self.new_id('return'):08d}"
            req = ddate + dt.timedelta(days=int(rng.integers(1, 8)))
            recv = req + dt.timedelta(days=int(rng.integers(2, 7)))
            rejected = rng.random() < 0.05
            row = {"return_id": rid, "order_id": oid, "sku": str(self.cat.sku[ln[0]]), "qty": int(ln[1]),
                   "return_reason": reason, "requested_date": req, "received_date": None, "refund_vnd": 0,
                   "return_status": "requested"}
            refund = 0 if rejected else int(ln[1] * ln[2] - ln[3])
            self.sched(req, "return_req", oid, row)
            self.sched(recv, "return_recv", oid, row, recv, refund, rejected, o["ship_wh"], ln[0], ln[1])
            o["np"] += 2

    def act_review(self, d: dt.date, row: dict) -> None:
        self.w.add("reviews", row, d)

    def act_return_req(self, d: dt.date, oid: str, row: dict) -> None:
        o = self.S["orders"][oid]
        o["np"] -= 1
        self.w.add("returns", dict(row), d)
        ts = dt.datetime.combine(d, dt.time(10))
        self.act_upd_now(o, "order", ts, {"order_status": "returned"})

    def act_return_recv(self, d, oid, row, recv, refund, rejected, wi, sku, qty) -> None:
        o = self.S["orders"][oid]
        o["np"] -= 1
        r = dict(row)
        r.update({"received_date": recv, "refund_vnd": refund, "return_status": "rejected" if rejected else "refunded"})
        self.w.add("returns", r, d)
        if not rejected:
            ts = dt.datetime.combine(d, dt.time(15))
            self.act_upd_now(o, "pay", ts, {"payment_status": "refunded"})
            if r["return_reason"] != "damaged":
                self.S["inv"]["on_hand"][wi, sku] += qty
                self.received_today[wi, sku] += qty  # hàng trả về nhập lại kho tính là nhận

    # ================================================================== replenishment & inbound
    def replenish(self, d: dt.date) -> None:
        inv = self.S["inv"]
        ib = self.cfg["inbound"]
        wd = d.weekday()
        for s in range(len(self.sup_ids)):
            if s % 7 != wd:
                continue
            dom = self.sup_country[s] == "VN"
            safety = float(ib["safety_days"]["domestic" if dom else "ocean"])
            cycle = float(ib["order_cycle_days"]["domestic" if dom else "ocean"])
            skus = self.sup_skus[s]
            skus = skus[self.cat.launch[skus] <= d.toordinal() + 60]
            if len(skus) == 0:
                continue
            for wi in range(3):
                if not self.wh_open(wi, d):
                    continue
                f = np.maximum(self.S["ewma"][wi, skus], 0.02)
                lead = self.S["lead_plan"][s, wi]
                s_pt = f * (lead + safety)
                big_s = s_pt + cycle * f
                pos = inv["on_hand"][wi, skus] - inv["reserved"][wi, skus] + inv["inbound_open"][wi, skus] \
                    - inv["backorder"][wi, skus]
                need = pos <= s_pt
                if not need.any():
                    continue
                qty = np.ceil(big_s - pos).astype(int)
                lines = [(int(k), int(q)) for k, q, nd in zip(skus, qty, need, strict=False) if nd and q > 0]
                if lines:
                    self.create_po(s, wi, d, lines, batch=d)

    def create_po(self, s: int, wi: int, d: dt.date, lines: list, batch: dt.date) -> None:
        rng = self.rng(d, 7 + s)
        inv = self.S["inv"]
        po_id = f"PO{self.new_id('po'):08d}"
        dom = self.sup_country[s] == "VN"
        prod = int(self.sup_prod[s])
        req = d + dt.timedelta(days=prod)
        ready = req if rng.random() < self.sup_ontime[s] else req + dt.timedelta(days=int(rng.integers(2, 11)))
        cur = "VND" if dom else "USD"
        unit = [float(self.cat.cost_usd[k]) * (FX if dom else 1.0) for k, _ in lines]
        total = float(sum(u * q for u, (_, q) in zip(unit, lines, strict=False)))
        ts = dt.datetime.combine(d, dt.time(17, 30))
        rec = {"po_id": po_id, "supplier_id": str(self.sup_ids[s]), "warehouse_id": E.WAREHOUSES[wi], "po_date": d,
               "requested_ready_date": req, "actual_ready_date": None, "po_status": "open", "currency": cur,
               "total_cost": round(total, 2), "updated_at": ts}
        pl = [{"po_id": po_id, "line_no": i + 1, "sku": str(self.cat.sku[k]), "qty_ordered": q, "qty_shipped": 0,
               "qty_received": None, "unit_cost": round(u, 4 if not dom else 0)} for i, ((k, q), u) in
              enumerate(zip(lines, unit, strict=False))]
        for k, q in lines:
            inv["inbound_open"][wi, k] += q
        self.S["pos"][po_id] = {"rec": rec, "lines": pl, "sku_idx": [k for k, _ in lines], "s": s, "wi": wi,
                                "np": 1}
        self.emit_changed("purchase_orders", self.S["pos"][po_id], rec, batch)
        for r in pl:
            self.w.add("po_lines", dict(r), batch)
        self.sched(ready, "po_ready", po_id)

    def ship_event(self, sh: dict, et: str, day: dt.date, loc: str, offset: int, rng: np.random.Generator) -> dt.datetime:
        prev = sh["last_ts"]
        local = dt.datetime.combine(day, dt.time(0)) + dt.timedelta(hours=float(rng.uniform(6, 20)))
        # chuẩn hóa về giờ VN để so thứ tự
        ts_vn = local - dt.timedelta(minutes=offset - 420)
        if prev is not None and ts_vn <= prev:
            ts_vn = prev + dt.timedelta(minutes=float(rng.uniform(20, 120)))
            local = ts_vn + dt.timedelta(minutes=offset - 420)
        sh["last_ts"] = ts_vn
        sh["seq"] += 1
        eid = f"{sh['rec']['shipment_id']}-{sh['seq']:02d}"
        self.emit_event("inbound_events", eid, {"event_id": eid, "shipment_id": sh["rec"]["shipment_id"],
                                                "event_type": et, "location_code": loc}, local, None, False, offset)
        return ts_vn

    def act_po_ready(self, d: dt.date, po_id: str) -> None:
        po = self.S["pos"][po_id]
        rng = self.rng(d, 100 + po["s"])
        s, wi = po["s"], po["wi"]
        po["rec"]["actual_ready_date"] = d
        po["rec"]["updated_at"] = dt.datetime.combine(d, dt.time(9))
        self.touched["pos"].add(po_id)
        sid = f"IB{self.new_id('ship'):08d}"
        lines = []
        for r in po["lines"]:
            q = r["qty_ordered"] if rng.random() > 0.01 else max(1, int(r["qty_ordered"] * 0.9))
            r["qty_shipped"] = q
            lines.append(q)
        country = self.sup_country[s]
        offset = E.COUNTRY_OFFSET_MIN[country]
        sh = {"po": po_id, "s": s, "wi": wi, "qty": lines, "seq": 0, "last_ts": None, "np": 0}
        if country == "VN":
            transit = max(1, int(round(rng.normal(3.0, 1.0))))
            value_vnd = po["rec"]["total_cost"]
            rec = {"shipment_id": sid, "po_id": po_id, "supplier_id": str(self.sup_ids[s]), "mode": "truck",
                   "lane_id": None, "ocean_carrier_code": None, "container_type": "TRUCK", "teu": 0.0,
                   "origin_port_code": None, "dest_port_code": None, "dest_warehouse_id": E.WAREHOUSES[wi],
                   "booking_date": d, "etd_planned": d, "atd": d, "eta_planned": None, "ata_port": None,
                   "discharge_date": None, "customs_release_date": None, "wh_arrival_date": None,
                   "freight_cost": round(0.06 * value_vnd, 0), "freight_currency": "VND", "surcharge_usd": 0.0,
                   "shipment_status": "in_transit", "updated_at": dt.datetime.combine(d, dt.time(10))}
            sh["rec"] = rec
            self.S["ships"][sid] = sh
            self.touched["ships"].add(sid)
            self.ship_event(sh, "BOOKED", d, str(self.sup_ids[s]), 420, rng)
            self.ship_event(sh, "DEPARTED", d, str(self.sup_ids[s]), 420, rng)
            arr = d + dt.timedelta(days=transit)
            self.sched(arr, "wh_arrival", sid)
            sh["np"] += 1
            po["rec"]["po_status"] = "shipped"
            return
        lane = self.lane_for(s, wi)
        lr = self.refs.lanes.loc[lane]
        vol_m3 = sum(self.cat.volume_cm3[k] * q for k, q in zip(po["sku_idx"], lines, strict=False)) / 1e6
        teu_need = vol_m3 / 28.0
        if teu_need < 0.6:
            ctype, teu = "LCL", round(max(teu_need, 0.02), 3)
        elif teu_need < 1.2:
            ctype, teu = "20GP", 1.0
        elif teu_need < 2.2:
            ctype, teu = "40GP", 2.0
        else:
            ctype, teu = "40HC", 2.0 * math.ceil(teu_need / 2.0)
        spw = int(lr.sailings_per_week)
        interval = max(1, round(7 / spw))
        off = int(lane[1:]) % interval
        etd = d + dt.timedelta(days=2)
        while (etd.toordinal() - off) % interval != 0:
            etd += DAY
        atd = etd + (dt.timedelta(days=int(rng.integers(1, 5))) if rng.random() < 0.12 else dt.timedelta(0))
        g = self.macro.gscpi_asof(d)
        div_b = bool(lr.is_redsea_exposed) and self.macro.is_diverted(d)
        fc = self.cfg["inbound"]["freight_cost"]
        gamma = float(self.cfg["ground_truth"]["gscpi_freight_cost_sensitivity"]["value"])
        cost = teu * float(lr.base_cost_usd_per_teu) * (float(fc["lcl_cost_factor"]) if ctype == "LCL" else 1.0) \
            * max(0.5, 1 + gamma * g) * (float(fc["diversion_cost_multiplier"]) if div_b else 1.0) \
            * float(np.exp(rng.normal(0, 0.08)))
        surcharge = float(fc["surcharge_usd_per_teu"]["peak_season_aug_oct"]) * teu if d.month in (8, 9, 10) else 0.0
        oc = self.cfg["inbound"]["ocean_carrier_mix"]
        carrier = str(rng.choice(list(oc), p=np.array(list(oc.values())) / sum(oc.values())))
        rec = {"shipment_id": sid, "po_id": po_id, "supplier_id": str(self.sup_ids[s]),
               "mode": "ocean_lcl" if ctype == "LCL" else "ocean_fcl", "lane_id": lane, "ocean_carrier_code": carrier,
               "container_type": ctype, "teu": float(teu), "origin_port_code": str(lr.origin_port_code),
               "dest_port_code": str(lr.dest_port_code), "dest_warehouse_id": E.WAREHOUSES[wi], "booking_date": d,
               "etd_planned": etd, "atd": None, "eta_planned": None, "ata_port": None, "discharge_date": None,
               "customs_release_date": None, "wh_arrival_date": None, "freight_cost": round(cost, 2),
               "freight_currency": "USD", "surcharge_usd": round(surcharge, 2), "shipment_status": "booked",
               "updated_at": dt.datetime.combine(d, dt.time(11))}
        mf = []
        if self.hu("inbound_shipments", sid, "currency_mismatch") < self.defects["currency_mismatch"]["rate"]:
            rec["freight_cost"] = round(rec["freight_cost"] * FX, 2)
            mf.append(("inbound_shipments", sid, "currency_mismatch", "freight_cost"))
        self.manifest(mf, self.batch(d))
        sh["rec"] = rec
        sh["lane"] = lane
        sh["offset"] = offset
        self.S["ships"][sid] = sh
        self.touched["ships"].add(sid)
        self.ship_event(sh, "BOOKED", d, str(lr.origin_port_code), offset, rng)
        self.sched(atd - DAY, "ship_gatein", sid)
        self.sched(atd, "ship_atd", sid)
        sh["np"] += 2

    def act_ship_gatein(self, d: dt.date, sid: str) -> None:
        sh = self.S["ships"][sid]
        sh["np"] -= 1
        self.ship_event(sh, "GATE_IN_ORIGIN", d, sh["rec"]["origin_port_code"], sh["offset"], self.rng(d, 200))

    BOOT_KINDS = BOOT_KINDS | {"ship_gatein"}

    def act_ship_atd(self, d: dt.date, sid: str) -> None:
        sh = self.S["ships"][sid]
        sh["np"] -= 1
        rng = self.rng(d, 300 + int(sid[2:]) % 1000)
        lr = self.refs.lanes.loc[sh["lane"]]
        div = bool(lr.is_redsea_exposed) and self.macro.is_diverted(d)
        zo = self.macro.z(str(lr.origin_port_code), d)
        tr = self.cfg["inbound"]["transit"]
        extra = float(self.cfg["ground_truth"]["redsea_diversion_extra_transit_days"]["value"])
        transit = float(lr.base_transit_days) + extra * div + float(tr["origin_congestion_beta_days"]) * max(0.0, zo) \
            + rng.normal(0, float(lr.transit_sd_days))
        transit = max(0.5 * float(lr.base_transit_days), transit)
        ata = d + dt.timedelta(days=int(round(transit)))
        rec = sh["rec"]
        rec.update({"atd": d, "eta_planned": d + dt.timedelta(days=int(lr.base_transit_days)),
                    "shipment_status": "in_transit", "updated_at": dt.datetime.combine(d, dt.time(12))})
        self.touched["ships"].add(sid)
        po = self.S["pos"][sh["po"]]
        po["rec"]["po_status"] = "shipped"
        po["rec"]["updated_at"] = dt.datetime.combine(d, dt.time(12))
        self.touched["pos"].add(sh["po"])
        self.ship_event(sh, "DEPARTED", d, rec["origin_port_code"], sh["offset"], rng)
        self.sched(ata, "ship_ata", sid)
        sh["np"] += 1

    def act_ship_ata(self, d: dt.date, sid: str) -> None:
        sh = self.S["ships"][sid]
        sh["np"] -= 1
        rng = self.rng(d, 400 + int(sid[2:]) % 1000)
        rec = sh["rec"]
        port = rec["dest_port_code"]
        dp = self.cfg["inbound"]["destination_port"]
        zd = self.macro.z(port, d)
        dwell = 1.5 + float(dp["dest_congestion_beta_days"]) * max(0.0, zd) + rng.gamma(2.0, 0.5)
        cu = dp["customs_days"]
        customs = max(0.3, rng.normal(float(cu["mean"]), float(cu["sd"])))
        if rng.random() < float(cu["inspection_prob"]):
            customs += float(cu["inspection_extra_days"])
        discharge = d + dt.timedelta(days=int(round(min(dwell, 1.0))))
        release = d + dt.timedelta(days=max(1, int(round(dwell + customs))))
        arrival = release + dt.timedelta(days=max(0, int(round(self.port_to_wh(port, sh["wi"])))))
        rec.update({"ata_port": d, "shipment_status": "at_port", "updated_at": dt.datetime.combine(d, dt.time(14))})
        self.touched["ships"].add(sid)
        self.ship_event(sh, "ARRIVED_DEST_PORT", d, port, 420, rng)
        sh["plan"] = (discharge, release, arrival)
        self.sched(discharge, "ship_milestone", sid, "DISCHARGED")
        self.sched(release, "ship_milestone", sid, "CUSTOMS_RELEASED")
        self.sched(arrival, "wh_arrival", sid)
        sh["np"] += 3

    def act_ship_milestone(self, d: dt.date, sid: str, et: str) -> None:
        sh = self.S["ships"][sid]
        sh["np"] -= 1
        rec = sh["rec"]
        if et == "DISCHARGED":
            rec.update({"discharge_date": d, "shipment_status": "customs"})
        else:
            rec.update({"customs_release_date": d})
        rec["updated_at"] = max(rec["updated_at"], dt.datetime.combine(d, dt.time(15)))
        self.touched["ships"].add(sid)
        self.ship_event(sh, et, d, rec["dest_port_code"], 420, self.rng(d, 500 + int(sid[2:]) % 1000))

    BOOT_KINDS = BOOT_KINDS | {"ship_milestone"}

    def act_wh_arrival(self, d: dt.date, sid: str) -> None:
        sh = self.S["ships"][sid]
        sh["np"] -= 1
        rng = self.rng(d, 600 + int(sid[2:]) % 1000)
        po = self.S["pos"][sh["po"]]
        wi = sh["wi"]
        inv = self.S["inv"]
        for k, r, q_ship in zip(po["sku_idx"], po["lines"], sh["qty"], strict=False):
            q_recv = q_ship if rng.random() > 0.02 else max(0, q_ship - int(rng.integers(1, max(2, q_ship // 10 + 2))))
            r["qty_received"] = q_recv
            inv["inbound_open"][wi, k] -= r["qty_ordered"]
            inv["on_hand"][wi, k] += q_recv
            if self.boot_batch is None:
                self.received_today[wi, k] += q_recv
            self.S["last_act"][wi, k] = d.toordinal()
        rec = sh["rec"]
        rec.update({"wh_arrival_date": d, "shipment_status": "delivered",
                    "updated_at": max(rec["updated_at"], dt.datetime.combine(d, dt.time(16)))})
        self.touched["ships"].add(sid)
        self.ship_event(sh, "DELIVERED_WH", d, E.WAREHOUSES[wi], 420, rng)
        po["rec"].update({"po_status": "received", "updated_at": dt.datetime.combine(d, dt.time(16, 30))})
        self.touched["pos"].add(sh["po"])
        b = self.batch(d)
        for r in po["lines"]:
            self.w.add("po_lines", dict(r), b)
        observed = (d - po["rec"]["po_date"]).days
        lp = self.S["lead_plan"]
        lp[sh["s"], wi] = 0.8 * lp[sh["s"], wi] + 0.2 * observed
        po["np"] -= 1

    # ================================================================== snapshots & CDC
    def inventory_snapshot(self, d: dt.date) -> None:
        inv = self.S["inv"]
        o = d.toordinal()
        self.S["ewma"] = self.S["ewma"] * (1 - 1 / 28.0) + self.demand_today / 28.0
        active = (self.S["last_act"] >= o - 90) | (inv["on_hand"] > 0) | (inv["inbound_open"] > 0) | \
                 (self.demand_today > 0)
        self.S["last_act"][self.demand_today > 0] = o
        for wi in range(3):
            if not self.wh_open(wi, d):
                continue
            for k in np.flatnonzero(active[wi]):
                self.w.add("inventory_daily", {
                    "snapshot_date": d, "warehouse_id": E.WAREHOUSES[wi], "sku": str(self.cat.sku[k]),
                    "on_hand_qty": int(inv["on_hand"][wi, k]), "reserved_qty": int(inv["reserved"][wi, k]),
                    "inbound_open_qty": int(inv["inbound_open"][wi, k]), "received_qty": int(self.received_today[wi, k]),
                    "shipped_qty": int(self.shipped_today[wi, k]), "backorder_qty": int(inv["backorder"][wi, k]),
                }, d)

    def emit_changed(self, table: str, holder: dict, rec: dict, d: dt.date) -> bool:
        """Ghi một phiên bản CDC chỉ khi nội dung bản ghi đổi so với lần ghi trước (tránh bản sao giả)."""
        sig = tuple(rec.values())
        k = "_sig_" + table
        if holder.get(k) == sig:
            return False
        holder[k] = sig
        self.w.add(table, dict(rec), d)
        return True

    def emit_cdc(self, d: dt.date) -> None:
        for oid in sorted(self.touched["orders"]):
            o = self.S["orders"][oid]
            rec = dict(o["rec"])
            self.emit_changed("orders", o, rec, d)
            if o.get("new"):
                if self.hu("orders", oid, "duplicate") < self.defects["duplicate_record"]["rate"]:
                    self.w.add("orders", dict(rec), d)
                    self.day_mf.append(("orders", oid, "duplicate_record", None))
                o["new"] = False
            self.emit_changed("payments", o, o["pay"], d)
            if o.pop("parcel_touched", False):
                self.emit_changed("parcels", o, o["parcel"], d)
                if o["mf"]:
                    self.day_mf.extend(o["mf"])
                    o["mf"] = []
        for sid in sorted(self.touched["ships"]):
            sh = self.S["ships"][sid]
            self.emit_changed("inbound_shipments", sh, sh["rec"], d)
        for pid in sorted(self.touched["pos"]):
            po = self.S["pos"][pid]
            self.emit_changed("purchase_orders", po, po["rec"], d)
        self.manifest(self.day_mf, d)
        self.day_mf = []
        # dọn thực thể đã kết thúc
        for oid in [k for k, o in self.S["orders"].items() if o["np"] <= 0 and o.get("done")
                    and k not in self.S["held"]]:
            del self.S["orders"][oid]
        for sid in [k for k, s in self.S["ships"].items() if s["np"] <= 0]:
            del self.S["ships"][sid]
        for pid in [k for k, p in self.S["pos"].items() if p["np"] <= 0]:
            del self.S["pos"][pid]

    # ================================================================== funnel
    def sessions(self, d: dt.date, info) -> None:
        if not self.day_orders:
            return
        rng = self.rng(d, 5)
        fn = self.cfg["funnel"]
        rates = fn["base_step_rates"]
        drop = float(self.cfg["ground_truth"]["stockout_view_cart_drop"]["value"])
        dm = fn["device_multiplier_cart"]
        avail = self.avail0
        launched = self.cat.launch <= d.toordinal()
        reg_wh = [1, 2 if self.wh_open(2, d) else 0, 0]
        n_cat = int(self.cat.cat_idx.max()) + 1
        so_share = np.zeros((3, n_cat))
        for r in range(3):
            so = (avail[reg_wh[r]] <= 0) & launched
            for c in range(n_cat):
                m = (self.cat.cat_idx == c) & launched
                w = self.cat.pop[m]
                so_share[r, c] = float((w * so[m]).sum() / w.sum()) if w.sum() > 0 else 0.0
        cells: dict[tuple, list[dict]] = defaultdict(list)
        for o in self.day_orders:
            c = int(self.cat.cat_idx[o["lines"][0][0]])
            r = int(self.refs.prov_region[o["prov"]])
            cells[(o["ch"], o["mobile"], c, r)].append(o)
        samp_rate = float(fn["sample_rate_sessions_sample"])
        C = self.S["cust"]
        for key in sorted(cells):
            ch, mobile, c, r = key
            os_ = cells[key]
            n = len(os_)
            br = rates[E.CHANNELS[ch]]
            s = so_share[r, c]
            fee = float(np.mean([o["fee"] for o in os_]))
            pdays = float(np.mean([o["pdays"] for o in os_]))
            p_view = float(br["view"])
            p_cart = float(br["cart"]) * float(dm["mobile" if mobile else "desktop"])
            p_cart_eff = p_cart * (1 - drop * s)
            p_chk = float(br["checkout"])
            p_buy = self.p_purchase(float(br["purchase"]), fee, pdays)
            chk = n + int(rng.negative_binomial(n, p_buy))
            cart = chk + int(rng.negative_binomial(chk, p_chk))
            views = cart + int(rng.negative_binomial(cart, p_cart_eff))
            sess = views + int(rng.negative_binomial(views, p_view))
            so_views = int(rng.binomial(views, s))
            self.w.add("sessions_daily_agg", {
                "session_date": d, "channel": E.CHANNELS[ch], "device": "mobile" if mobile else "desktop",
                "category": str(self.refs.categories.category.iloc[c]), "region": E.REGIONS[r], "sessions": sess,
                "product_views": views, "stockout_views": so_views, "add_to_cart": cart, "checkout_start": chk,
                "orders_placed": n, "avg_shipping_fee_shown_vnd": round(fee, 1),
                "avg_promised_days_shown": round(pdays, 3)}, d)
            # ---- mẫu 2% phiên chi tiết (mô phỏng xuôi theo đúng xác suất)
            k = int(rng.binomial(sess, samp_rate))
            if k == 0:
                continue
            pool = list(os_)
            rng.shuffle(pool)
            cand = np.flatnonzero((self.cat.cat_idx == c) & launched)
            wts = self.cat.pop[cand] / self.cat.pop[cand].sum()
            mins = rng.uniform(0, 1440, k)
            for i in range(k):
                ts = dt.datetime.combine(d, dt.time(0)) + dt.timedelta(minutes=float(mins[i]))
                sid = f"SS{self.new_id('session'):012d}"
                row = {"session_id": sid, "session_ts_raw": ts_raw(ts), "customer_id": None,
                       "channel": E.CHANNELS[ch], "device": "mobile" if mobile else "desktop", "region": E.REGIONS[r],
                       "category": str(self.refs.categories.category.iloc[c]), "viewed_sku": None,
                       "saw_stockout": None, "shipping_fee_shown_vnd": None, "promised_days_shown": None,
                       "reached_step": "session", "order_id": None}
                if rng.random() < 0.5 and len(C["lam"]):
                    row["customer_id"] = f"C{int(rng.integers(len(C['lam']))) + 1:07d}"
                if rng.random() < p_view:
                    sk = int(rng.choice(cand, p=wts))
                    so = bool(avail[reg_wh[r], sk] <= 0)
                    row.update({"viewed_sku": str(self.cat.sku[sk]), "saw_stockout": so, "reached_step": "product_view"})
                    if rng.random() < p_cart * ((1 - drop) if so else 1.0):
                        row["reached_step"] = "add_to_cart"
                        if rng.random() < p_chk:
                            ref = os_[int(rng.integers(n))]
                            f_shown, d_shown = int(ref["fee"]), int(ref["pdays"])
                            row.update({"reached_step": "checkout_start", "shipping_fee_shown_vnd": f_shown,
                                        "promised_days_shown": d_shown})
                            if rng.random() < self.p_purchase(float(br["purchase"]), f_shown, d_shown) and pool:
                                o = pool.pop()
                                row.update({"reached_step": "purchase", "order_id": o["rec"]["order_id"],
                                            "customer_id": o["rec"]["customer_id"]})
                self.w.add("sessions_sample", row, d)

    @staticmethod
    def p_purchase(base: float, fee: float, pdays: float) -> float:
        p = base * math.exp(-0.25 * fee / 30000.0) * (1 - 0.04 * max(0.0, pdays - 2))
        return float(min(0.98, max(0.05, p)))

    # ================================================================== run
    def step(self, d: dt.date) -> None:
        self._rngs = {}
        self.day_mf = []
        self.demand_today = np.zeros((3, self.n_sku))
        self.run_day(d)
