select cast(date as date) as month_start, cast(gscpi as double) as gscpi,
       gscpi - lag(gscpi) over (order by date) as gscpi_mom_change
from {{ ref('stg_gscpi') }}
