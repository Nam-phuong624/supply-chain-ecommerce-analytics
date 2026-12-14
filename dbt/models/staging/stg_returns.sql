-- returns được phát lại khi đổi trạng thái: giữ trạng thái cuối
select * exclude (_batch_date)
from {{ gen('returns') }}
qualify row_number() over (
    partition by return_id
    order by case return_status when 'requested' then 1 when 'received' then 2 else 3 end desc, _batch_date desc) = 1
