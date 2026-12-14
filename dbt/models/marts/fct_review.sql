select r.review_id, r.order_id, r.customer_id, r.rating, r.review_date,
       not p.is_on_time as is_late_order, p.is_damaged as is_damaged_order, r.review_tags
from {{ ref('stg_reviews') }} r
left join {{ ref('fct_parcel') }} p using (order_id)
where r.order_id in (select order_id from {{ ref('stg_orders') }})
