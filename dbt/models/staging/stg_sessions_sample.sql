select session_id, {{ to_vn_ts('session_ts_raw') }} as session_ts_local, customer_id, channel, device, region,
       category, viewed_sku, saw_stockout, shipping_fee_shown_vnd, promised_days_shown, reached_step, order_id
from {{ gen('sessions_sample') }}
qualify row_number() over (partition by session_id order by _batch_date desc) = 1
