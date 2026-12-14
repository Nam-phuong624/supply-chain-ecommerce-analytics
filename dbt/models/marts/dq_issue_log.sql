-- Nhật ký lỗi dữ liệu phát hiện được ở lớp staging (1 dòng / bảng nguồn x khóa x loại lỗi)
{% set prov_tables = [('customers', 'customer_id', 'province_raw'),
                      ('orders', 'order_id', 'ship_to_province_raw'),
                      ('parcels', 'parcel_id', 'dest_province_raw')] %}
with lk as (select * from {{ ref('stg_province_lookup') }}),
issues as (
    -- duplicate_record: cùng khóa có >= 2 dòng giống hệt nhau
    select 'orders' as source_table, order_id as record_key, 'duplicate_record' as defect_type,
           null as column_name, 'dropped' as action
    from {{ gen('orders') }} t group by order_id having count(*) > count(distinct t)
    {% for tbl in ['parcel_events', 'inbound_events'] %}
    union all
    select '{{ tbl }}', event_id, 'duplicate_record', null, 'dropped'
    from {{ gen(tbl) }} group by event_id having count(*) > 1
    {% endfor %}

    -- tên tỉnh cũ / biến thể
    {% for tbl, key, col in prov_tables %}
    union all
    select distinct '{{ tbl }}', t.{{ key }},
           case lk.kind when 'alias' then 'province_alias_variant' else 'legacy_province_name' end,
           '{{ col }}', 'fixed'
    from {{ gen(tbl) }} t join lk on lk.raw_value = trim(t.{{ col }})
    where lk.kind in ('legacy', 'alias', 'legacy_unchanged')
    {% endfor %}

    -- timestamp thiếu múi giờ
    {% for tbl in ['parcel_events', 'inbound_events'] %}
    union all
    select distinct '{{ tbl }}', event_id, 'timestamp_missing_tz', 'event_ts_raw', 'fixed'
    from {{ gen(tbl) }} where {{ has_no_tz('event_ts_raw') }}
    {% endfor %}

    -- sự kiện sai thứ tự
    union all
    select 'parcel_events', event_id, 'out_of_order_event', 'event_ts_raw', 'fixed'
    from {{ ref('stg_parcel_events') }} where is_out_of_order

    -- qty <= 0
    union all
    select distinct 'order_items', order_id || '|' || cast(item_no as varchar), 'non_positive_qty', 'qty', 'quarantined'
    from {{ gen('order_items') }} where qty <= 0

    -- thiếu khối lượng
    union all
    select distinct 'products', sku, 'missing_weight', 'weight_kg', 'imputed'
    from {{ gen('products') }} where weight_kg is null
    union all
    select distinct 'parcels', parcel_id, 'missing_weight', 'weight_kg', 'imputed'
    from {{ gen('parcels') }} where weight_kg is null

    -- SKU sai định dạng
    union all
    select distinct 'order_items', order_id || '|' || cast(item_no as varchar), 'sku_format', 'sku', 'fixed'
    from {{ gen('order_items') }} where not regexp_full_match(sku, 'SKU-[0-9]{5}')

    -- tiền tệ sai
    union all
    select distinct 'inbound_shipments', shipment_id, 'currency_mismatch', 'freight_cost', 'fixed'
    from {{ gen('inbound_shipments') }}
    where freight_currency = 'USD' and teu > 0 and freight_cost / teu > 20000

    -- thiếu hãng vận chuyển
    union all
    select distinct 'parcels', parcel_id, 'missing_carrier', 'carrier_code', 'imputed'
    from {{ gen('parcels') }} where carrier_code is null
)
select md5(source_table || '|' || record_key || '|' || defect_type) as issue_id,
       source_table, record_key, defect_type, column_name, action,
       cast(now() as timestamp) as detected_at
from issues
qualify row_number() over (partition by source_table, record_key, defect_type order by column_name) = 1
