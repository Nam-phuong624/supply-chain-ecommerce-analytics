"""Phase 1 - Ingest dữ liệu vĩ mô thật. FILE KHÓA (LOCKED)."""
import datetime as dt

import pytest

from acc_helpers import RAW, ROOT, TODAY, has_parquet, lake_view, load_csv, load_yaml, type_ok

CONTRACT = load_yaml("contracts/raw_contract.yml")["sources"]


@pytest.mark.parametrize("source", list(CONTRACT))
def test_source_has_parquet(source):
    assert has_parquet(RAW / source), f"Không có parquet trong data/lake/raw/{source}"


@pytest.mark.parametrize("source", list(CONTRACT))
def test_required_columns_and_types(mem, source):
    rel = mem.sql(f"select * from {lake_view(mem, RAW / source)} limit 0")
    cols = dict(zip(rel.columns, [str(t) for t in rel.types]))
    for col, spec in CONTRACT[source]["required_columns"].items():
        assert col in cols, f"{source}: thiếu cột {col}"
        assert type_ok(spec["type"], cols[col]), f"{source}.{col}: kiểu {cols[col]} không thuộc {spec['type']}"


@pytest.mark.parametrize("source", list(CONTRACT))
def test_unique_key(mem, source):
    key = ", ".join(CONTRACT[source]["unique_key"])
    dup = mem.execute(f"select count(*) from (select {key}, count(*) c from {lake_view(mem, RAW / source)} group by all having c>1)").fetchone()[0]
    assert dup == 0, f"{source}: {dup} khóa ({key}) bị trùng - upsert chưa đúng"


@pytest.mark.parametrize("source", list(CONTRACT))
def test_date_coverage_and_freshness(mem, source):
    spec = CONTRACT[source]
    mn, mx = mem.execute(f"select min(date), max(date) from {lake_view(mem, RAW / source)}").fetchone()
    assert mn <= dt.date.fromisoformat(spec["min_date_max"]), f"{source}: lịch sử bắt đầu quá muộn ({mn})"
    assert mx >= TODAY - dt.timedelta(days=spec["max_date_min_lag_days"]), f"{source}: dữ liệu cũ ({mx})"


@pytest.mark.parametrize("source", [s for s in CONTRACT if "required_entities_from" in CONTRACT[s]])
def test_required_entities_present(mem, source):
    ref = CONTRACT[source]["required_entities_from"]
    file, rest = ref.split(":", 1)
    col = rest.split(" ")[0]
    df = load_csv(file.split("/")[-1])
    if "is_critical=1" in ref:
        df = df[df["is_critical"] == 1]
    expected = set(df[col])
    got = {r[0] for r in mem.execute(f"select distinct entity_id from {lake_view(mem, RAW / source)}").fetchall()}
    missing = expected - got
    assert not missing, f"{source}: thiếu thực thể {sorted(missing)}"


def test_portwatch_id_map_exists_and_complete():
    p = ROOT / "config" / "reference" / "portwatch_id_map.csv"
    assert p.exists(), "Phase 1 phải tạo config/reference/portwatch_id_map.csv"
    import pandas as pd
    m = pd.read_csv(p)
    assert {"entity_type", "entity_code", "portwatch_id", "portwatch_name"} <= set(m.columns)
    ports = set(load_csv("ports.csv")["port_code"])
    chokes = set(load_csv("chokepoints.csv").query("is_critical==1")["chokepoint_code"])
    assert ports <= set(m.loc[m.entity_type == "port", "entity_code"])
    assert chokes <= set(m.loc[m.entity_type == "chokepoint", "entity_code"])


def test_source_notes_documented():
    p = ROOT / "docs" / "SOURCE_NOTES.md"
    assert p.exists(), "Thiếu docs/SOURCE_NOTES.md"
    txt = p.read_text(encoding="utf-8").lower()
    for kw in ["portwatch", "gscpi", "open-meteo", "lag", "revision"]:
        assert kw in txt, f"SOURCE_NOTES.md chưa đề cập '{kw}'"


def test_redsea_drop_visible_in_raw(mem):
    """Kiểm tra tính thật của dữ liệu: lượt tàu qua Bab el-Mandeb giảm mạnh đầu 2024 so với 2023."""
    v = lake_view(mem, RAW / "portwatch_chokepoints")
    a = mem.execute(f"select avg(n_total) from {v} where entity_id='BAB_EL_MANDEB' and date between '2023-01-01' and '2023-10-31'").fetchone()[0]
    b = mem.execute(f"select avg(n_total) from {v} where entity_id='BAB_EL_MANDEB' and date between '2024-02-01' and '2024-06-30'").fetchone()[0]
    assert a and b and b < 0.7 * a, f"Không thấy sụt giảm Biển Đỏ (2023={a}, 2024H1={b}) - kiểm tra mapping chokepoint"
