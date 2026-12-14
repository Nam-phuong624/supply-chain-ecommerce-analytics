-- GMV đơn khớp tổng dòng hàng trong 1% (chênh lệch chỉ đến từ dòng bị cách ly).
select o.gmv, i.line_total
from (select sum(gmv_vnd) as gmv from {{ ref('fct_order') }}) o
cross join (select sum(line_amount_vnd) as line_total from {{ ref('fct_order_item') }}) i
where abs(o.gmv - i.line_total) > 0.01 * o.gmv
