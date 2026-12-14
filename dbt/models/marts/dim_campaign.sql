select campaign_code, campaign_name, campaign_type, cast(discount_pct as double) as discount_pct,
       rule, cast(active_days as integer) as active_days
from {{ refcsv('campaigns') }}
