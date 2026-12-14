-- currency_mismatch: cước ghi theo VND (x fx) nhưng freight_currency vẫn 'USD' -> chia fx
with s as (
    select * from {{ gen('inbound_shipments') }}
    qualify row_number() over (partition by shipment_id order by updated_at desc, _batch_date desc) = 1
)
select s.* exclude (freight_cost, _batch_date),
       s.freight_cost as freight_cost_raw,
       case
         when s.freight_currency = 'VND' then s.freight_cost / {{ var('fx_rate_usd_vnd') }}
         when s.teu > 0 and s.freight_cost / s.teu > 20000 then s.freight_cost / {{ var('fx_rate_usd_vnd') }}
         else s.freight_cost
       end as freight_cost_usd,
       (s.freight_currency = 'USD' and s.teu > 0 and s.freight_cost / s.teu > 20000) as is_currency_fixed,
       s._batch_date
from s
