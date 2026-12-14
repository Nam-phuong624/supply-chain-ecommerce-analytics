import datetime as dt

import pandas as pd
import pytest

from logipulse.ingest import weather
from logipulse.ingest.http import SourceError
from logipulse.io.lake import read_folder, upsert_by_year


def test_weather_with_no_data_at_all_raises_source_error(monkeypatch):
    monkeypatch.setattr(weather, "get_json", lambda url, params=None: {"daily": {"time": []}})
    with pytest.raises(SourceError):
        weather.fetch(dt.date(2024, 1, 1), pd.Timestamp("2024-01-10"), today=dt.date(2024, 1, 10))


@pytest.mark.parametrize("seed_first", [False, True])
def test_upsert_stats_count_unique_keys(tmp_path, seed_first):
    key = ["entity_id", "date"]
    day = dt.date(2024, 1, 2)
    if seed_first:
        upsert_by_year(tmp_path, pd.DataFrame(
            {"date": [dt.date(2024, 1, 1)], "entity_id": "X", "_ingested_at": pd.Timestamp("2024-01-02")}), key)
    batch = pd.DataFrame({"date": [day, day], "entity_id": "X", "_ingested_at": pd.Timestamp("2024-01-03")})
    stats = upsert_by_year(tmp_path, batch, key)
    assert stats["inserted"] == 1 and stats["updated"] == 0
    assert len(read_folder(tmp_path)) == 1 + seed_first
