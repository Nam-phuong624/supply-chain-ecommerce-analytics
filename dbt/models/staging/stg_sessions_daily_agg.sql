select * exclude (_batch_date)
from {{ gen('sessions_daily_agg') }}
qualify row_number() over (partition by session_date, channel, device, category, region order by _batch_date desc) = 1
