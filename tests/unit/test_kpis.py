"""KPI chuẩn tính trên warehouse mini (2 năm) - kiểm tra định nghĩa và lọc theo năm."""
import duckdb
import pytest

from logipulse.analysis import kpis


@pytest.fixture(scope="module")
def table():
    con = duckdb.connect()
    con.execute("create schema marts")
    con.execute("""create table marts.fct_order as select * from (values
        (date '2024-03-01', 'c1', false, 100.0, false, 'delivered', 10.0, 50.0),
        (date '2024-04-01', 'c1', false, 300.0, true,  'returned',  20.0, -10.0),
        (date '2025-01-05', 'c2', true,  999.0, false, 'cancelled',  0.0,   0.0),
        (date '2025-02-05', 'c1', false, 200.0, false, 'delivered', 30.0,  40.0))
        v(order_date, customer_id, is_cancelled, gmv_vnd, is_returned, order_status,
          cost_to_serve_vnd, contribution_margin_vnd)""")
    con.execute("""create table marts.fct_parcel as select * from (values
        (timestamp '2024-03-01 08:00', 'delivered', true, 24.0),
        (timestamp '2024-04-01 08:00', 'returned_to_sender', null, null),
        (timestamp '2025-02-05 08:00', 'delivered', false, 72.0),
        (timestamp '2025-02-06 08:00', 'in_transit', null, null))
        v(order_ts_local, parcel_status, is_on_time, last_mile_hours)""")
    con.execute("create table marts.fct_review as select date '2024-03-05' as review_date, 4 as rating")
    con.execute("create table marts.fct_inventory_daily as select date '2024-03-05' as snapshot_date, true as is_stockout")
    con.execute("""create table marts.fct_inbound_shipment as select * from (values
        ('sea',   date '2024-01-01', date '2024-01-01', date '2024-01-21', 20.0, 3000.0, 2.0),
        ('truck', date '2024-01-01', date '2024-01-01', date '2024-01-03',  2.0,  100.0, 1.0))
        v(mode, atd, booking_date, ata_port, ocean_transit_days, freight_cost_usd, teu)""")
    con.execute("create table marts.fct_funnel_daily as select date '2024-03-01' as session_date, "
                "1000 as sessions, 25 as orders_placed")
    con.execute("create table marts.dim_customer as select * from (values (3), (1), (0)) v(lifetime_orders)")
    df = kpis.compute(con)
    con.close()
    return df.set_index(["kpi_name", "scope"])["value"]


def test_every_kpi_has_all_and_each_year(table):
    assert set(table.index.get_level_values(0)) == set(kpis.KPIS)
    assert set(table.index.get_level_values(1)) == {"all", "year=2024", "year=2025"}


@pytest.mark.parametrize(("name", "scope", "expected"), [
    ("orders_total", "all", 3), ("orders_total", "year=2025", 1),
    ("gmv_vnd_total", "all", 600), ("aov_vnd", "year=2024", 200),
    ("cancel_rate", "year=2025", 0.5),
    ("otd_rate", "all", 0.5), ("otd_rate", "year=2024", 1.0),
    ("failed_delivery_rate", "all", 1 / 3),           # kiện đang giao không vào mẫu số
    ("return_rate", "all", 1 / 3),                    # đơn hủy không vào mẫu số
    ("freight_cost_per_teu_usd", "all", 1500),        # không tính xe tải
    ("inbound_avg_ocean_transit_days", "all", 20),
    ("cost_to_serve_per_order_vnd", "all", 20),
    ("contribution_margin_total_vnd", "all", 80),
    ("session_conversion_rate", "all", 0.025),
    ("repeat_customer_rate", "all", 0.5),             # theo lifetime_orders
    ("repeat_customer_rate", "year=2024", 1.0),       # c1 có 2 đơn trong 2024
    ("repeat_customer_rate", "year=2025", 0.0),
])
def test_kpi_definitions(table, name, scope, expected):
    assert table[(name, scope)] == pytest.approx(expected)
