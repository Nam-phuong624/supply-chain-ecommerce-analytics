"""Open-Meteo: archive API (lịch sử) + forecast API (past_days) để lấp vài ngày gần nhất archive chưa có.

Mỗi tỉnh (34) = 1 tọa độ tỉnh lỵ (provinces.csv). Ngày theo giờ địa phương (timezone Asia/Bangkok = UTC+7).
Chỉ lấy tới hôm qua (ngày hôm nay chưa trọn vẹn).
"""
from __future__ import annotations

import datetime as dt
import logging

import pandas as pd

from logipulse.config import load_reference, sources_config
from logipulse.ingest.http import SourceError, get_json

log = logging.getLogger(__name__)


def daily_to_frame(payload: dict, entity_id: str) -> pd.DataFrame:
    daily = payload.get("daily") or {}
    if not daily.get("time"):
        return pd.DataFrame()
    df = pd.DataFrame(daily)
    df = df.rename(columns={"time": "date"})
    df["date"] = pd.to_datetime(df["date"]).dt.date
    df["entity_id"] = entity_id
    df["latitude"] = payload.get("latitude")
    df["longitude"] = payload.get("longitude")
    return df


def _fetch_one(url: str, lat: float, lon: float, start: dt.date, end: dt.date, extra: dict | None = None) -> dict:
    cfg = sources_config()["weather"]
    params = {
        "latitude": lat, "longitude": lon, "daily": ",".join(cfg["daily_vars"]),
        "timezone": cfg.get("timezone", "Asia/Bangkok"),
    }
    if extra:
        params.update(extra)
    else:
        params.update({"start_date": start.isoformat(), "end_date": end.isoformat()})
    return get_json(url, params)


def fetch(start: dt.date, ingested_at: pd.Timestamp, today: dt.date | None = None) -> pd.DataFrame:
    cfg = sources_config()["weather"]
    today = today or dt.date.today()
    end = today - dt.timedelta(days=1)
    if start > end:
        return pd.DataFrame()
    provs = load_reference("provinces")
    frames = []
    for _, p in provs.iterrows():
        payload = _fetch_one(cfg["archive_endpoint"], p.lat, p.lon, start, end)
        df = daily_to_frame(payload, p.province_code)
        df["_source"] = cfg["archive_endpoint"]
        # archive có thể chưa có vài ngày cuối -> lấp từ forecast API (past_days)
        missing = df[df["precipitation_sum"].isna()]["date"].tolist() if not df.empty else []
        if (df.empty or missing) and (end - (min(missing) if missing else start)).days <= 90:
            past = max(1, (today - (min(missing) if missing else start)).days + 1)
            fc = daily_to_frame(_fetch_one(cfg["forecast_endpoint"], p.lat, p.lon, start, end,
                                           {"past_days": min(past, 92), "forecast_days": 1}), p.province_code)
            if not fc.empty:
                fc = fc[(fc["date"] >= start) & (fc["date"] <= end)]
                fc["_source"] = cfg["forecast_endpoint"]
                keep = df[df["precipitation_sum"].notna()] if not df.empty else df
                fc = fc[~fc["date"].isin(set(keep["date"]))] if not keep.empty else fc
                df = pd.concat([keep, fc], ignore_index=True)
        df = df[df["precipitation_sum"].notna()] if not df.empty else df
        frames.append(df)
    frames = [f for f in frames if not f.empty]
    if not frames:
        raise SourceError(f"weather: nguồn không trả dữ liệu cho tỉnh nào ({start} → {end})")
    out = pd.concat(frames, ignore_index=True)
    for c in cfg["daily_vars"]:
        out[c] = pd.to_numeric(out[c], errors="coerce").astype("float64")
    out["_ingested_at"] = ingested_at
    log.info("weather: %d dòng, %d tỉnh (%s → %s)", len(out), out.entity_id.nunique(), out.date.min(), out.date.max())
    return out.sort_values(["entity_id", "date"]).reset_index(drop=True)
