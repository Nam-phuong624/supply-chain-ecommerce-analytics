with p as (select * from {{ ref('stg_parcels') }}),
o as (select order_id, order_ts_local, promised_delivery_date from {{ ref('stg_orders') }}),
ofd as (
    select parcel_id, cast(max(event_ts_local) as date) as out_for_delivery_date
    from {{ ref('stg_parcel_events') }} where event_type = 'OUT_FOR_DELIVERY' group by 1
),
w as (select entity_id as province_code, date, precipitation_sum from {{ ref('stg_weather') }})
select p.parcel_id, p.order_id, p.carrier_code, p.service_level, p.warehouse_id, p.is_cross_warehouse,
       p.dest_province_code, p.zone, p.distance_km, p.weight_kg,
       cast(p.shipping_cost_vnd as double) as shipping_cost_vnd, cast(p.cod_amount_vnd as double) as cod_amount_vnd,
       o.order_ts_local, p.packed_ts_local, p.handover_ts_local, ofd.out_for_delivery_date,
       p.first_attempt_ts_local, p.delivered_ts_local,
       cast(p.delivered_ts_local as date) as delivered_date,
       o.promised_delivery_date, p.attempts, p.parcel_status, p.fail_reason, p.is_damaged,
       date_diff('second', o.order_ts_local, p.delivered_ts_local) / 3600.0 as order_to_delivery_hours,
       date_diff('second', p.handover_ts_local, p.delivered_ts_local) / 3600.0 as last_mile_hours,
       case when p.delivered_ts_local is null then null
            else cast(p.delivered_ts_local as date) <= o.promised_delivery_date end as is_on_time,
       case when p.delivered_ts_local is null then null
            else greatest(0, date_diff('day', o.promised_delivery_date, cast(p.delivered_ts_local as date))) end as days_late,
       w.precipitation_sum as rain_mm_delivery_day,
       p.carrier_imputed, p.weight_imputed
from p
join o using (order_id)
left join ofd using (parcel_id)
left join w on w.province_code = p.dest_province_code and w.date = ofd.out_for_delivery_date
