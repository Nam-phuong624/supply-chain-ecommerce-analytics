"""Tín hiệu vĩ mô THẬT dùng trong mô phỏng (đọc từ lake raw). Mọi tín hiệu đều nhân quả (chỉ dùng dữ liệu <= ngày xét).

- diversion regime: TB 14 ngày n_total BAB_EL_MANDEB / TB 2023-01-01..2023-10-31, hysteresis vào <0.60, ra >0.75
- z-score cảng: (portcalls 7d avg - mean 365d trước) / sd 365d trước
- GSCPI as-of: giá trị tháng M dùng được từ ngày 6 của tháng M+1
- mưa: precipitation_sum theo tỉnh/ngày (giờ địa phương)
"""
from __future__ import annotations

import datetime as dt
import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from logipulse.config import load_reference
from logipulse.io.lake import max_date, read_folder

log = logging.getLogger(__name__)


def ops_cutoff_date(macro_lake: Path) -> dt.date:
    """min(max date 4 cảng VN, max date chokepoint bắt buộc, max date thời tiết 34 tỉnh) - thực thể chậm nhất."""
    ports = load_reference("ports")
    vn = ports.loc[ports.country_iso3 == "VNM", "port_code"].tolist()
    chokes = load_reference("chokepoints").query("is_critical == 1")["chokepoint_code"].tolist()
    provs = load_reference("provinces")["province_code"].tolist()
    raw = Path(macro_lake) / "raw"
    dates = [
        max_date(raw / "portwatch_ports", vn, per_entity_min=True),
        max_date(raw / "portwatch_chokepoints", chokes, per_entity_min=True),
        max_date(raw / "weather", provs, per_entity_min=True),
    ]
    if any(d is None for d in dates):
        raise RuntimeError(f"Thiếu dữ liệu vĩ mô để xác định ops_cutoff_date: {dates} (chạy run.py ingest trước)")
    return min(dates)


@dataclass
class MacroSignals:
    diverted: pd.Series          # index date -> bool (chế độ đi vòng cho chuyến khởi hành ngày đó)
    redsea_ratio: pd.Series      # index date -> float
    port_z: pd.DataFrame         # index date, columns port_code -> z (NaN -> 0)
    gscpi_monthly: pd.Series     # index month_start (date) -> value
    rain: pd.DataFrame           # index date, columns province_code -> mm
    max_macro_date: dt.date

    def is_diverted(self, d: dt.date) -> bool:
        return bool(self.diverted.get(d, self.diverted.iloc[-1] if len(self.diverted) else False))

    def z(self, port: str, d: dt.date) -> float:
        if port not in self.port_z.columns:
            return 0.0
        s = self.port_z[port]
        v = s.get(pd.Timestamp(d), np.nan)
        if np.isnan(v):
            prior = s.loc[: pd.Timestamp(d)].dropna()
            v = prior.iloc[-1] if len(prior) else 0.0
        return float(v)

    def gscpi_asof(self, d: dt.date) -> float:
        # tháng M dùng được từ ngày 6 của tháng M+1
        avail_month = (pd.Timestamp(d) - pd.DateOffset(days=5)).to_period("M") - 1
        s = self.gscpi_monthly[self.gscpi_monthly.index <= avail_month.start_time.date()]
        return float(s.iloc[-1]) if len(s) else 0.0

    def rain_mm(self, d: dt.date, provinces: np.ndarray) -> np.ndarray:
        ts = pd.Timestamp(d)
        if ts not in self.rain.index:
            return np.zeros(len(provinces))
        row = self.rain.loc[ts]
        return np.nan_to_num(row.reindex(provinces).to_numpy(dtype=float), nan=0.0)


def _diversion_regime(ratio: pd.Series, enter: float, exit_: float) -> pd.Series:
    state = False
    out = []
    for v in ratio.to_numpy():
        if not np.isnan(v):
            if not state and v < enter:
                state = True
            elif state and v > exit_:
                state = False
        out.append(state)
    return pd.Series(out, index=ratio.index)


def load_signals(macro_lake: Path, enter: float = 0.60, exit_: float = 0.75) -> MacroSignals:
    raw = Path(macro_lake) / "raw"
    ck = read_folder(raw / "portwatch_chokepoints", ["entity_id", "date", "n_total"])
    bab = ck[ck.entity_id == "BAB_EL_MANDEB"].copy()
    bab["date"] = pd.to_datetime(bab["date"])
    bab = bab.set_index("date")["n_total"].astype(float).sort_index()
    bab = bab.asfreq("D")
    base = bab.loc["2023-01-01":"2023-10-31"].mean()
    ratio = bab.rolling(14, min_periods=7).mean() / base
    regime = _diversion_regime(ratio, enter, exit_)
    regime.index = regime.index.date
    ratio.index = ratio.index.date

    pp = read_folder(raw / "portwatch_ports", ["entity_id", "date", "portcalls"])
    pp["date"] = pd.to_datetime(pp["date"])
    wide = pp.pivot_table(index="date", columns="entity_id", values="portcalls").sort_index().asfreq("D")
    x7 = wide.rolling(7, min_periods=4).mean()
    prev = wide.shift(1)
    m365 = prev.rolling(365, min_periods=90).mean()
    s365 = prev.rolling(365, min_periods=90).std()
    z = ((x7 - m365) / s365.replace(0, np.nan)).clip(-6, 6)

    g = read_folder(raw / "gscpi", ["date", "gscpi"])
    g["date"] = pd.to_datetime(g["date"]).dt.date
    gs = g.set_index("date")["gscpi"].astype(float).sort_index()

    w = read_folder(raw / "weather", ["entity_id", "date", "precipitation_sum"])
    w["date"] = pd.to_datetime(w["date"])
    rain = w.pivot_table(index="date", columns="entity_id", values="precipitation_sum").sort_index()

    mx = min(wide.index.max(), pd.Timestamp(max(ratio.index)), rain.index.max()).date()
    return MacroSignals(regime, ratio, z, gs, rain, mx)
