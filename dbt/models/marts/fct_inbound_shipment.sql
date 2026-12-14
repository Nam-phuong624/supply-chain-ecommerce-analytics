-- GSCPI as-of booking: tháng M công bố/dùng được từ ngày 6 của tháng M+1
with s as (select * from {{ ref('stg_inbound_shipments') }}),
g as (select cast(date as date) as month_start, gscpi from {{ ref('stg_gscpi') }})
select s.shipment_id, s.po_id, s.supplier_id, s.mode, s.lane_id, s.ocean_carrier_code, s.container_type, s.teu,
       s.origin_port_code, s.dest_port_code, s.dest_warehouse_id, s.booking_date, s.etd_planned, s.atd,
       s.eta_planned, s.ata_port, s.discharge_date, s.customs_release_date, s.wh_arrival_date,
       cast(date_diff('day', s.atd, s.ata_port) as double) as ocean_transit_days,
       cast(date_diff('day', s.eta_planned, s.ata_port) as double) as eta_delay_days,
       cast(date_diff('day', s.ata_port, s.customs_release_date) as double) as port_dwell_days,
       cast(date_diff('day', s.booking_date, s.wh_arrival_date) as double) as booking_to_wh_days,
       s.freight_cost_usd,
       case when s.teu > 0 then s.freight_cost_usd / s.teu end as freight_cost_per_teu_usd,
       s.surcharge_usd,
       (select g.gscpi from g
         where g.month_start <= date_trunc('month', s.booking_date - interval 5 day) - interval 1 month
         order by g.month_start desc limit 1) as gscpi_at_booking,
       s.shipment_status, s.is_currency_fixed
from s
