with o as (select * from {{ ref('stg_orders') }}),
c as (select * from {{ ref('int_order_costs') }}),
b as (
    select o.*, c.* exclude (order_id),
           cast(o.subtotal_vnd - o.discount_vnd as double) as gmv,
           row_number() over (partition by o.customer_id order by o.order_ts_local, o.order_id) = 1 as is_first_order,
           hour(o.order_ts_local) * 60 + minute(o.order_ts_local) + second(o.order_ts_local) / 60.0 - {{ var('warehouse_cutoff_hour') }} * 60 as mfc
    from o join c using (order_id)
),
x as (
    select *,
           case when order_status = 'cancelled' then 0
                when order_status = 'failed_delivery' then 0
                else gmv + shipping_fee_vnd - refund_vnd end as net_rev,
           pick_pack_vnd + last_mile_cost_vnd + payment_fee_vnd + cod_fee_vnd + return_cost_vnd as cts
    from b
)
select order_id,
       cast(strftime(order_date, '%Y%m%d') as integer) as order_date_key,
       order_ts_local, order_date, customer_id, channel, campaign_code, payment_method,
       ship_to_province_code, ship_to_district_type, warehouse_id, service_level, promised_delivery_date,
       order_status, cancel_reason, items_count, units,
       cast(subtotal_vnd as double) as subtotal_vnd, cast(discount_vnd as double) as discount_vnd,
       cast(shipping_fee_vnd as double) as shipping_fee_vnd, gmv as gmv_vnd,
       order_status = 'cancelled' as is_cancelled, is_returned, is_first_order, device,
       hour(order_ts_local) as order_hour_local,
       mfc as minutes_from_cutoff, mfc >= 0 as is_after_cutoff,
       cast(cogs_vnd as double) as cogs_vnd, cast(landed_freight_vnd as double) as landed_freight_vnd,
       cast(pick_pack_vnd as double) as pick_pack_vnd, cast(last_mile_cost_vnd as double) as last_mile_cost_vnd,
       cast(payment_fee_vnd as double) as payment_fee_vnd, cast(cod_fee_vnd as double) as cod_fee_vnd,
       cast(return_cost_vnd as double) as return_cost_vnd, cast(refund_vnd as double) as refund_vnd,
       cast(cts as double) as cost_to_serve_vnd,
       cast(net_rev as double) as net_revenue_vnd,
       cast(net_rev - cogs_vnd - landed_freight_vnd - cts as double) as contribution_margin_vnd
from x
