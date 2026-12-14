with src as (select * from {{ gen('customers') }}),
latest as (
    select * from src
    qualify row_number() over (partition by customer_id order by updated_at desc, _batch_date desc) = 1
)
select c.customer_id, c.customer_since, c.province_raw, lk.province_code, lk.kind as province_raw_kind,
       c.district_type, c.acquisition_channel, c.is_member, c.updated_at, c._batch_date
from latest c
left join {{ ref('stg_province_lookup') }} lk on lk.raw_value = trim(c.province_raw)
