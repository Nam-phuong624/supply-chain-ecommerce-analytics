select * exclude (_batch_date)
from {{ gen('inventory_daily') }}
qualify row_number() over (partition by snapshot_date, warehouse_id, sku order by _batch_date desc) = 1
