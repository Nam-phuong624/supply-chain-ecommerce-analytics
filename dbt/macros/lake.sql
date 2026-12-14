{# Đọc lake Parquet và bảng tham chiếu CSV (đường dẫn tuyệt đối do run.py build truyền qua --vars) #}

{% macro gen(table) -%}
read_parquet('{{ var("lake_root") }}/generated/{{ table }}/**/*.parquet', union_by_name = true, hive_partitioning = false)
{%- endmacro %}

{% macro raw(source) -%}
read_parquet('{{ var("lake_root") }}/raw/{{ source }}/**/*.parquet', union_by_name = true, hive_partitioning = false)
{%- endmacro %}

{% macro refcsv(name) -%}
read_csv('{{ var("ref_root") }}/{{ name }}.csv', header = true, auto_detect = true)
{%- endmacro %}

{# Chuỗi ISO-8601 -> TIMESTAMP giờ VN naive. Có offset (+HH:MM/-HH:MM/Z) -> quy đổi; không offset -> hiểu là UTC. #}
{% macro to_vn_ts(col) -%}
(case
   when {{ col }} is null then null
   when length({{ col }}) = 19 then strptime({{ col }}, '%Y-%m-%dT%H:%M:%S') + interval 7 hour
   when substr({{ col }}, 20, 1) = 'Z' then strptime(substr({{ col }}, 1, 19), '%Y-%m-%dT%H:%M:%S') + interval 7 hour
   else strptime(substr({{ col }}, 1, 19), '%Y-%m-%dT%H:%M:%S')
        + to_minutes(cast(420 - (case when substr({{ col }}, 20, 1) = '-' then -1 else 1 end)
                     * (cast(substr({{ col }}, 21, 2) as integer) * 60 + cast(substr({{ col }}, 24, 2) as integer)) as bigint))
 end)
{%- endmacro %}

{% macro has_no_tz(col) -%}
(length({{ col }}) = 19)
{%- endmacro %}

{# Chuẩn hóa SKU: chữ hoa, bỏ mọi khoảng trắng #}
{% macro clean_sku(col) -%}
upper(regexp_replace({{ col }}, '\s+', '', 'g'))
{%- endmacro %}
