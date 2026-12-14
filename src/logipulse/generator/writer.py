"""Ghi output generator theo contract (Parquet zstd, phân vùng year_month theo _batch_date) + state/snapshot.

- `_batch_date`: ngày mô phỏng phát hành bản ghi (metadata nạp kiểu CDC) -> cho phép xóa chính xác phần output
  của các ngày >= start khi chạy lại (idempotent) và làm watermark incremental cho dbt.
- File: <lake>/generated/<table>/year_month=YYYY-MM/part-<start>_<end>.parquet; tháng đã đóng -> part-compacted.parquet.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import pickle
import shutil
from collections import defaultdict
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from logipulse.config import contract

log = logging.getLogger(__name__)
STATE_VERSION = 1

_PA = {"string": pa.string(), "int": pa.int64(), "float": pa.float64(), "bool": pa.bool_(),
       "date": pa.date32(), "timestamp": pa.timestamp("us")}


def schemas() -> dict[str, pa.Schema]:
    c = contract("generated")
    out = {}
    for t, spec in c["tables"].items():
        fields = [pa.field(col, _PA[s["type"]]) for col, s in spec["columns"].items()]
        out[t] = pa.schema(fields + [pa.field("_batch_date", pa.date32())])
    dm = c["defect_manifest"]["columns"]
    out["_defects"] = pa.schema([pa.field(col, _PA[s["type"]]) for col, s in dm.items()]
                                + [pa.field("_batch_date", pa.date32())])
    return out


class Writer:
    def __init__(self, lake: Path, run_start: dt.date, run_end: dt.date):
        self.gen = Path(lake) / "generated"
        self.run_start, self.run_end = run_start, run_end
        self.schemas = schemas()
        self.buf: dict[str, list[dict]] = defaultdict(list)
        self.rows_written: dict[str, int] = defaultdict(int)
        self.cur_month: str | None = None

    def add(self, table: str, row: dict, batch: dt.date) -> None:
        row["_batch_date"] = batch
        self.buf[table].append(row)

    def month_boundary(self, d: dt.date) -> None:
        """Gọi đầu mỗi ngày: sang tháng mới thì xả bộ đệm tháng cũ ra đĩa."""
        ym = f"{d:%Y-%m}"
        if self.cur_month is not None and ym != self.cur_month:
            self.flush()
        self.cur_month = ym

    def flush(self) -> None:
        for table, rows in self.buf.items():
            if not rows:
                continue
            by_month: dict[str, list[dict]] = defaultdict(list)
            for r in rows:
                by_month[f"{r['_batch_date']:%Y-%m}"].append(r)
            for ym, rs in by_month.items():
                path = self.gen / table / f"year_month={ym}" / f"part-{self.run_start:%Y%m%d}_{self.run_end:%Y%m%d}.parquet"
                tbl = pa.Table.from_pylist(rs, schema=self.schemas[table])
                if path.exists():  # cùng lần chạy, cùng tháng (đã xả trước đó) -> nối
                    tbl = pa.concat_tables([pq.read_table(path, schema=self.schemas[table]), tbl])
                path.parent.mkdir(parents=True, exist_ok=True)
                tmp = path.with_suffix(".tmp")
                pq.write_table(tbl, tmp, compression="zstd")
                tmp.replace(path)
                self.rows_written[table] += len(rs)
        self.buf.clear()


def delete_from(lake: Path, start: dt.date) -> int:
    """Xóa mọi bản ghi generated có _batch_date >= start. Trả số file bị sửa/xóa."""
    gen = Path(lake) / "generated"
    if not gen.exists():
        return 0
    touched = 0
    ym0 = f"{start:%Y-%m}"
    for part_dir in gen.glob("*/year_month=*"):
        ym = part_dir.name.split("=", 1)[1]
        if ym < ym0:
            continue
        for f in part_dir.glob("*.parquet"):
            t = pq.read_table(f)
            keep = t.filter(pc.less(t["_batch_date"], pa.scalar(start, pa.date32())))
            touched += 1
            if keep.num_rows == 0:
                f.unlink()
            elif keep.num_rows < t.num_rows:
                tmp = f.with_suffix(".tmp")  # ghi dở không được làm hỏng file đang có
                pq.write_table(keep, tmp, compression="zstd")
                tmp.replace(f)
        if not any(part_dir.iterdir()):
            part_dir.rmdir()
    return touched


def has_output(lake: Path) -> bool:
    gen = Path(lake) / "generated"
    return gen.exists() and any(gen.rglob("*.parquet"))


def has_output_before(lake: Path, start: dt.date) -> bool:
    """Lake có bản ghi nào với _batch_date < start không."""
    ym0 = f"{start:%Y-%m}"
    for part_dir in (Path(lake) / "generated").glob("*/year_month=*"):
        ym = part_dir.name.split("=", 1)[1]
        files = list(part_dir.glob("*.parquet"))
        if ym < ym0 and files:
            return True
        if ym == ym0:
            for f in files:
                t = pq.read_table(f, columns=["_batch_date"])
                if t.num_rows and pc.min(t["_batch_date"]).as_py() < start:
                    return True
    return False


def snapshot_dates(lake: Path) -> list[dt.date]:
    snaps = state_dir(lake) / "snapshots"
    if not snaps.exists():
        return []
    return sorted(dt.date.fromisoformat(p.name) for p in snaps.iterdir() if (p / "state.pkl").exists())


def compact_closed_months(lake: Path, current_end: dt.date) -> int:
    """Gộp các file trong tháng đã đóng (< tháng của current_end) thành part-compacted.parquet (nội dung không đổi)."""
    gen = Path(lake) / "generated"
    n = 0
    cur = f"{current_end:%Y-%m}"
    for part_dir in gen.glob("*/year_month=*"):
        if part_dir.name.split("=", 1)[1] >= cur:
            continue
        files = sorted(part_dir.glob("part-*.parquet"))
        if len(files) <= 1 and (not files or files[0].name == "part-compacted.parquet"):
            continue
        tbl = pa.concat_tables([pq.read_table(f) for f in files], promote_options="default")
        out = part_dir / "part-compacted.parquet"
        tmp = part_dir / "part-compacted.tmp"
        pq.write_table(tbl, tmp, compression="zstd")
        for f in files:
            if f.name != "part-compacted.parquet":
                f.unlink()
        tmp.replace(out)
        n += 1
    return n


# ------------------------------------------------------------------ state
def state_dir(lake: Path) -> Path:
    return Path(lake) / "_state"


def _replace_bytes(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


def save_state(lake: Path, state: dict, last_date: dt.date, keep: int = 10) -> None:
    sd = state_dir(lake)
    cur = sd / "current"
    cur.mkdir(parents=True, exist_ok=True)
    blob = pickle.dumps(state, protocol=pickle.HIGHEST_PROTOCOL)
    meta = {"version": STATE_VERSION, "last_date": last_date.isoformat(), "seed": state["seed"],
            "saved_at": dt.datetime.now().isoformat(timespec="seconds")}
    snap = sd / "snapshots" / last_date.isoformat()
    snap.mkdir(parents=True, exist_ok=True)
    for folder in (cur, snap):
        _replace_bytes(folder / "state.pkl", blob)
        _replace_bytes(folder / "meta.json", json.dumps(meta, indent=2).encode("utf-8"))
    # giữ 10 snapshot gần nhất + snapshot cuối tháng
    snaps = sorted(p for p in (sd / "snapshots").iterdir() if p.is_dir())
    recent = set(snaps[-keep:])
    for p in snaps:
        d = dt.date.fromisoformat(p.name)
        month_end = (d + dt.timedelta(days=1)).month != d.month
        if p not in recent and not month_end:
            shutil.rmtree(p, ignore_errors=True)


def load_state(lake: Path, at: dt.date | None = None) -> dict | None:
    sd = state_dir(lake)
    p = (sd / "current") if at is None else (sd / "snapshots" / at.isoformat())
    f = p / "state.pkl"
    if not f.exists():
        return None
    meta = json.loads((p / "meta.json").read_text(encoding="utf-8"))
    if meta.get("version") != STATE_VERSION:
        raise RuntimeError(f"State version {meta.get('version')} != {STATE_VERSION}: cần backfill lại (--start)")
    return pickle.loads(f.read_bytes())


def current_last_date(lake: Path) -> dt.date | None:
    m = state_dir(lake) / "current" / "meta.json"
    if not m.exists():
        return None
    return dt.date.fromisoformat(json.loads(m.read_text(encoding="utf-8"))["last_date"])


def reset_state_after(lake: Path, start: dt.date) -> None:
    """Xóa snapshot có ngày >= start (chúng thuộc phần lịch sử bị sinh lại)."""
    snaps = state_dir(lake) / "snapshots"
    if snaps.exists():
        for p in snaps.iterdir():
            if p.is_dir() and dt.date.fromisoformat(p.name) >= start:
                shutil.rmtree(p, ignore_errors=True)
