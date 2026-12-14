-- carrier thiếu -> 'UNKNOWN'; weight thiếu -> Σ qty*weight SKU (+0.1kg bao bì); tỉnh chuẩn hóa
with p as (
    select * from {{ gen('parcels') }}
    qualify row_number() over (partition by parcel_id order by updated_at desc, _batch_date desc) = 1
),
w as (
    -- gồm cả dòng bị cách ly (qty lỗi -> |qty|, tối thiểu 1) vì hàng vẫn được đóng gói
    select i.order_id, sum(greatest(abs(i.qty), 1) * pr.weight_kg) + 0.1 as est_weight
    from (select order_id, sku, qty, item_status from {{ ref('stg_order_items') }}
          union all
          select order_id, sku, qty, item_status from {{ ref('quarantine_order_items') }}) i
    join {{ ref('stg_products') }} pr using (sku)
    where i.item_status not in ('cancelled_stockout', 'cancelled_other')
    group by 1
),
med as (select median(weight_kg) as w from p where weight_kg is not null)
select p.parcel_id, p.order_id,
       coalesce(p.carrier_code, 'UNKNOWN') as carrier_code,
       p.carrier_code is null as carrier_imputed,
       p.service_level, p.warehouse_id, p.is_cross_warehouse,
       p.dest_province_raw, lk.province_code as dest_province_code, lk.kind as province_raw_kind,
       p.zone, p.distance_km,
       round(coalesce(p.weight_kg, w.est_weight, med.w), 2) as weight_kg,
       p.weight_kg is null as weight_imputed,
       p.cod_amount_vnd, p.shipping_cost_vnd,
       {{ to_vn_ts('p.packed_ts_raw') }} as packed_ts_local,
       {{ to_vn_ts('p.handover_ts_raw') }} as handover_ts_local,
       {{ to_vn_ts('p.first_attempt_ts_raw') }} as first_attempt_ts_local,
       {{ to_vn_ts('p.delivered_ts_raw') }} as delivered_ts_local,
       p.attempts, p.parcel_status, p.fail_reason, p.is_damaged, p.updated_at, p._batch_date
from p
left join {{ ref('stg_province_lookup') }} lk on lk.raw_value = trim(p.dest_province_raw)
left join w using (order_id)
cross join med
