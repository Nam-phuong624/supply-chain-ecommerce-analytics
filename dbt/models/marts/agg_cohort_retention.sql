-- Cohort theo tháng đơn đầu tiên (đơn không hủy); nhóm theo trải nghiệm đơn đầu (trễ / đúng hạn)
with o as (select customer_id, order_date, gmv_vnd from {{ ref('fct_order') }} where not is_cancelled),
cust as (
    select customer_id, cohort_month, first_order_is_late from {{ ref('dim_customer') }} where cohort_month is not null
),
cut as (select date_trunc('month', max(order_date))::date as m from o),
act as (
    select o.customer_id,
           date_diff('month', cust.cohort_month, date_trunc('month', o.order_date)::date) as months_since_first,
           sum(o.gmv_vnd) as gmv
    from o join cust using (customer_id) group by 1, 2
),
groups as (
    select customer_id, cohort_month, 'all' as cohort_group from cust
    union all
    select customer_id, cohort_month, case when first_order_is_late then 'first_late' else 'first_on_time' end
    from cust where first_order_is_late is not null
),
sizes as (select cohort_month, cohort_group, count(*) as cohort_size from groups group by 1, 2),
grid as (
    select s.cohort_month, s.cohort_group, s.cohort_size, cast(m.k as integer) as months_since_first
    from sizes s, cut, range(0, 120) m(k)
    where date_add(s.cohort_month, interval (m.k) month) <= cut.m
),
a as (
    select g.cohort_month, g.cohort_group, a.months_since_first,
           count(distinct a.customer_id) as active_customers, sum(a.gmv) as gmv_vnd
    from groups g join act a using (customer_id) group by 1, 2, 3
)
select grid.cohort_month, grid.cohort_group, grid.months_since_first, grid.cohort_size,
       coalesce(a.active_customers, 0) as active_customers,
       coalesce(a.active_customers, 0) * 1.0 / grid.cohort_size as retention_rate,
       coalesce(a.gmv_vnd, 0) as gmv_vnd
from grid left join a using (cohort_month, cohort_group, months_since_first)
