-- Đẳng thức chi phí của đơn (chặn ở mọi lần build, không chỉ lúc nghiệm thu). Sai số làm tròn cho phép 1 VND.
select order_id
from {{ ref('fct_order') }}
where abs(contribution_margin_vnd - (net_revenue_vnd - cogs_vnd - landed_freight_vnd - cost_to_serve_vnd)) > 1
   or abs(cost_to_serve_vnd - (pick_pack_vnd + last_mile_cost_vnd + payment_fee_vnd + cod_fee_vnd + return_cost_vnd)) > 1
   or (is_cancelled and (net_revenue_vnd <> 0 or cogs_vnd <> 0))
