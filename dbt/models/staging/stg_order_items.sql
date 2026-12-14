-- SKU chuẩn hóa; dòng qty <= 0 bị cách ly sang staging.quarantine_order_items
select order_id, item_no, {{ clean_sku('sku') }} as sku, sku as sku_raw, qty, unit_price_vnd, discount_vnd, item_status
from {{ gen('order_items') }}
where qty > 0
qualify row_number() over (partition by order_id, item_no order by _batch_date desc) = 1
