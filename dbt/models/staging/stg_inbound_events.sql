select event_id, shipment_id, event_type, event_ts_raw,
       {{ to_vn_ts('event_ts_raw') }} as event_ts_local,
       {{ has_no_tz('event_ts_raw') }} as is_ts_corrected,
       location_code, published_date,
       cast(split_part(event_id, '-', 2) as integer) as event_seq
from {{ gen('inbound_events') }}
qualify row_number() over (partition by event_id order by published_date) = 1
