select p.port_code, p.port_name, p.country_iso3, p.role, m.portwatch_id,
       cast(p.lat as double) as lat, cast(p.lon as double) as lon
from {{ refcsv('ports') }} p
left join (select entity_code as entity_id, portwatch_id from {{ refcsv('portwatch_id_map') }} where entity_type = 'port') m
  on m.entity_id = p.port_code
