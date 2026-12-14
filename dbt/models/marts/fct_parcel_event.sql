select e.event_id, e.parcel_id, e.event_type, e.event_ts_local, e.hub_code, e.resource,
       cast(row_number() over (partition by e.parcel_id order by e.event_ts_local, e.event_seq) as integer) as event_seq,
       e.is_ts_corrected, e.published_date
from {{ ref('stg_parcel_events') }} e
where e.parcel_id in (select parcel_id from {{ ref('stg_parcels') }})
