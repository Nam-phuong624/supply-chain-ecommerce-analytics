with i as (select * from {{ ref('stg_inventory_daily') }})
select snapshot_date, cast(strftime(snapshot_date, '%Y%m%d') as integer) as date_key, warehouse_id, sku,
       on_hand_qty, reserved_qty, on_hand_qty - reserved_qty as available_qty, inbound_open_qty,
       received_qty, shipped_qty, backorder_qty,
       sum(shipped_qty) over w / 28.0 as avg_daily_demand_28d,
       case when sum(shipped_qty) over w > 0 then (on_hand_qty - reserved_qty) / (sum(shipped_qty) over w / 28.0) end as days_of_cover,
       on_hand_qty - reserved_qty <= 0 as is_stockout
from i
window w as (partition by warehouse_id, sku order by snapshot_date range between interval 27 day preceding and current row)
