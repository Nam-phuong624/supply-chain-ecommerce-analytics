select * exclude (_batch_date)
from {{ gen('suppliers') }}
qualify row_number() over (partition by supplier_id order by _batch_date desc) = 1
