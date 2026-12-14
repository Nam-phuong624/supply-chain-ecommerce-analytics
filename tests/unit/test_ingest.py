import datetime as dt

import pandas as pd

from logipulse.ingest import gscpi, portwatch, weather
from logipulse.ingest.runner import start_date_for
from logipulse.io.lake import max_date, read_folder, upsert_by_year


def _frame(dates, vals, ts):
    return pd.DataFrame({"date": dates, "entity_id": "X", "v": vals, "_ingested_at": pd.Timestamp(ts)})


def test_upsert_keeps_latest_vintage_and_no_duplicates(tmp_path):
    d = [dt.date(2023, 12, 30), dt.date(2023, 12, 31), dt.date(2024, 1, 1)]
    upsert_by_year(tmp_path, _frame(d, [1, 2, 3], "2024-01-02"), ["entity_id", "date"])
    stats = upsert_by_year(tmp_path, _frame(d[1:] + [dt.date(2024, 1, 2)], [20, 30, 40], "2024-01-05"),
                           ["entity_id", "date"])
    df = read_folder(tmp_path).sort_values("date")
    assert len(df) == 4 and df.duplicated(["entity_id", "date"]).sum() == 0
    assert df.v.tolist() == [1, 20, 30, 40]
    assert stats["updated"] == 2 and stats["inserted"] == 1
    assert (tmp_path / "year=2023" / "part-0.parquet").exists()


def test_max_date_per_entity_min(tmp_path):
    a = _frame([dt.date(2024, 1, 1), dt.date(2024, 1, 9)], [1, 2], "2024-01-10")
    b = a.assign(entity_id="Y").iloc[:1]
    upsert_by_year(tmp_path, pd.concat([a, b]), ["entity_id", "date"])
    assert max_date(tmp_path) == dt.date(2024, 1, 9)
    assert max_date(tmp_path, ["X", "Y"], per_entity_min=True) == dt.date(2024, 1, 1)
    assert max_date(tmp_path, ["X", "Y", "Z"], per_entity_min=True) is None


def test_gscpi_parse_sheet_to_month_start():
    sheet = pd.DataFrame([["Date", "GSCPI"], [None, None], ["31-Jan-1998", -1.17], ["28-Feb-1998", 0.5]])
    out = gscpi.parse_sheet(sheet)
    assert out.date.tolist() == [dt.date(1998, 1, 1), dt.date(1998, 2, 1)]
    assert (out.entity_id == "GSCPI").all()


def test_match_hint_prefers_hint_order_then_exact():
    cand = pd.DataFrame({"portid": ["p1", "p2", "p3"], "portname": ["Saigon", "Cat Lai (Saigon New Port)", "Shanghai (Yangshan)"]})
    assert portwatch.match_hint("Ho Chi Minh City|Cat Lai|Saigon", cand)[0] == "p2"
    cand2 = pd.DataFrame({"portid": ["a", "b"], "portname": ["Shanghai (Yangshan)", "Shanghai"]})
    assert portwatch.match_hint("Shanghai|Yangshan", cand2)[0] == "b"
    assert portwatch.match_hint("Nowhere", cand) is None


def test_weather_daily_to_frame():
    payload = {"latitude": 1.0, "longitude": 2.0,
               "daily": {"time": ["2024-01-01"], "precipitation_sum": [3.2], "temperature_2m_max": [30.0]}}
    df = weather.daily_to_frame(payload, "HNI")
    assert df.loc[0, "entity_id"] == "HNI" and df.loc[0, "date"] == dt.date(2024, 1, 1)


def test_start_date_uses_revision_lookback():
    wm = dt.date(2024, 6, 30)
    assert start_date_for("portwatch_ports", wm, full=False) == dt.date(2024, 5, 31)
    assert start_date_for("portwatch_ports", wm, full=True) == dt.date(2019, 1, 1)
    assert start_date_for("weather", None, full=False) == dt.date(2022, 1, 1)
