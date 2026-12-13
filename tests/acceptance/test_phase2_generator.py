"""Phase 2 - Bộ sinh dữ liệu vận hành. FILE KHÓA (LOCKED).

CLI bắt buộc (docs/03_GENERATOR_SPEC.md):
  python run.py generate                                   # tiếp tục từ state tới ops_cutoff_date
  python run.py generate --start D --end D --lake DIR [--seed N]
      -> cold start tại D (lake trống) hoặc tiếp tục; đọc dữ liệu vĩ mô từ data/lake/raw; ghi vào DIR/generated
"""
import datetime as dt
import shutil
import tempfile
from pathlib import Path

import pytest

from acc_helpers import GEN, RAW, TODAY, has_parquet, lake_view, load_yaml, run_cli, type_ok

CONTRACT = load_yaml("contracts/generated_contract.yml")
TABLES = CONTRACT["tables"]
CFG = load_yaml("config/generator.yaml")
DEFECT_TYPES = [k for k in CFG["defects"] if k != "fx_rate_usd_vnd"]


@pytest.mark.parametrize("table", list(TABLES))
def test_table_exists_with_contract_columns(mem, table):
    assert has_parquet(GEN / table), f"Thiếu data/lake/generated/{table}"
    rel = mem.sql(f"select * from {lake_view(mem, GEN / table)} limit 0")
    cols = dict(zip(rel.columns, [str(t) for t in rel.types]))
    for col, spec in TABLES[table]["columns"].items():
        assert col in cols, f"{table}: thiếu cột {col}"
        assert type_ok(spec["type"], cols[col]), f"{table}.{col}: {cols[col]} không thuộc {spec['type']}"


def test_no_hidden_truth_columns_leaked(mem):
    forbidden = {"routing", "is_diverted", "route_variant", "demand_multiplier", "true_delay"}
    for table in TABLES:
        cols = set(mem.sql(f"select * from {lake_view(mem, GEN / table)} limit 0").columns)
        assert not (cols & forbidden), f"{table} để lộ cột sự thật ẩn: {cols & forbidden}"


def test_history_range_and_cutoff(mem):
    v = lake_view(mem, GEN / "orders")
    mn, mx = mem.execute(f"select min(cast(substr(order_ts_raw,1,10) as date)), max(cast(substr(order_ts_raw,1,10) as date)) from {v}").fetchone()
    assert mn == dt.date.fromisoformat(CFG["meta"]["ops_history_start"]), f"Ngày bắt đầu sai: {mn}"
    assert mx >= TODAY - dt.timedelta(days=30), f"Dữ liệu vận hành chưa tới gần hiện tại: {mx}"
    macro_max = mem.execute(f"select max(date) from {lake_view(mem, RAW / 'portwatch_chokepoints')}").fetchone()[0]
    assert mx <= macro_max, "Sinh đơn vượt quá ngày dữ liệu vĩ mô đã chốt (ops_cutoff)"


def test_volume_reasonable(mem):
    v = lake_view(mem, GEN / "orders")
    n_days, n_orders = mem.execute(f"select count(distinct substr(order_ts_raw,1,10)), count(distinct order_id) from {v}").fetchone()
    per_day = n_orders / n_days
    assert 120 <= per_day <= 900, f"Trung bình {per_day:.0f} đơn/ngày ngoài khoảng hợp lý"
    items = mem.execute(f"select count(*) from {lake_view(mem, GEN / 'order_items')}").fetchone()[0]
    assert 1.3 <= items / n_orders <= 2.2


def test_campaign_peaks_present(mem):
    v = lake_view(mem, GEN / "orders")
    df = mem.execute(f"select cast(substr(order_ts_raw,1,10) as date) d, count(distinct order_id) n from {v} group by 1").df()
    df["d"] = df["d"].astype(str)
    peaks = df[df["d"].str.endswith("-11-11")]["n"].mean()
    base = df[df["d"].str.endswith("-11-04")]["n"].mean()
    assert peaks > 2.5 * base, "Không thấy đỉnh 11.11"


def test_defect_manifest_rates(mem):
    assert has_parquet(GEN / "_defects"), "Thiếu manifest lỗi data/lake/generated/_defects"
    m = mem.execute(f"select defect_type, count(distinct source_table||record_key) n from {lake_view(mem, GEN / '_defects')} group by 1").df()
    got = dict(zip(m.defect_type, m.n))
    for d in DEFECT_TYPES:
        assert got.get(d, 0) > 0, f"Manifest không có lỗi loại {d}"
    unknown = set(got) - set(DEFECT_TYPES)
    assert not unknown, f"Loại lỗi lạ: {unknown}"


def test_referential_integrity_core(mem):
    o, i, p = (lake_view(mem, GEN / t) for t in ("orders", "order_items", "parcels"))
    orphan_items = mem.execute(f"select count(*) from {i} x where x.order_id not in (select order_id from {o})").fetchone()[0]
    orphan_parcels = mem.execute(f"select count(*) from {p} x where x.order_id not in (select order_id from {o})").fetchone()[0]
    assert orphan_items == 0 and orphan_parcels == 0


def test_redsea_effect_exists_in_generated_inbound(mem):
    """Lane EU có transit dài hơn rõ rệt trong 2024H1 so với 2023H1 (cơ chế diversion hoạt động)."""
    v = lake_view(mem, GEN / "inbound_shipments")
    q = f"""select avg(date_diff('day', atd, ata_port)) from {v}
            where lane_id in ('L08','L09','L10') and atd between ? and ? and ata_port is not null"""
    a = mem.execute(q, ["2023-01-01", "2023-06-30"]).fetchone()[0]
    b = mem.execute(q, ["2024-02-01", "2024-06-30"]).fetchone()[0]
    assert a and b and b - a > 7, f"Chưa thấy hiệu ứng đi vòng (2023H1={a}, 2024H1={b})"


def _snapshot(con, lake: Path) -> dict:
    out = {}
    for t in TABLES:
        if has_parquet(lake / "generated" / t):
            v = lake_view(con, lake / "generated" / t)
            out[t] = con.execute(f"select count(*), sum(hash(columns(*))) from {v}").fetchone()
    return out


def test_deterministic_and_idempotent(mem):
    tmp1, tmp2 = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
    try:
        args = ["generate", "--start", "2024-01-01", "--end", "2024-01-14", "--seed", "7"]
        r1 = run_cli(*args, "--lake", str(tmp1), timeout=1800)
        assert r1.returncode == 0, r1.stdout[-2000:] + r1.stderr[-2000:]
        r2 = run_cli(*args, "--lake", str(tmp2), timeout=1800)
        assert r2.returncode == 0, r2.stderr[-2000:]
        s1, s2 = _snapshot(mem, tmp1), _snapshot(mem, tmp2)
        assert s1 and s1 == s2, "Cùng seed + cùng khoảng ngày phải cho kết quả giống hệt"
        r3 = run_cli(*args, "--lake", str(tmp1), timeout=1800)
        assert r3.returncode == 0
        assert _snapshot(mem, tmp1) == s1, "Chạy lại cùng khoảng ngày không được sinh thêm/trùng dữ liệu"
    finally:
        shutil.rmtree(tmp1, ignore_errors=True)
        shutil.rmtree(tmp2, ignore_errors=True)


def test_funnel_consistent_with_orders(mem):
    a = mem.execute(f"""select session_date d, sum(orders_placed) n from {lake_view(mem, GEN / 'sessions_daily_agg')} group by 1""").df()
    b = mem.execute(f"""select cast(substr(order_ts_raw,1,10) as date) d, count(distinct order_id) n
                        from {lake_view(mem, GEN / 'orders')} group by 1""").df()
    m = a.merge(b, on="d", suffixes=("_f", "_o"))
    assert len(m) >= 0.95 * len(b)
    assert (m.n_f == m.n_o).all(), "orders_placed trong sessions_daily_agg phải khớp đúng số đơn theo ngày"
    s = mem.execute(f"select sum(sessions), sum(product_views), sum(add_to_cart), sum(checkout_start), sum(orders_placed) "
                    f"from {lake_view(mem, GEN / 'sessions_daily_agg')}").fetchone()
    assert s[0] > s[1] > s[2] > s[3] > s[4] > 0, "Phễu phải giảm dần qua từng bước"


def test_cutoff_rule_applied(mem):
    q = f"""select (cast(substr(order_ts_raw,12,2) as int) >= 16) after,
                   avg(date_diff('day', cast(substr(order_ts_raw,1,10) as date), promised_delivery_date)) d
            from {lake_view(mem, GEN / 'orders')}
            where service_level='standard' and cast(substr(order_ts_raw,12,2) as int) between 14 and 17
            group by 1 order by 1"""
    rows = mem.execute(q).fetchall()
    assert len(rows) == 2 and 0.7 <= rows[1][1] - rows[0][1] <= 1.3, f"Quy tắc cutoff 16:00 không thể hiện: {rows}"


def test_process_variants_present(mem):
    types = {r[0] for r in mem.execute(f"select distinct event_type from {lake_view(mem, GEN / 'parcel_events')}").fetchall()}
    for e in ("ORDER_RELEASED", "PICK_STARTED", "PICKED", "PACKED", "HANDED_OVER", "MISROUTED", "ADDRESS_CORRECTED", "DELIVERED"):
        assert e in types, f"Thiếu loại sự kiện {e}"


def test_cross_warehouse_and_payments(mem):
    share = mem.execute(f"select avg(case when is_cross_warehouse then 1.0 else 0 end) from {lake_view(mem, GEN / 'parcels')}").fetchone()[0]
    assert 0 < share < 0.15
    o = mem.execute(f"select count(distinct order_id) from {lake_view(mem, GEN / 'orders')}").fetchone()[0]
    p = mem.execute(f"select count(distinct order_id) from {lake_view(mem, GEN / 'payments')}").fetchone()[0]
    assert o == p, "Mỗi đơn phải có bản ghi payments"


def test_repeat_customers_exist(mem):
    r = mem.execute(f"""select avg(case when n >= 2 then 1.0 else 0 end) from
        (select customer_id, count(distinct order_id) n from {lake_view(mem, GEN / 'orders')} group by 1)""").fetchone()[0]
    assert 0.15 < r < 0.7, f"Tỉ lệ khách mua lặp lại bất thường: {r}"
