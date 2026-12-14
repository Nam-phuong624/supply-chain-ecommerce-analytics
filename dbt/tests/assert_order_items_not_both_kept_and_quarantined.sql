-- Một dòng đơn chỉ được nằm ở stg_order_items HOẶC quarantine_order_items, và không lặp trong vùng cách ly.
select order_id, item_no, 'both' as problem
from {{ ref('quarantine_order_items') }}
semi join {{ ref('stg_order_items') }} using (order_id, item_no)
union all
select order_id, item_no, 'duplicated_in_quarantine'
from {{ ref('quarantine_order_items') }}
group by order_id, item_no
having count(*) > 1
