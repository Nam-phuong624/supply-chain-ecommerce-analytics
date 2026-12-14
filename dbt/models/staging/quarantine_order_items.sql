select order_id, item_no, {{ clean_sku('sku') }} as sku, sku as sku_raw, qty, unit_price_vnd, discount_vnd,
       item_status, 'non_positive_qty' as quarantine_reason
from {{ gen('order_items') }}
where qty <= 0 or qty is null
