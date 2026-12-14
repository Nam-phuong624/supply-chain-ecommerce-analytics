select return_id, order_id, {{ clean_sku('sku') }} as sku, qty, return_reason, requested_date, received_date,
       cast(refund_vnd as double) as refund_vnd, return_status
from {{ ref('stg_returns') }}
where order_id in (select order_id from {{ ref('stg_orders') }})
