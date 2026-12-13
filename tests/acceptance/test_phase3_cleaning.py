"""Phase 3 - Staging & làm sạch. FILE KHÓA (LOCKED).

So khớp nhật ký lỗi phát hiện được (marts.dq_issue_log) với manifest lỗi do bộ sinh cài (ground truth).
"""
import pytest

from acc_helpers import GEN, lake_view, load_csv, load_yaml, table_columns, type_ok

GEN_TABLES = list(load_yaml("contracts/generated_contract.yml")["tables"])
RAW_SOURCES = list(load_yaml("contracts/raw_contract.yml")["sources"])
MARTS = load_yaml("contracts/marts_contract.yml")["tables"]
CFG = load_yaml("config/generator.yaml")
DEFECT_TYPES = [k for k in CFG["defects"] if k != "fx_rate_usd_vnd"]
PROVINCES = set(load_csv("provinces.csv")["province_code"])

STAGING_REQUIRED = {
    "stg_orders": ["order_id", "customer_id", "order_ts_local", "ship_to_province_code"],
    "stg_customers": ["customer_id", "province_code"],
    "stg_order_items": ["order_id", "item_no", "sku", "qty"],
    "stg_parcels": ["parcel_id", "order_id", "dest_province_code", "carrier_code", "weight_kg"],
    "stg_parcel_events": ["event_id", "parcel_id", "event_type", "event_ts_local"],
    "stg_inbound_shipments": ["shipment_id", "freight_cost_usd", "teu"],
    "stg_inbound_events": ["event_id", "shipment_id", "event_ts_local"],
    "stg_products": ["sku", "weight_kg"],
}


@pytest.mark.parametrize("t", [f"stg_{t}" for t in GEN_TABLES] + [f"stg_{s}" for s in RAW_SOURCES])
def test_staging_table_exists(wh, t):
    assert table_columns(wh, "staging", t), f"Thiếu bảng staging.{t}"


@pytest.mark.parametrize("t,cols", list(STAGING_REQUIRED.items()))
def test_staging_required_columns(wh, t, cols):
    have = table_columns(wh, "staging", t)
    for c in cols:
        assert c in have, f"staging.{t} thiếu cột {c}"


def test_timestamps_parsed(wh):
    for t in ("stg_orders", "stg_parcel_events", "stg_inbound_events"):
        col = "order_ts_local" if t == "stg_orders" else "event_ts_local"
        typ = table_columns(wh, "staging", t)[col]
        assert type_ok("timestamp", typ), f"staging.{t}.{col} phải là TIMESTAMP, đang là {typ}"
        nulls = wh.execute(f"select count(*) from staging.{t} where {col} is null").fetchone()[0]
        assert nulls == 0, f"staging.{t}.{col} có {nulls} null"


def test_orders_deduplicated(wh):
    dup = wh.execute("select count(*) - count(distinct order_id) from staging.stg_orders").fetchone()[0]
    assert dup == 0


def test_province_normalized(wh):
    for t, c in [("stg_orders", "ship_to_province_code"), ("stg_customers", "province_code"), ("stg_parcels", "dest_province_code")]:
        vals = {r[0] for r in wh.execute(f"select distinct {c} from staging.{t}").fetchall()}
        bad = vals - PROVINCES
        assert not bad, f"staging.{t}.{c} còn giá trị chưa chuẩn hóa: {sorted(map(str, bad))[:10]}"


def test_sku_and_qty_clean(wh):
    bad_sku = wh.execute("select count(*) from staging.stg_order_items where not regexp_full_match(sku, 'SKU-[0-9]{5}')").fetchone()[0]
    bad_qty = wh.execute("select count(*) from staging.stg_order_items where qty <= 0").fetchone()[0]
    assert bad_sku == 0 and bad_qty == 0


def test_freight_currency_normalized(wh):
    n = wh.execute("select count(*) from staging.stg_inbound_shipments where teu > 0 and freight_cost_usd / teu > 20000").fetchone()[0]
    assert n == 0, f"{n} lô vẫn có cước/TEU > 20,000 USD (chưa sửa currency_mismatch)"


def test_dq_issue_log_contract(wh):
    have = table_columns(wh, "marts", "dq_issue_log")
    assert have, "Thiếu marts.dq_issue_log"
    for c, spec in MARTS["dq_issue_log"]["columns"].items():
        assert c in have and type_ok(spec["type"], have[c]), f"dq_issue_log.{c}"


@pytest.mark.parametrize("defect", DEFECT_TYPES)
def test_defect_recall_and_precision(wh, defect):
    man = wh.execute(
        f"select distinct source_table, record_key from {lake_view(wh, GEN / '_defects')} where defect_type = ?",
        [defect]).fetchall()
    log = wh.execute(
        "select distinct source_table, record_key from marts.dq_issue_log where defect_type = ?", [defect]).fetchall()
    truth, found = set(man), set(log)
    assert truth, f"Manifest không có {defect}"
    recall = len(truth & found) / len(truth)
    precision = len(truth & found) / len(found) if found else 0.0
    assert recall >= 0.95, f"{defect}: recall {recall:.3f} < 0.95 (bỏ sót {len(truth - found)})"
    assert precision >= 0.90, f"{defect}: precision {precision:.3f} < 0.90 (báo nhầm {len(found - truth)})"
