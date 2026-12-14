select warehouse_id, warehouse_name, province_code, region, cast(lat as double) as lat, cast(lon as double) as lon,
       cast(daily_capacity_orders as integer) as daily_capacity_orders, inbound_port_codes,
       cast(opened_date as date) as opened_date
from {{ refcsv('warehouses') }}
