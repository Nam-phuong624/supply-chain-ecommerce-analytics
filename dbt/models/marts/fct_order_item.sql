select i.order_id, i.item_no,
       cast(strftime(o.order_date, '%Y%m%d') as integer) as order_date_key,
       i.sku, i.qty, cast(i.unit_price_vnd as double) as unit_price_vnd, cast(i.discount_vnd as double) as discount_vnd,
       cast(i.qty * i.unit_price_vnd - i.discount_vnd as double) as line_amount_vnd,
       i.qty * p.unit_cost_usd as cogs_usd,
       i.item_status
from {{ ref('stg_order_items') }} i
join {{ ref('stg_orders') }} o using (order_id)
left join {{ ref('stg_products') }} p using (sku)
