"""IMF PortWatch (ArcGIS FeatureServer): cảng (Daily_Ports_Data) và chokepoint (Daily_Chokepoints_Data).

- Phân trang bằng resultOffset (tối đa page_size bản ghi/lần), sắp theo ObjectId để ổn định.
- Ánh xạ portid -> mã nội bộ qua config/reference/portwatch_id_map.csv (tạo ở Phase 1 bằng name hint).
"""
from __future__ import annotations

import datetime as dt
import logging
import re

import pandas as pd

from logipulse.config import REF_DIR, load_reference, sources_config
from logipulse.ingest.http import SourceError, get_json

log = logging.getLogger(__name__)
ID_MAP_PATH = REF_DIR / "portwatch_id_map.csv"


def _endpoint(source: str) -> str:
    return sources_config()[source]["endpoint"]


def features_to_frame(features: list[dict]) -> pd.DataFrame:
    return pd.DataFrame([f.get("attributes", {}) for f in features])


def query_all(endpoint: str, where: str, page_size: int = 1000, out_fields: str = "*") -> pd.DataFrame:
    """Kéo toàn bộ bản ghi thỏa `where`, phân trang tới khi hết exceededTransferLimit."""
    frames: list[pd.DataFrame] = []
    offset = 0
    while True:
        params = {
            "where": where, "outFields": out_fields, "returnGeometry": "false", "f": "json",
            "orderByFields": "ObjectId", "resultOffset": offset, "resultRecordCount": page_size,
        }
        data = get_json(endpoint, params)
        feats = data.get("features", [])
        if feats:
            frames.append(features_to_frame(feats))
        offset += len(feats)
        if not feats or not data.get("exceededTransferLimit", len(feats) >= page_size):
            break
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def distinct_ids(endpoint: str, where: str = "1=1") -> pd.DataFrame:
    params = {"where": where, "outFields": "portid,portname", "returnDistinctValues": "true",
              "returnGeometry": "false", "f": "json"}
    return features_to_frame(get_json(endpoint, params).get("features", []))


def match_hint(hints: str, candidates: pd.DataFrame) -> tuple[str, str] | None:
    """Chọn (portid, portname) theo thứ tự hint: ưu tiên trùng tên chính xác, rồi chứa hint (tên ngắn nhất)."""
    for hint in [h.strip() for h in str(hints).split("|") if h.strip()]:
        exact = candidates[candidates["portname"].str.lower() == hint.lower()]
        if len(exact):
            r = exact.iloc[0]
            return str(r["portid"]), str(r["portname"])
        hit = candidates[candidates["portname"].str.contains(re.escape(hint), case=False, regex=True, na=False)]
        if len(hit):
            r = hit.assign(_l=hit["portname"].str.len()).sort_values(["_l", "portid"]).iloc[0]
            return str(r["portid"]), str(r["portname"])
    return None


def build_id_map() -> pd.DataFrame:
    """Tạo portwatch_id_map.csv từ name hint trong ports.csv / chokepoints.csv."""
    ports = load_reference("ports")
    chokes = load_reference("chokepoints")
    iso = "', '".join(sorted(ports["country_iso3"].unique()))
    cand_ports = distinct_ids(_endpoint("portwatch_ports"), f"ISO3 IN ('{iso}')")
    cand_chokes = distinct_ids(_endpoint("portwatch_chokepoints"))
    rows = []
    for _, p in ports.iterrows():
        m = match_hint(p["portwatch_name_hint"], cand_ports)
        if m is None:
            raise SourceError(f"Không tìm được portid cho {p['port_code']} (hint={p['portwatch_name_hint']})")
        rows.append(("port", p["port_code"], m[0], m[1]))
    for _, c in chokes.iterrows():
        m = match_hint(c["portwatch_name_hint"], cand_chokes)
        if m is None:
            raise SourceError(f"Không tìm được chokepoint {c['chokepoint_code']}")
        rows.append(("chokepoint", c["chokepoint_code"], m[0], m[1]))
    df = pd.DataFrame(rows, columns=["entity_type", "entity_code", "portwatch_id", "portwatch_name"])
    df.to_csv(ID_MAP_PATH, index=False, encoding="utf-8", lineterminator="\n")
    log.info("Đã ghi %s (%d thực thể)", ID_MAP_PATH.name, len(df))
    return df


def id_map() -> pd.DataFrame:
    if not ID_MAP_PATH.exists():
        return build_id_map()
    return pd.read_csv(ID_MAP_PATH, dtype=str)


def fetch(source: str, start: dt.date, ingested_at: pd.Timestamp) -> pd.DataFrame:
    """Kéo dữ liệu từ `start` cho mọi thực thể của nguồn, chuẩn hóa cột theo raw contract."""
    cfg = sources_config()[source]
    etype = "port" if source == "portwatch_ports" else "chokepoint"
    m = id_map()
    m = m[m.entity_type == etype]
    ids = "', '".join(m["portwatch_id"])
    where = f"portid IN ('{ids}') AND date >= DATE '{start.isoformat()}'"
    endpoint = cfg["endpoint"]
    raw = query_all(endpoint, where, page_size=int(cfg.get("page_size", 1000)))
    if raw.empty:
        log.warning("%s: không có bản ghi mới từ %s", source, start)
        return raw
    raw = raw.drop(columns=[c for c in ("ObjectId",) if c in raw.columns])
    raw["date"] = pd.to_datetime(raw["date"]).dt.date
    raw["portwatch_id"] = raw["portid"].astype(str)
    raw = raw.merge(m[["portwatch_id", "entity_code"]], on="portwatch_id", how="inner").rename(
        columns={"entity_code": "entity_id"})
    num_cols = [c for c in raw.columns if c.startswith(("portcalls", "import", "export", "n_", "capacity"))]
    for c in num_cols:
        raw[c] = pd.to_numeric(raw[c], errors="coerce").astype("float64")
    raw["_ingested_at"] = ingested_at
    raw["_source"] = endpoint
    return raw.sort_values(["entity_id", "date"]).reset_index(drop=True)
