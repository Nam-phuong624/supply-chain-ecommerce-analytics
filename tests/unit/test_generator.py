"""Unit test bộ sinh (offline): lake vĩ mô tổng hợp nhỏ trong tmp, chạy vài ngày mô phỏng."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pytest

from logipulse.config import load_reference
from logipulse.generator import writer as W
from logipulse.generator.calendar import black_friday, day_info
from logipulse.generator.macro import _diversion_regime, ops_cutoff_date
from logipulse.generator.runner import generate

MACRO_END = dt.date(2024, 2, 29)


def _write(df: pd.DataFrame, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    df.to_parquet(folder / "part-0.parquet", index=False)


@pytest.fixture(scope="module")
def macro_lake(tmp_path_factory) -> Path:
    root = tmp_path_factory.mktemp("macro")
    raw = root / "raw"
    days = pd.date_range("2022-06-01", MACRO_END, freq="D")
    rng = np.random.default_rng(0)
    ports = load_reference("ports").port_code.tolist()
    _write(pd.concat([pd.DataFrame({"entity_id": p, "date": days.date, "portcalls": rng.poisson(40, len(days)).astype(float)})
                      for p in ports]), raw / "portwatch_ports")
    chokes = load_reference("chokepoints").chokepoint_code.tolist()
    frames = []
    for c in chokes:
        v = rng.normal(70, 4, len(days))
        if c == "BAB_EL_MANDEB":
            v = np.where(days >= pd.Timestamp("2023-12-10"), v * 0.35, v)
        frames.append(pd.DataFrame({"entity_id": c, "date": days.date, "n_total": v}))
    _write(pd.concat(frames), raw / "portwatch_chokepoints")
    months = pd.date_range("2019-01-01", "2024-01-01", freq="MS")
    _write(pd.DataFrame({"entity_id": "GSCPI", "date": months.date, "gscpi": np.linspace(2.0, 0.0, len(months))}),
           raw / "gscpi")
    provs = load_reference("provinces").province_code.tolist()
    _write(pd.concat([pd.DataFrame({"entity_id": p, "date": days.date,
                                    "precipitation_sum": rng.gamma(0.5, 12, len(days))}) for p in provs]),
           raw / "weather")
    return root


def _gen(lake, macro, start, end, seed=7):
    return generate(lake, macro, start, end, seed)


def _sig(lake: Path) -> dict:
    con = duckdb.connect()
    out = {}
    for t in sorted(p.name for p in (lake / "generated").iterdir()):
        g = (lake / "generated" / t).as_posix() + "/**/*.parquet"
        out[t] = con.execute(f"select count(*), sum(hash(columns(*))) from "
                             f"read_parquet('{g}', union_by_name=true, hive_partitioning=false)").fetchone()
    con.close()
    return out


def _q(lake: Path, table: str, sql: str):
    con = duckdb.connect()
    g = (lake / "generated" / table).as_posix() + "/**/*.parquet"
    con.execute(f"create view t as select * from read_parquet('{g}', union_by_name=true, hive_partitioning=false)")
    r = con.execute(sql).fetchall()
    con.close()
    return r


@pytest.fixture(scope="module")
def run_a(tmp_path_factory, macro_lake) -> Path:
    lake = tmp_path_factory.mktemp("a")
    _gen(lake, macro_lake, dt.date(2024, 1, 1), dt.date(2024, 1, 8))
    return lake


def test_ops_cutoff_is_min_of_sources(macro_lake):
    assert ops_cutoff_date(macro_lake) == MACRO_END


def test_deterministic_same_seed(run_a, tmp_path, macro_lake):
    _gen(tmp_path, macro_lake, dt.date(2024, 1, 1), dt.date(2024, 1, 8))
    assert _sig(tmp_path) == _sig(run_a)


def test_incremental_equals_backfill_and_rerun_idempotent(run_a, tmp_path, macro_lake):
    _gen(tmp_path, macro_lake, dt.date(2024, 1, 1), dt.date(2024, 1, 4))
    _gen(tmp_path, macro_lake, None, dt.date(2024, 1, 8))        # tiếp tục từ state
    assert _sig(tmp_path) == _sig(run_a)
    _gen(tmp_path, macro_lake, dt.date(2024, 1, 5), dt.date(2024, 1, 8))  # chạy lại một đoạn: không nhân bản
    assert _sig(tmp_path) == _sig(run_a)


def test_end_never_exceeds_macro_cutoff(tmp_path, macro_lake):
    s = _gen(tmp_path, macro_lake, dt.date(2024, 2, 27), dt.date(2024, 3, 10))
    assert s["end"] == str(MACRO_END)
    mx = _q(tmp_path, "orders", "select max(cast(substr(order_ts_raw,1,10) as date)) from t")[0][0]
    assert mx <= MACRO_END


def test_no_event_published_after_end(run_a):
    end = dt.date(2024, 1, 8)
    for t in ("parcel_events", "inbound_events"):
        mx = _q(run_a, t, "select max(published_date), max(cast(substr(event_ts_raw,1,10) as date)) from t")[0]
        assert mx[0] <= end and mx[1] <= end


def test_inventory_conservation(run_a):
    rows = _q(run_a, "inventory_daily", """
        select count(*) from (
          select on_hand_qty - lag(on_hand_qty) over w - received_qty + shipped_qty as diff,
                 snapshot_date - lag(snapshot_date) over w as gap
          from t window w as (partition by warehouse_id, sku order by snapshot_date))
        where gap = 1 and diff <> 0""")
    assert rows[0][0] == 0
    neg = _q(run_a, "inventory_daily", "select count(*) from t where on_hand_qty < 0 or reserved_qty < 0")[0][0]
    assert neg == 0


def test_funnel_matches_orders_and_decreases(run_a):
    a = dict(_q(run_a, "sessions_daily_agg", "select session_date, sum(orders_placed) from t group by 1"))
    b = dict(_q(run_a, "orders", "select cast(substr(order_ts_raw,1,10) as date), count(distinct order_id) from t group by 1"))
    assert a == b
    s = _q(run_a, "sessions_daily_agg", "select sum(sessions), sum(product_views), sum(add_to_cart), "
                                         "sum(checkout_start), sum(orders_placed) from t")[0]
    assert s[0] > s[1] > s[2] > s[3] > s[4] > 0


def test_no_hidden_truth_and_batch_date(run_a):
    con = duckdb.connect()
    for t in (run_a / "generated").iterdir():
        g = t.as_posix() + "/**/*.parquet"
        cols = set(con.execute(f"select * from read_parquet('{g}', union_by_name=true) limit 0").df().columns)
        assert "_batch_date" in cols
        assert not cols & {"routing", "is_diverted", "route_variant", "demand_multiplier", "true_delay", "alive"}
    con.close()


def test_defect_manifest_keys_exist(run_a):
    n_dup = _q(run_a, "_defects", "select count(*) from t where defect_type='duplicate_record' and source_table='orders'")[0][0]
    if n_dup:
        con = duckdb.connect()
        g = (run_a / "generated").as_posix()
        bad = con.execute(f"""
            select count(*) from read_parquet('{g}/_defects/**/*.parquet') m
            where m.defect_type='duplicate_record' and m.source_table='orders'
              and m.record_key not in (select order_id from read_parquet('{g}/orders/**/*.parquet')
                                       group by order_id, updated_at having count(*) > 1)""").fetchone()[0]
        assert bad == 0
    con = duckdb.connect()
    g = (run_a / "generated").as_posix()
    # ngược lại: mọi nhóm bản ghi trùng y hệt trong orders đều phải nằm trong manifest (không có bản sao "giả")
    extra = con.execute(f"""
        select count(*) from (select order_id from read_parquet('{g}/orders/**/*.parquet') t
                              group by order_id having count(*) > count(distinct t)) x
        where order_id not in (select record_key from read_parquet('{g}/_defects/**/*.parquet')
                               where defect_type='duplicate_record')""").fetchone()[0]
    con.close()
    assert extra == 0
    rates = dict(_q(run_a, "_defects", "select defect_type, count(*) from t group by 1"))
    assert rates.get("legacy_province_name", 0) > 0 and rates.get("province_alias_variant", 0) > 0


def test_cutoff_promised_days_jump(run_a):
    r = _q(run_a, "orders", """
        select cast(substr(order_ts_raw,12,2) as int) >= 16 as after,
               avg(promised_delivery_date - cast(substr(order_ts_raw,1,10) as date))
        from (select distinct on (order_id) * from t)
        where service_level='standard' and cast(substr(order_ts_raw,12,2) as int) between 13 and 18
        group by 1 order by 1""")
    assert 0.6 <= r[1][1] - r[0][1] <= 1.4


def test_calendar_rules():
    mk = (("DD11", 4.0), ("BLACKFRI", 2.5), ("PAYDAY", 1.25), ("TETOFF", 0.35), ("PRETET", 1.5))
    assert black_friday(2024) == dt.date(2024, 11, 29)
    assert day_info(dt.date(2024, 11, 11), mk).campaign_code == "DD11"
    assert day_info(dt.date(2024, 11, 29), mk).campaign_code == "BLACKFRI"
    tet = day_info(dt.date(2024, 2, 10), mk)
    assert tet.is_tet_off and tet.campaign_mult == pytest.approx(0.35)


def test_diversion_hysteresis():
    r = pd.Series([1.0, 0.7, 0.55, 0.65, 0.7, 0.8, 0.7])
    assert _diversion_regime(r, 0.60, 0.75).tolist() == [False, False, True, True, True, False, False]


def test_writer_delete_from(tmp_path):
    w = W.Writer(tmp_path, dt.date(2024, 1, 30), dt.date(2024, 2, 2))
    for i, d in enumerate([dt.date(2024, 1, 30), dt.date(2024, 2, 1), dt.date(2024, 2, 2)]):
        w.add("reviews", {"review_id": f"R{i}", "order_id": "O", "customer_id": "C", "rating": 5,
                          "review_date": d, "review_tags": None}, d)
    w.flush()
    W.delete_from(tmp_path, dt.date(2024, 2, 2))
    assert _q(tmp_path, "reviews", "select count(*) from t")[0][0] == 2


def test_start_without_snapshot_never_destroys_earlier_history(tmp_path, macro_lake):
    _gen(tmp_path, macro_lake, dt.date(2024, 1, 1), dt.date(2024, 1, 6))
    before = _sig(tmp_path)
    with pytest.raises(RuntimeError, match="snapshot"):
        _gen(tmp_path, macro_lake, dt.date(2024, 1, 4), dt.date(2024, 1, 8))  # không có snapshot 03/01
    assert _sig(tmp_path) == before


def test_start_at_beginning_of_history_still_regenerates(tmp_path, macro_lake):
    _gen(tmp_path, macro_lake, dt.date(2024, 1, 3), dt.date(2024, 1, 6))
    s = _gen(tmp_path, macro_lake, dt.date(2024, 1, 1), dt.date(2024, 1, 4))
    assert s["days_generated"] == 4


def test_interrupted_write_keeps_previous_state_and_output(tmp_path, monkeypatch):
    W.save_state(tmp_path, {"seed": 7, "v": 1}, dt.date(2024, 1, 1))
    w = W.Writer(tmp_path, dt.date(2024, 1, 1), dt.date(2024, 1, 2))
    for i, d in enumerate([dt.date(2024, 1, 1), dt.date(2024, 1, 2)]):
        w.add("reviews", {"review_id": f"R{i}", "order_id": "O", "customer_id": "C", "rating": 5,
                          "review_date": d, "review_tags": None}, d)
    w.flush()

    def half_write(path, data):
        with open(path, "wb") as f:
            f.write(data[: len(data) // 2])
        raise OSError("đĩa đầy")

    def half_table(table, path, **kw):
        half_write(path, b"PAR1-dang-do")

    monkeypatch.setattr(Path, "write_bytes", half_write)
    monkeypatch.setattr(W.pq, "write_table", half_table)
    with pytest.raises(OSError):
        W.save_state(tmp_path, {"seed": 7, "v": 2}, dt.date(2024, 1, 2))
    with pytest.raises(OSError):
        W.delete_from(tmp_path, dt.date(2024, 1, 2))
    monkeypatch.undo()

    assert W.load_state(tmp_path) == {"seed": 7, "v": 1}
    assert _q(tmp_path, "reviews", "select count(*) from t")[0][0] == 2


def test_snapshot_retention_keeps_recent_and_month_ends(tmp_path):
    days = [dt.date(2024, 1, 29) + dt.timedelta(days=i) for i in range(6)]  # 29/01 .. 03/02
    for d in days:
        W.save_state(tmp_path, {"seed": 7}, d, keep=2)
    assert W.snapshot_dates(tmp_path) == [dt.date(2024, 1, 31), dt.date(2024, 2, 2), dt.date(2024, 2, 3)]
    assert W.current_last_date(tmp_path) == dt.date(2024, 2, 3)
    W.reset_state_after(tmp_path, dt.date(2024, 2, 2))
    assert W.snapshot_dates(tmp_path) == [dt.date(2024, 1, 31)]
