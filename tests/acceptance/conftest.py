"""Fixtures dùng chung cho kiểm thử nghiệm thu. FILE KHÓA (LOCKED)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from acc_helpers import DB_PATH  # noqa: E402


@pytest.fixture(scope="session")
def mem():
    import duckdb
    con = duckdb.connect()
    yield con
    con.close()


@pytest.fixture(scope="session")
def wh():
    import duckdb
    assert DB_PATH.exists(), f"Thiếu warehouse {DB_PATH}"
    con = duckdb.connect(str(DB_PATH), read_only=True)
    yield con
    con.close()
