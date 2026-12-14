select supplier_id, supplier_name, country_code, supply_mode, origin_port_code, default_lane_id,
       production_lead_days, on_time_ready_rate, payment_terms, incoterm
from {{ ref('stg_suppliers') }}
