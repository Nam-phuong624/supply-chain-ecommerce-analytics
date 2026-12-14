select * exclude (_batch_date)
from {{ gen('reviews') }}
qualify row_number() over (partition by review_id order by _batch_date desc) = 1
