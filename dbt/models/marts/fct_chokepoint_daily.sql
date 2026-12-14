with c as (
    select entity_id as chokepoint_code, cast(date as date) as date, cast(n_total as double) as n_total,
           cast(n_container as double) as n_container, cast(capacity as double) as capacity
    from {{ ref('stg_portwatch_chokepoints') }}
),
base as (
    select chokepoint_code, avg(n_total) as b from c
    where date between date '2023-01-01' and date '2023-10-31' group by 1
)
select c.chokepoint_code, c.date, cast(strftime(c.date, '%Y%m%d') as integer) as date_key,
       c.n_total, c.n_container, c.capacity,
       avg(c.n_total) over (partition by c.chokepoint_code order by c.date range between interval 6 day preceding and current row) as n_total_7d_avg,
       avg(c.n_total) over (partition by c.chokepoint_code order by c.date range between interval 13 day preceding and current row) / nullif(base.b, 0) - 1 as pct_vs_2023_baseline
from c left join base using (chokepoint_code)
where c.chokepoint_code in (select chokepoint_code from {{ ref('dim_chokepoint') }})
