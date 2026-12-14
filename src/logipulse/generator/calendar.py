"""Lịch vận hành: ngày đôi, Black Friday, trước Tết, nghỉ Tết, ngày lương, ngày lễ cố định."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from functools import lru_cache

import pandas as pd

from logipulse.config import load_reference


@dataclass(frozen=True)
class DayInfo:
    date: dt.date
    campaign_code: str | None       # chiến dịch có multiplier lớn nhất trong ngày
    campaign_mult: float            # SỰ THẬT ẨN - không xuất ra dữ liệu
    discount_pct: float             # giảm giá công bố của chiến dịch (0 nếu không)
    is_tet_off: bool                # thuộc cửa sổ TETOFF (tet-2 .. tet+4)
    tet_off_days_left: int          # số ngày TETOFF còn lại tính từ ngày này (0 nếu không trong cửa sổ)
    is_holiday: bool                # lễ cố định + tet-1..tet+3


@lru_cache(maxsize=1)
def _tet_dates() -> dict[int, dt.date]:
    df = load_reference("tet_dates")
    return {int(r.year): dt.date.fromisoformat(r.tet_date) for r in df.itertuples()}


def black_friday(year: int) -> dt.date:
    d = dt.date(year, 11, 1)
    first_thu = d + dt.timedelta(days=(3 - d.weekday()) % 7)
    return first_thu + dt.timedelta(days=21 + 1)


def _campaign_days(d: dt.date) -> list[str]:
    codes = []
    if d.month == d.day and d.month <= 12:
        codes.append(f"DD{d.month:02d}")
    if d == black_friday(d.year):
        codes.append("BLACKFRI")
    for y in (d.year, d.year + 1):
        tet = _tet_dates().get(y)
        if tet is None:
            continue
        off = (d - tet).days
        if -21 <= off <= -8:
            codes.append("PRETET")
        if -2 <= off <= 4:
            codes.append("TETOFF")
    if d.day in (15, 25):
        codes.append("PAYDAY")
    return codes


@lru_cache(maxsize=4096)
def day_info(d: dt.date, multipliers: tuple[tuple[str, float], ...]) -> DayInfo:
    mult = dict(multipliers)
    camps = load_reference("campaigns").set_index("campaign_code")
    codes = _campaign_days(d)
    code, m = None, 1.0
    if codes:
        code = max(codes, key=lambda c: (mult.get(c, 1.0), c))
        m = float(mult.get(code, 1.0))
    disc = float(camps.loc[code, "discount_pct"]) / 100.0 if code else 0.0
    tet_off, left, holiday = False, 0, False
    for y in (d.year, d.year + 1):
        tet = _tet_dates().get(y)
        if tet is None:
            continue
        off = (d - tet).days
        if -2 <= off <= 4:
            tet_off, left = True, 4 - off + 1
        if -1 <= off <= 3:
            holiday = True
    fixed = load_reference("fixed_holidays")
    if any((int(r.month), int(r.day)) == (d.month, d.day) for r in fixed.itertuples()):
        holiday = True
    return DayInfo(d, code, m, disc, tet_off, left, holiday)


def calendar_frame(start: dt.date, end: dt.date, multipliers: dict[str, float]) -> pd.DataFrame:
    """Bảng lịch (không gồm multiplier ẩn) - dùng cho kiểm thử/tham khảo."""
    key = tuple(sorted(multipliers.items()))
    rows = []
    d = start
    while d <= end:
        info = day_info(d, key)
        rows.append({"date": d, "campaign_code": info.campaign_code, "is_tet_off": info.is_tet_off,
                     "is_holiday": info.is_holiday})
        d += dt.timedelta(days=1)
    return pd.DataFrame(rows)
