"""q() phải trả cùng thứ tự dòng bất kể thứ tự vật lý trong warehouse (để mẫu/bootstrap tái lập được)."""
import duckdb
import pytest

from logipulse.analysis.db import q


@pytest.fixture
def con():
    c = duckdb.connect()
    c.execute("create table t as select * from (values (3, 'c'), (1, 'b'), (2, 'a'), (1, 'a')) v(k, s)")
    yield c
    c.close()


def _rows(df):
    return [tuple(r) for r in df.itertuples(index=False)]


@pytest.mark.parametrize("sql", [
    "select k, s from t",
    "select k, s from t group by all",
    "with x as (select *, row_number() over (order by s desc) n from t) select k, s from x  -- chỉ order trong window",
    "select k, s from t;",
])
def test_unordered_query_gets_canonical_order(con, sql):
    assert _rows(q(sql, con=con)) == [(1, "a"), (1, "b"), (2, "a"), (3, "c")]


def test_explicit_order_is_kept(con):
    assert q("select k from t order by k desc", con=con).k.tolist() == [3, 2, 1, 1]
    assert q("select k from t where k > ? order by k desc", [1], con=con).k.tolist() == [3, 2]


def test_parameters_still_bind_when_wrapped(con):
    assert q("select s from t where k = ?", [1], con=con).s.tolist() == ["a", "b"]
