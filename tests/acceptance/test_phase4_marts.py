"""Phase 4 - Star schema (marts) theo data contract + dbt tests + báo cáo DQ. FILE KHÓA (LOCKED)."""
import json

import pytest

from acc_helpers import GEN, ROOT, lake_view, load_yaml, read_json, table_columns, type_ok

C = load_yaml("contracts/marts_contract.yml")
SCHEMA = C["schema"]
TABLES = C["tables"]


@pytest.mark.parametrize("t", list(TABLES))
def test_columns_and_types(wh, t):
    have = table_columns(wh, SCHEMA, t)
    assert have, f"Thiếu bảng {SCHEMA}.{t}"
    for col, spec in TABLES[t]["columns"].items():
        assert col in have, f"{t}: thiếu cột {col}"
        assert type_ok(spec["type"], have[col]), f"{t}.{col}: {have[col]} không thuộc {spec['type']}"


@pytest.mark.parametrize("t", list(TABLES))
def test_primary_key(wh, t):
    pk = TABLES[t]["pk"]
    cols = ", ".join(pk)
    n, nd = wh.execute(f"select count(*), count(distinct ({cols})) from {SCHEMA}.{t}").fetchone()
    assert n > 0, f"{t} rỗng"
    assert n == nd, f"{t}: PK ({cols}) không duy nhất ({n} vs {nd})"
    nulls = wh.execute(f"select count(*) from {SCHEMA}.{t} where " + " or ".join(f"{c} is null" for c in pk)).fetchone()[0]
    assert nulls == 0


@pytest.mark.parametrize("t", [t for t in TABLES if TABLES[t].get("not_null")])
def test_not_null(wh, t):
    for c in TABLES[t]["not_null"]:
        n = wh.execute(f"select count(*) from {SCHEMA}.{t} where {c} is null").fetchone()[0]
        assert n == 0, f"{t}.{c} có {n} null"


@pytest.mark.parametrize("t", [t for t in TABLES if TABLES[t].get("fk")])
def test_foreign_keys(wh, t):
    for c, ref in TABLES[t]["fk"].items():
        rt, rc = ref.split(".")
        n = wh.execute(f"select count(*) from {SCHEMA}.{t} a where a.{c} is not null and not exists "
                       f"(select 1 from {SCHEMA}.{rt} b where b.{rc} = a.{c})").fetchone()[0]
        assert n == 0, f"{t}.{c} -> {ref}: {n} bản ghi mồ côi"


@pytest.mark.parametrize("t", [t for t in TABLES if TABLES[t].get("accepted")])
def test_accepted_values(wh, t):
    for c, vals in TABLES[t]["accepted"].items():
        got = {r[0] for r in wh.execute(f"select distinct {c} from {SCHEMA}.{t} where {c} is not null").fetchall()}
        bad = got - set(vals)
        assert not bad, f"{t}.{c} có giá trị ngoài danh sách: {bad}"


@pytest.mark.parametrize("t", [t for t in TABLES if TABLES[t].get("range")])
def test_ranges(wh, t):
    for c, (lo, hi) in TABLES[t]["range"].items():
        n = wh.execute(f"select count(*) from {SCHEMA}.{t} where {c} < ? or {c} > ?", [lo, hi]).fetchone()[0]
        assert n == 0, f"{t}.{c}: {n} giá trị ngoài [{lo}, {hi}]"


@pytest.mark.parametrize("t", [t for t in TABLES if "expected_row_count" in TABLES[t]])
def test_expected_row_counts(wh, t):
    n = wh.execute(f"select count(*) from {SCHEMA}.{t}").fetchone()[0]
    assert n == TABLES[t]["expected_row_count"]


def test_order_count_reconciles_with_source(wh):
    src = wh.execute(f"select count(distinct order_id) from {lake_view(wh, GEN / 'orders')}").fetchone()[0]
    mart = wh.execute("select count(*) from marts.fct_order").fetchone()[0]
    assert src == mart, f"fct_order ({mart}) lệch nguồn ({src}) sau khử trùng"


def test_gmv_reconciles_with_items(wh):
    a = wh.execute("select sum(gmv_vnd) from marts.fct_order").fetchone()[0]
    b = wh.execute("select sum(line_amount_vnd) from marts.fct_order_item").fetchone()[0]
    assert abs(a - b) / a < 0.01, f"GMV đơn ({a}) lệch tổng dòng hàng ({b}) > 1% (chỉ cho phép do dòng bị quarantine)"


def test_on_time_definition(wh):
    n = wh.execute("""select count(*) from marts.fct_parcel where parcel_status='delivered'
                      and is_on_time <> (delivered_date <= promised_delivery_date)""").fetchone()[0]
    assert n == 0


def test_dbt_tests_ran_and_passed():
    rr = ROOT / "dbt" / "target" / "run_results.json"
    assert rr.exists(), "Thiếu dbt/target/run_results.json (chạy dbt build)"
    res = json.loads(rr.read_text(encoding="utf-8"))["results"]
    tests = [r for r in res if r["unique_id"].startswith("test.")]
    assert len(tests) >= 60, f"Chỉ có {len(tests)} dbt test (cần >= 60)"
    bad = [r["unique_id"] for r in res if r["status"] not in ("success", "pass")]
    assert not bad, f"dbt có lỗi/test fail: {bad[:10]}"


def test_dq_report():
    r = read_json("reports/dq/dq_report.json")
    for k in ("generated_at", "ops_cutoff_date", "issues_by_type", "quarantined_rows", "freshness", "row_counts"):
        assert k in r, f"dq_report.json thiếu khóa {k}"
    assert set(r["freshness"]) >= {"portwatch_ports", "portwatch_chokepoints", "gscpi", "weather"}


def test_cost_identities(wh):
    bad = wh.execute("""select count(*) from marts.fct_order where
        abs(contribution_margin_vnd - (net_revenue_vnd - cogs_vnd - landed_freight_vnd - cost_to_serve_vnd)) > 1
        or abs(cost_to_serve_vnd - (pick_pack_vnd + last_mile_cost_vnd + payment_fee_vnd + cod_fee_vnd + return_cost_vnd)) > 1
        or (is_cancelled and net_revenue_vnd <> 0)""").fetchone()[0]
    assert bad == 0, f"{bad} đơn vi phạm đẳng thức chi phí"


def test_cutoff_columns(wh):
    bad = wh.execute("select count(*) from marts.fct_order where is_after_cutoff <> (minutes_from_cutoff >= 0)").fetchone()[0]
    assert bad == 0


def test_funnel_matches_orders(wh):
    a = wh.execute("select sum(orders_placed) from marts.fct_funnel_daily").fetchone()[0]
    b = wh.execute("select count(*) from marts.fct_order").fetchone()[0]
    assert a == b


def test_cohort_month0(wh):
    bad = wh.execute("""select count(*) from marts.agg_cohort_retention
                        where months_since_first = 0 and cohort_group='all' and abs(retention_rate - 1) > 1e-9""").fetchone()[0]
    assert bad == 0
