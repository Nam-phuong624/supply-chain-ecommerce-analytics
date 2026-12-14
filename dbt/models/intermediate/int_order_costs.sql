-- Chi phí phục vụ đơn (cost-to-serve) theo cost_rates.csv
{% set fx = var('fx_rate_usd_vnd') %}
with r as (select cost_type, applies_to, cast(rate as double) as rate from {{ refcsv('cost_rates') }}),
o as (select * from {{ ref('stg_orders') }}),
items as (
    select i.order_id,
           count(*) as items_count,
           sum(case when i.item_status not like 'cancelled%' then i.qty else 0 end) as units,
           sum(case when i.item_status not like 'cancelled%' then 1 else 0 end) as live_lines,
           sum(case when i.item_status not like 'cancelled%' then i.qty * p.unit_cost_usd else 0 end) as cogs_usd,
           sum(case when i.item_status not like 'cancelled%' then i.qty * coalesce(f.landed_freight_usd_per_unit, 0) else 0 end) as freight_usd
    from {{ ref('stg_order_items') }} i
    left join {{ ref('stg_products') }} p using (sku)
    left join {{ ref('int_sku_landed_freight') }} f using (sku)
    group by 1
),
rets as (
    select order_id, count(*) as n_returns, sum(coalesce(refund_vnd, 0)) as refund_vnd
    from {{ ref('stg_returns') }} group by 1
),
p as (select * from {{ ref('stg_parcels') }}),
pay as (select * from {{ ref('stg_payments') }})
select o.order_id,
       coalesce(items.items_count, 0) as items_count,
       coalesce(items.units, 0) as units,
       case when o.order_status = 'cancelled' then 0 else coalesce(items.cogs_usd, 0) * {{ fx }} end as cogs_vnd,
       case when o.order_status = 'cancelled' then 0 else coalesce(items.freight_usd, 0) * {{ fx }} end as landed_freight_vnd,
       case when p.parcel_id is null then 0
            else (select rate from r where cost_type = 'pick_pack' and applies_to = p.warehouse_id)
                 + (select rate from r where cost_type = 'pick_pack_extra_item') * greatest(coalesce(items.live_lines, 1) - 1, 0)
       end as pick_pack_vnd,
       case when p.parcel_id is null then 0
            else p.shipping_cost_vnd
                 + (select rate from r where cost_type = 'failed_attempt') * p.shipping_cost_vnd
                   * greatest(coalesce(p.attempts, 0) - case when p.parcel_status = 'delivered' then 1 else 0 end, 0)
                 + case when p.parcel_status = 'returned_to_sender'
                        then (select rate from r where cost_type = 'return_to_sender') * p.shipping_cost_vnd else 0 end
       end as last_mile_cost_vnd,
       case when pay.payment_status in ('captured', 'refunded', 'cod_collected') then coalesce(pay.payment_fee_vnd, 0) else 0 end as payment_fee_vnd,
       case when pay.payment_status = 'cod_collected' then coalesce(pay.cod_fee_vnd, 0) else 0 end as cod_fee_vnd,
       coalesce(rets.n_returns, 0) * (select rate from r where cost_type = 'customer_return_handling') as return_cost_vnd,
       coalesce(rets.refund_vnd, 0) as refund_vnd,
       coalesce(rets.n_returns, 0) > 0 as is_returned
from o
left join items using (order_id)
left join rets using (order_id)
left join p using (order_id)
left join pay using (order_id)
