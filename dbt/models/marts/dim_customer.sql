with c as (select * from {{ ref('stg_customers') }}),
o as (select * from {{ ref('fct_order') }} where not is_cancelled),
first_o as (
    select customer_id, order_id, order_date
    from o qualify row_number() over (partition by customer_id order by order_ts_local, order_id) = 1
),
agg as (
    select customer_id, count(*) as lifetime_orders, sum(gmv_vnd) as lifetime_gmv_vnd,
           min(order_date) as first_order_date, max(order_date) as last_order_date
    from o group by 1
),
cut as (select max(order_date) as d from {{ ref('fct_order') }}),
fp as (select order_id, is_on_time, is_damaged from {{ ref('fct_parcel') }})
select c.customer_id, c.customer_since, c.province_code, c.district_type, c.acquisition_channel, c.is_member,
       agg.first_order_date, coalesce(agg.lifetime_orders, 0) as lifetime_orders,
       coalesce(agg.lifetime_gmv_vnd, 0) as lifetime_gmv_vnd,
       date_trunc('month', agg.first_order_date)::date as cohort_month,
       not fp.is_on_time as first_order_is_late,
       fp.is_damaged as first_order_is_damaged,
       agg.last_order_date,
       date_diff('day', agg.last_order_date, cut.d) as days_since_last_order
from c
cross join cut
left join agg using (customer_id)
left join first_o using (customer_id)
left join fp on fp.order_id = first_o.order_id
