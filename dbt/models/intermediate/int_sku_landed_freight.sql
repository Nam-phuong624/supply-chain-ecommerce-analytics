-- Cước inbound (USD) phân bổ theo đơn vị nhận: lô biển = cước + phụ phí + hải quan + kéo container; xe tải = cước (VND->USD)
-- Đơn giá landed freight/đơn vị của SKU = bình quân gia quyền theo số đơn vị đã nhận (toàn lịch sử).
with r as (select cost_type, applies_to, cast(rate as double) as rate from {{ refcsv('cost_rates') }}),
s as (
    select sh.shipment_id, sh.po_id, sh.mode, sh.teu,
           coalesce(sh.freight_cost_usd, 0) + coalesce(sh.surcharge_usd, 0)
           + case when sh.mode <> 'truck' then
                 (select rate from r where cost_type = 'customs_brokerage')
               + (select rate from r where cost_type = 'inland_haulage') * sh.teu
               + (select rate from r where cost_type = 'port_storage') * sh.teu
                 * greatest(0, coalesce(date_diff('day', sh.ata_port, sh.customs_release_date), 0) - 3)
             else 0 end as total_freight_usd
    from {{ ref('stg_inbound_shipments') }} sh
    where sh.wh_arrival_date is not null
),
l as (
    select s.shipment_id, pl.sku, coalesce(pl.qty_received, pl.qty_shipped, pl.qty_ordered) as units, s.total_freight_usd
    from s join {{ ref('stg_po_lines') }} pl on pl.po_id = s.po_id
),
alloc as (
    select sku, units, total_freight_usd * units / nullif(sum(units) over (partition by shipment_id), 0) as freight_usd
    from l
)
select sku, sum(freight_usd) / nullif(sum(units), 0) as landed_freight_usd_per_unit, sum(units) as units_received
from alloc group by sku
