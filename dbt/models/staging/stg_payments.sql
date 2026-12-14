select * exclude (_batch_date)
from {{ gen('payments') }}
qualify row_number() over (partition by order_id order by updated_at desc, _batch_date desc) = 1
