"""NY Fed Global Supply Chain Pressure Index (tháng). Tải lại toàn bộ mỗi lần (chuỗi có thể bị điều chỉnh)."""
from __future__ import annotations

import io
import logging

import pandas as pd

from logipulse.config import sources_config
from logipulse.ingest.http import SourceError, get

log = logging.getLogger(__name__)


def parse_sheet(sheet: pd.DataFrame) -> pd.DataFrame:
    """Sheet thô (header=None): tìm hàng tiêu đề 'Date'/'GSCPI', lấy các dòng có ngày + giá trị số.

    Ngày nguồn là cuối tháng (31-Jan-1998) -> chuẩn hóa về ngày đầu tháng.
    """
    hdr_idx = None
    for i in range(min(len(sheet), 30)):
        vals = [str(v).strip().lower() for v in sheet.iloc[i].tolist()]
        if "date" in vals and "gscpi" in vals:
            hdr_idx = i
            break
    if hdr_idx is None:
        raise SourceError("GSCPI: không tìm thấy hàng tiêu đề Date/GSCPI")
    hdr = [str(v).strip() for v in sheet.iloc[hdr_idx].tolist()]
    body = sheet.iloc[hdr_idx + 1:].copy()
    body.columns = hdr
    date_col = hdr[[h.lower() for h in hdr].index("date")]
    val_col = hdr[[h.lower() for h in hdr].index("gscpi")]
    out = pd.DataFrame({
        "source_date": pd.to_datetime(body[date_col], errors="coerce", format="mixed"),
        "gscpi": pd.to_numeric(body[val_col], errors="coerce"),
    }).dropna()
    if out.empty:
        raise SourceError("GSCPI: không đọc được dòng dữ liệu nào")
    out["date"] = out["source_date"].dt.to_period("M").dt.start_time.dt.date
    out["source_date"] = out["source_date"].dt.date
    out["entity_id"] = "GSCPI"
    return out[["date", "entity_id", "gscpi", "source_date"]].drop_duplicates("date", keep="last").reset_index(drop=True)


def fetch(ingested_at: pd.Timestamp) -> pd.DataFrame:
    url = sources_config()["gscpi"]["download_url"]
    r = get(url)
    try:
        sheets = pd.read_excel(io.BytesIO(r.content), sheet_name=None, header=None)
    except Exception as e:  # noqa: BLE001 - định dạng file nguồn thay đổi
        raise SourceError(f"GSCPI: không đọc được file Excel ({e})") from e
    frames = []
    for name, sh in sheets.items():
        try:
            frames.append(parse_sheet(sh))
        except SourceError:
            log.debug("Bỏ qua sheet %s", name)
    if not frames:
        raise SourceError("GSCPI: không sheet nào có dữ liệu")
    df = frames[0]
    df["_ingested_at"] = ingested_at
    df["_source"] = url
    log.info("GSCPI: %d tháng (%s → %s)", len(df), df.date.min(), df.date.max())
    return df
