select l.po_id, l.line_no, l.sku, po.supplier_id, po.warehouse_id, po.po_date, po.po_status,
       l.qty_ordered, l.qty_shipped, l.qty_received,
       case when po.currency = 'USD' then l.unit_cost else l.unit_cost / {{ var('fx_rate_usd_vnd') }} end as unit_cost_usd,
       case when l.qty_received is not null and l.qty_ordered > 0 then l.qty_received * 1.0 / l.qty_ordered end as fill_rate,
       po.requested_ready_date, po.actual_ready_date
from {{ ref('stg_po_lines') }} l
join {{ ref('stg_purchase_orders') }} po using (po_id)
