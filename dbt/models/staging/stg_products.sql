-- weight_kg thiếu -> điền median theo subcategory (weight_imputed = true)
with p as (
    select * from {{ gen('products') }}
    qualify row_number() over (partition by sku order by updated_at desc, _batch_date desc) = 1
),
med as (select subcategory, median(weight_kg) as w from p where weight_kg is not null group by 1)
select p.sku, p.product_name, p.category, p.subcategory, p.brand, p.supplier_id, p.origin_country,
       p.unit_cost_usd, p.list_price_vnd,
       coalesce(p.weight_kg, med.w) as weight_kg,
       p.weight_kg is null as weight_imputed,
       p.length_cm, p.width_cm, p.height_cm, p.length_cm * p.width_cm * p.height_cm as volume_cm3,
       p.is_fragile, p.is_bulky, p.launch_date, p.updated_at
from p left join med using (subcategory)
