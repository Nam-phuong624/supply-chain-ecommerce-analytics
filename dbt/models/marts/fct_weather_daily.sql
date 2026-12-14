select entity_id as province_code, cast(date as date) as date, cast(strftime(cast(date as date), '%Y%m%d') as integer) as date_key,
       cast(precipitation_sum as double) as precipitation_mm, cast(rain_sum as double) as rain_mm,
       cast(temperature_2m_max as double) as temp_max_c, cast(temperature_2m_min as double) as temp_min_c,
       cast(wind_speed_10m_max as double) as wind_max_kmh, cast(weather_code as integer) as weather_code,
       precipitation_sum >= 30 as is_heavy_rain
from {{ ref('stg_weather') }}
where precipitation_sum is not null
