select province_code, province_name, province_name_ascii, region, serving_warehouse_id,
       cast(lat as double) as lat, cast(lon as double) as lon, cast(demand_weight as double) as demand_weight
from {{ refcsv('provinces') }}
