-- CDC: giữ phiên bản mới nhất theo updated_at (bản sao y hệt bị loại); chuẩn hóa giờ & tỉnh
with o as (
    select * from {{ gen('orders') }}
    qualify row_number() over (partition by order_id order by updated_at desc, _batch_date desc) = 1
)
select o.order_id, o.customer_id, o.order_ts_raw,
       {{ to_vn_ts('o.order_ts_raw') }} as order_ts_local,
       cast({{ to_vn_ts('o.order_ts_raw') }} as date) as order_date,
       o.channel, o.device, o.campaign_code, o.payment_method,
       o.ship_to_province_raw, lk.province_code as ship_to_province_code, lk.kind as province_raw_kind,
       o.ship_to_district_type, o.warehouse_id, o.service_level, o.promised_delivery_date,
       o.subtotal_vnd, o.discount_vnd, o.shipping_fee_vnd, o.total_vnd,
       o.order_status, o.cancel_reason, o.updated_at, o._batch_date
from o
left join {{ ref('stg_province_lookup') }} lk on lk.raw_value = trim(o.ship_to_province_raw)
