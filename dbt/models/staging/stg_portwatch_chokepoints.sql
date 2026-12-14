-- Vĩ mô thật: giữ vintage mới nhất theo (entity_id, date)
select * from {{ raw('portwatch_chokepoints') }}
qualify row_number() over (partition by entity_id, date order by _ingested_at desc) = 1
