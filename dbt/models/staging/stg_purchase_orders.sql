select * exclude (_batch_date), _batch_date
from {{ gen('purchase_orders') }}
qualify row_number() over (partition by po_id order by updated_at desc, _batch_date desc) = 1
