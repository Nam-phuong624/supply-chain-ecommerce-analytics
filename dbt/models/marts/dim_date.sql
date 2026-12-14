select cast(strftime(c.date, '%Y%m%d') as integer) as date_key,
       c.date,
       year(c.date) as year, quarter(c.date) as quarter, month(c.date) as month,
       'Tháng ' || cast(month(c.date) as varchar) as month_name,
       weekofyear(c.date) as iso_week,
       isodow(c.date) as day_of_week,
       isodow(c.date) >= 6 as is_weekend,
       c.is_vn_holiday, c.is_tet_period, c.campaign_code,
       strftime(c.date, '%Y-%m') as year_month,
       date_trunc('month', c.date)::date as month_start
from {{ ref('int_calendar') }} c
