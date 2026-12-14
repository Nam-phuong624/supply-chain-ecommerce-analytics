-- Khử trùng theo event_id; thiếu tz -> UTC+7; sai thứ tự (sớm hơn mốc trước theo event_seq) -> nội suy giữa 2 mốc kề
with e as (
    select event_id, parcel_id, event_type, event_ts_raw, hub_code, resource, published_date,
           cast(split_part(event_id, '-', 2) as integer) as event_seq,
           {{ to_vn_ts('event_ts_raw') }} as ts0,
           {{ has_no_tz('event_ts_raw') }} as tz_fixed
    from {{ gen('parcel_events') }}
    qualify row_number() over (partition by event_id order by published_date) = 1
),
f as (
    select *,
           max(ts0) over (partition by parcel_id order by event_seq rows between unbounded preceding and 1 preceding) as prev_max,
           lead(ts0) over (partition by parcel_id order by event_seq) as next_ts
    from e
),
g as (
    select *, prev_max is not null and ts0 < prev_max as is_out_of_order from f
)
select event_id, parcel_id, event_type, event_ts_raw,
       case
         when not is_out_of_order then ts0
         when next_ts is not null and next_ts > prev_max then prev_max + (next_ts - prev_max) / 2
         else prev_max + interval 1 minute
       end as event_ts_local,
       hub_code, resource, published_date, event_seq,
       tz_fixed or is_out_of_order as is_ts_corrected,
       is_out_of_order
from g
