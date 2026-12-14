select l.lane_id, l.origin_port_code, l.dest_port_code, l.origin_region,
       cast(l.base_transit_days as double) as base_transit_days,
       cast(l.transit_sd_days as double) as transit_sd_days,
       cast(l.base_cost_usd_per_teu as double) as base_cost_usd_per_teu,
       l.is_redsea_exposed = 1 as is_redsea_exposed,
       cast(l.sailings_per_week as integer) as sailings_per_week,
       regexp_replace(o.port_name, '\s*\(.*\)', '') || ' → ' || regexp_replace(d.port_name, '\s*\(.*\)', '') as lane_label
from {{ refcsv('lanes') }} l
join {{ refcsv('ports') }} o on o.port_code = l.origin_port_code
join {{ refcsv('ports') }} d on d.port_code = l.dest_port_code
