select session_date, cast(strftime(session_date, '%Y%m%d') as integer) as date_key, channel, device, category, region,
       sessions, product_views, stockout_views, add_to_cart, checkout_start, orders_placed,
       avg_shipping_fee_shown_vnd, avg_promised_days_shown
from {{ ref('stg_sessions_daily_agg') }}
