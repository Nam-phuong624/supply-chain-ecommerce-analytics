select sku, product_name, category, subcategory, brand, supplier_id, origin_country,
       unit_cost_usd, cast(list_price_vnd as double) as list_price_vnd, weight_kg, weight_imputed,
       volume_cm3, is_fragile, is_bulky, launch_date
from {{ ref('stg_products') }}
