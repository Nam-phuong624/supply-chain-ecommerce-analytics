-- Tra cứu mọi biến thể tên tỉnh -> province_code (34 tỉnh) + loại giá trị (clean | legacy | alias)
with p as (select * from {{ refcsv('provinces') }}),
l as (select * from {{ refcsv('province_legacy_map') }}),
a as (select * from {{ refcsv('province_aliases') }}),
u as (
    select province_name as raw_value, province_code, 'clean' as kind, 1 as prio from p
    union all select legacy_name, province_code, 'legacy', 2 from l where change_type = 'merged'
    union all select legacy_name_ascii, province_code, 'legacy', 2 from l where change_type = 'merged'
    union all select alias, province_code, 'alias', 3 from a
    union all select province_name_ascii, province_code, 'clean_ascii', 4 from p
    union all select legacy_name, province_code, 'legacy_unchanged', 5 from l where change_type <> 'merged'
    union all select legacy_name_ascii, province_code, 'legacy_unchanged', 5 from l where change_type <> 'merged'
)
select raw_value, province_code, kind
from u
qualify row_number() over (partition by raw_value order by prio) = 1
