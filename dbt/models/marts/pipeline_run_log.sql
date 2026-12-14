-- 1 dòng / lần chạy (ghi bởi run.py generate/pipeline vào <lake>/_meta/pipeline_run_log)
{% if var('has_runlog', true) %}
select run_id, started_at, finished_at, status, "trigger", ops_cutoff_date, rows_ingested, rows_generated, steps
from read_parquet('{{ var("lake_root") }}/_meta/pipeline_run_log/*.parquet', union_by_name = true)
qualify row_number() over (partition by run_id order by finished_at desc nulls last) = 1
{% else %}
select null::varchar as run_id, null::timestamp as started_at, null::timestamp as finished_at, null::varchar as status,
       null::varchar as "trigger", null::date as ops_cutoff_date, null::bigint as rows_ingested,
       null::bigint as rows_generated, null::varchar as steps
where false
{% endif %}
