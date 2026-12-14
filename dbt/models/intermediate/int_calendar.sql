-- Lịch ngày 2019-01-01 .. (ngày đơn cuối + 60): lễ, Tết, chiến dịch công bố (ưu tiên giảm giá cao nhất khi trùng)
with bounds as (
    select coalesce(max(order_date), current_date) + 60 as d_max from {{ ref('stg_orders') }}
),
days as (
    select cast(d as date) as date
    from bounds, range(date '2019-01-01', bounds.d_max + 1, interval 1 day) t(d)
),
tet as (select year, cast(tet_date as date) as tet_date from {{ refcsv('tet_dates') }}),
camp as (select * from {{ refcsv('campaigns') }}),
cand as (
    select d.date, 'DD' || lpad(cast(month(d.date) as varchar), 2, '0') as campaign_code
    from days d where month(d.date) = day(d.date)
    union all
    select d.date, 'BLACKFRI' from days d
    where month(d.date) = 11
      and d.date = (date_trunc('month', d.date)::date
                    + cast(((4 - isodow(date_trunc('month', d.date)::date)) + 7) % 7 as integer) + 22)
    union all
    select d.date, 'PRETET' from days d join tet t on d.date between t.tet_date - 21 and t.tet_date - 8
    union all
    select d.date, 'TETOFF' from days d join tet t on d.date between t.tet_date - 2 and t.tet_date + 4
    union all
    select d.date, 'PAYDAY' from days d where day(d.date) in (15, 25)
),
best as (
    select c.date, c.campaign_code
    from cand c join camp using (campaign_code)
    qualify row_number() over (partition by c.date order by camp.discount_pct desc, c.campaign_code) = 1
),
hol as (
    select d.date from days d join {{ refcsv('fixed_holidays') }} h
      on month(d.date) = h.month and day(d.date) = h.day
    union
    select d.date from days d join tet t on d.date between t.tet_date - 1 and t.tet_date + 3
),
tetoff as (select distinct d.date from days d join tet t on d.date between t.tet_date - 2 and t.tet_date + 4)
select d.date,
       b.campaign_code,
       d.date in (select date from hol) as is_vn_holiday,
       d.date in (select date from tetoff) as is_tet_period
from days d left join best b using (date)
