-- z-score: (TB 7 ngày - TB 365 ngày trước) / SD 365 ngày trước (chỉ dùng dữ liệu quá khứ)
with p as (
    select entity_id as port_code, cast(date as date) as date, cast(portcalls as double) as portcalls,
           cast(portcalls_container as double) as portcalls_container,
           cast(import as double) as import_volume, cast(export as double) as export_volume
    from {{ ref('stg_portwatch_ports') }}
),
w as (
    select *,
           avg(portcalls) over (partition by port_code order by date range between interval 6 day preceding and current row) as portcalls_7d_avg,
           avg(portcalls) over (partition by port_code order by date range between interval 365 day preceding and interval 1 day preceding) as m365,
           stddev_samp(portcalls) over (partition by port_code order by date range between interval 365 day preceding and interval 1 day preceding) as s365,
           count(portcalls) over (partition by port_code order by date range between interval 365 day preceding and interval 1 day preceding) as n365
    from p
)
select port_code, date, cast(strftime(date, '%Y%m%d') as integer) as date_key, portcalls, portcalls_container,
       import_volume, export_volume, portcalls_7d_avg,
       case when n365 >= 90 and s365 > 0 then least(6, greatest(-6, (portcalls_7d_avg - m365) / s365)) end as portcalls_z
from w
where port_code in (select port_code from {{ ref('dim_port') }})
