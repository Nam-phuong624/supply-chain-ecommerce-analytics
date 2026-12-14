select c.chokepoint_code, c.chokepoint_name, m.portwatch_id, c.is_critical = 1 as is_critical
from {{ refcsv('chokepoints') }} c
left join (select entity_code as entity_id, portwatch_id from {{ refcsv('portwatch_id_map') }} where entity_type = 'chokepoint') m
  on m.entity_id = c.chokepoint_code
