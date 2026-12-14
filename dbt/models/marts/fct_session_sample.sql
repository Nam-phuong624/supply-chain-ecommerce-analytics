select session_id, session_ts_local, cast(session_ts_local as date) as session_date, customer_id, channel, device,
       region, category, viewed_sku, saw_stockout, cast(shipping_fee_shown_vnd as double) as shipping_fee_shown_vnd,
       promised_days_shown, reached_step, order_id
from {{ ref('stg_sessions_sample') }}
