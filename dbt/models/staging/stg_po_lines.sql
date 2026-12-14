-- po_lines được phát lại khi nhận hàng: giữ phiên bản mới nhất (ưu tiên bản đã có qty_received)
select * exclude (_batch_date), _batch_date
from {{ gen('po_lines') }}
qualify row_number() over (partition by po_id, line_no
                           order by _batch_date desc, (qty_received is not null) desc) = 1
