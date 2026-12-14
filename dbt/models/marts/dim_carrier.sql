select carrier_code, carrier_name, carrier_type, service_levels from {{ refcsv('carriers') }}
union all
select 'UNKNOWN', 'Không xác định (thiếu dữ liệu)', 'unknown', null
