{# Dùng đúng tên schema cấu hình (staging/intermediate/marts), không ghép tiền tố target schema #}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- if custom_schema_name is none -%}{{ target.schema }}{%- else -%}{{ custom_schema_name | trim }}{%- endif -%}
{%- endmacro %}
