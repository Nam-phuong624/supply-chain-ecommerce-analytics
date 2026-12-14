# DATA DICTIONARY — LogiPulse VN

> Tự sinh bởi `python run.py docs` từ `contracts/*.yml` (nguồn sự thật về schema). Không sửa tay.
> Dữ liệu vĩ mô (PortWatch, GSCPI, Open-Meteo) là **thật**; dữ liệu vận hành của LP Commerce là **giả lập** (công ty hư cấu).

## Mô hình sao (DuckDB schema `marts`)

### `dim_date`

Khóa chính: `date_key`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `date_key` | int | YYYYMMDD |
| `date` | date |  |
| `year` | int |  |
| `quarter` | int |  |
| `month` | int |  |
| `month_name` | string | Tháng 1..Tháng 12 |
| `iso_week` | int |  |
| `day_of_week` | int | 1=Thứ 2 ... 7=Chủ nhật |
| `is_weekend` | bool |  |
| `is_vn_holiday` | bool | Ngày lễ cố định + các ngày Tết (tet-1..tet+3) |
| `is_tet_period` | bool | Thuộc cửa sổ TETOFF |
| `campaign_code` | string | Chiến dịch có multiplier cao nhất trong ngày (null nếu không) |

### `dim_province`

Khóa chính: `province_code`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `province_code` | string |  |
| `province_name` | string |  |
| `region` | string | north \| central \| south |
| `serving_warehouse_id` | string |  |
| `lat` | float |  |
| `lon` | float |  |

### `dim_warehouse`

Khóa chính: `warehouse_id`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `warehouse_id` | string |  |
| `warehouse_name` | string |  |
| `province_code` | string |  |
| `region` | string |  |
| `lat` | float |  |
| `lon` | float |  |
| `daily_capacity_orders` | int |  |

### `dim_customer`

Khóa chính: `customer_id`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `customer_id` | string |  |
| `customer_since` | date |  |
| `province_code` | string | Đã chuẩn hóa về 34 tỉnh |
| `district_type` | string |  |
| `acquisition_channel` | string |  |
| `is_member` | bool |  |
| `first_order_date` | date |  |
| `lifetime_orders` | int | Số đơn không hủy |
| `lifetime_gmv_vnd` | float |  |
| `cohort_month` | date | Ngày đầu tháng của đơn đầu tiên (null nếu chưa mua) |
| `first_order_is_late` | bool | Đơn đầu tiên giao trễ (null nếu chưa giao xong) |
| `first_order_is_damaged` | bool |  |
| `last_order_date` | date |  |
| `days_since_last_order` | int | Tính tới ops_cutoff_date |

### `dim_supplier`

Khóa chính: `supplier_id`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `supplier_id` | string |  |
| `supplier_name` | string |  |
| `country_code` | string |  |
| `supply_mode` | string |  |
| `origin_port_code` | string |  |
| `default_lane_id` | string |  |

### `dim_product`

Khóa chính: `sku`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `sku` | string | Đã chuẩn hóa chữ hoa, không khoảng trắng |
| `product_name` | string |  |
| `category` | string |  |
| `subcategory` | string |  |
| `brand` | string |  |
| `supplier_id` | string |  |
| `origin_country` | string |  |
| `unit_cost_usd` | float |  |
| `list_price_vnd` | float |  |
| `weight_kg` | float | Đã điền khuyết (impute) nếu thiếu |
| `volume_cm3` | float |  |
| `is_fragile` | bool |  |
| `is_bulky` | bool |  |

### `dim_carrier`

Khóa chính: `carrier_code`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `carrier_code` | string | Gồm cả 'UNKNOWN' cho kiện thiếu hãng |
| `carrier_name` | string |  |
| `carrier_type` | string | last_mile \| ocean \| unknown |

### `dim_port`

Khóa chính: `port_code`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `port_code` | string |  |
| `port_name` | string |  |
| `country_iso3` | string |  |
| `role` | string | origin \| destination |
| `portwatch_id` | string |  |
| `lat` | float |  |
| `lon` | float |  |

### `dim_chokepoint`

Khóa chính: `chokepoint_code`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `chokepoint_code` | string |  |
| `chokepoint_name` | string |  |
| `portwatch_id` | string |  |

### `dim_lane`

Khóa chính: `lane_id`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `lane_id` | string |  |
| `origin_port_code` | string |  |
| `dest_port_code` | string |  |
| `origin_region` | string |  |
| `base_transit_days` | float |  |
| `base_cost_usd_per_teu` | float |  |
| `is_redsea_exposed` | bool |  |
| `lane_label` | string | Ví dụ 'Rotterdam → Cái Mép' |

### `dim_campaign`

Khóa chính: `campaign_code`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `campaign_code` | string |  |
| `campaign_name` | string |  |
| `campaign_type` | string |  |
| `discount_pct` | float |  |

### `fct_order`

Khóa chính: `order_id`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `order_id` | string |  |
| `order_date_key` | int | Theo ngày giờ VN |
| `order_ts_local` | timestamp | Giờ VN (naive, đã chuẩn hóa) |
| `customer_id` | string |  |
| `channel` | string |  |
| `campaign_code` | string |  |
| `payment_method` | string |  |
| `ship_to_province_code` | string |  |
| `ship_to_district_type` | string |  |
| `warehouse_id` | string |  |
| `service_level` | string |  |
| `promised_delivery_date` | date |  |
| `order_status` | string |  |
| `cancel_reason` | string |  |
| `items_count` | int |  |
| `units` | int |  |
| `subtotal_vnd` | float |  |
| `discount_vnd` | float |  |
| `shipping_fee_vnd` | float |  |
| `gmv_vnd` | float | = subtotal_vnd - discount_vnd (giá trị hàng hóa) |
| `is_cancelled` | bool | order_status = 'cancelled' |
| `is_returned` | bool | Có ít nhất 1 return |
| `is_first_order` | bool | Đơn đầu tiên của khách |
| `device` | string |  |
| `order_hour_local` | int | 0..23 |
| `minutes_from_cutoff` | float | Phút so với 16:00 cùng ngày (âm = trước cutoff) - biến chạy cho RDD |
| `is_after_cutoff` | bool | Đặt từ 16:00 trở đi |
| `cogs_vnd` | float | Σ qty*unit_cost_usd*fx (dòng không hủy) |
| `landed_freight_vnd` | float | Cước inbound phân bổ cho các đơn vị bán |
| `pick_pack_vnd` | float |  |
| `last_mile_cost_vnd` | float | shipping_cost_vnd + chi phí giao thất bại + hoàn |
| `payment_fee_vnd` | float |  |
| `cod_fee_vnd` | float |  |
| `return_cost_vnd` | float | Hoàn tiền + xử lý trả hàng |
| `cost_to_serve_vnd` | float | pick_pack + last_mile + payment + cod + return_handling (không gồm COGS/freight) |
| `net_revenue_vnd` | float | 0 nếu hủy; ngược lại gmv_vnd + shipping_fee_vnd - refund_vnd |
| `contribution_margin_vnd` | float | net_revenue_vnd - cogs_vnd - landed_freight_vnd - cost_to_serve_vnd |

### `fct_order_item`

Khóa chính: `order_id, item_no`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `order_id` | string |  |
| `item_no` | int |  |
| `order_date_key` | int |  |
| `sku` | string |  |
| `qty` | int | > 0 sau làm sạch (dòng lỗi bị loại vào quarantine) |
| `unit_price_vnd` | float |  |
| `discount_vnd` | float |  |
| `line_amount_vnd` | float | = qty*unit_price_vnd - discount_vnd |
| `cogs_usd` | float | = qty*unit_cost_usd |
| `item_status` | string |  |

### `fct_parcel`

Khóa chính: `parcel_id`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `parcel_id` | string |  |
| `order_id` | string |  |
| `carrier_code` | string | 'UNKNOWN' nếu thiếu |
| `service_level` | string |  |
| `warehouse_id` | string | Kho xuất thực tế |
| `is_cross_warehouse` | bool |  |
| `dest_province_code` | string |  |
| `zone` | string |  |
| `distance_km` | float |  |
| `weight_kg` | float |  |
| `shipping_cost_vnd` | float |  |
| `cod_amount_vnd` | float |  |
| `order_ts_local` | timestamp |  |
| `handover_ts_local` | timestamp |  |
| `out_for_delivery_date` | date | Ngày OUT_FOR_DELIVERY cuối cùng |
| `delivered_ts_local` | timestamp |  |
| `delivered_date` | date |  |
| `promised_delivery_date` | date |  |
| `attempts` | int |  |
| `parcel_status` | string |  |
| `fail_reason` | string |  |
| `is_damaged` | bool |  |
| `order_to_delivery_hours` | float | delivered - order_ts |
| `last_mile_hours` | float | delivered - handover |
| `is_on_time` | bool | delivered_date <= promised_delivery_date; null nếu chưa giao |
| `days_late` | int | max(0, delivered_date - promised); null nếu chưa giao |
| `rain_mm_delivery_day` | float | precipitation_sum tại tỉnh đích ngày out_for_delivery |

### `fct_parcel_event`

Khóa chính: `event_id`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `event_id` | string |  |
| `parcel_id` | string |  |
| `event_type` | string |  |
| `event_ts_local` | timestamp |  |
| `hub_code` | string |  |
| `resource` | string |  |
| `event_seq` | int | Thứ tự sự kiện sau khi sửa out-of-order |
| `is_ts_corrected` | bool | Timestamp đã bị sửa (thiếu tz hoặc sai thứ tự) |

### `fct_inbound_shipment`

Khóa chính: `shipment_id`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `shipment_id` | string |  |
| `po_id` | string |  |
| `supplier_id` | string |  |
| `mode` | string |  |
| `lane_id` | string |  |
| `ocean_carrier_code` | string |  |
| `container_type` | string |  |
| `teu` | float |  |
| `origin_port_code` | string |  |
| `dest_port_code` | string |  |
| `dest_warehouse_id` | string |  |
| `booking_date` | date |  |
| `atd` | date |  |
| `eta_planned` | date |  |
| `ata_port` | date |  |
| `customs_release_date` | date |  |
| `wh_arrival_date` | date |  |
| `ocean_transit_days` | float | ata_port - atd |
| `eta_delay_days` | float | ata_port - eta_planned |
| `port_dwell_days` | float | customs_release_date - ata_port |
| `booking_to_wh_days` | float | wh_arrival_date - booking_date |
| `freight_cost_usd` | float | Đã chuẩn hóa về USD |
| `freight_cost_per_teu_usd` | float |  |
| `surcharge_usd` | float |  |
| `gscpi_at_booking` | float | GSCPI as-of booking_date |
| `shipment_status` | string |  |

### `fct_po_line`

Khóa chính: `po_id, line_no`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `po_id` | string |  |
| `line_no` | int |  |
| `sku` | string |  |
| `supplier_id` | string |  |
| `warehouse_id` | string |  |
| `po_date` | date |  |
| `po_status` | string |  |
| `qty_ordered` | int |  |
| `qty_received` | int |  |
| `unit_cost_usd` | float |  |
| `fill_rate` | float | qty_received/qty_ordered (null nếu chưa nhận) |

### `fct_inventory_daily`

Khóa chính: `snapshot_date, warehouse_id, sku`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `snapshot_date` | date |  |
| `date_key` | int |  |
| `warehouse_id` | string |  |
| `sku` | string |  |
| `on_hand_qty` | int |  |
| `reserved_qty` | int |  |
| `available_qty` | int | on_hand - reserved |
| `inbound_open_qty` | int |  |
| `backorder_qty` | int |  |
| `avg_daily_demand_28d` | float |  |
| `days_of_cover` | float | available / avg_daily_demand_28d |
| `is_stockout` | bool | available_qty <= 0 |

### `fct_return`

Khóa chính: `return_id`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `return_id` | string |  |
| `order_id` | string |  |
| `sku` | string |  |
| `qty` | int |  |
| `return_reason` | string |  |
| `requested_date` | date |  |
| `received_date` | date |  |
| `refund_vnd` | float |  |
| `return_status` | string |  |

### `fct_review`

Khóa chính: `review_id`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `review_id` | string |  |
| `order_id` | string |  |
| `customer_id` | string |  |
| `rating` | int |  |
| `review_date` | date |  |
| `is_late_order` | bool | Join từ fct_parcel.is_on_time = false |
| `is_damaged_order` | bool |  |
| `review_tags` | string |  |

### `fct_funnel_daily`

Khóa chính: `session_date, channel, device, category, region`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `session_date` | date |  |
| `date_key` | int |  |
| `channel` | string |  |
| `device` | string |  |
| `category` | string |  |
| `region` | string |  |
| `sessions` | int |  |
| `product_views` | int |  |
| `stockout_views` | int |  |
| `add_to_cart` | int |  |
| `checkout_start` | int |  |
| `orders_placed` | int |  |
| `avg_shipping_fee_shown_vnd` | float |  |
| `avg_promised_days_shown` | float |  |

### `fct_session_sample`

Khóa chính: `session_id`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `session_id` | string |  |
| `session_ts_local` | timestamp |  |
| `customer_id` | string |  |
| `channel` | string |  |
| `device` | string |  |
| `region` | string |  |
| `category` | string |  |
| `viewed_sku` | string |  |
| `saw_stockout` | bool |  |
| `shipping_fee_shown_vnd` | float |  |
| `promised_days_shown` | int |  |
| `reached_step` | string |  |
| `order_id` | string |  |

### `agg_cohort_retention`

Khóa chính: `cohort_month, cohort_group, months_since_first`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `cohort_month` | date |  |
| `cohort_group` | string | all \| first_late \| first_on_time |
| `months_since_first` | int | 0..n |
| `cohort_size` | int |  |
| `active_customers` | int | Khách có >=1 đơn không hủy trong tháng đó |
| `retention_rate` | float | active_customers / cohort_size |
| `gmv_vnd` | float |  |

### `fct_port_daily`

Khóa chính: `port_code, date`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `port_code` | string |  |
| `date` | date |  |
| `date_key` | int |  |
| `portcalls` | float |  |
| `portcalls_container` | float |  |
| `import_volume` | float | Theo đơn vị nguồn (metric tons) |
| `export_volume` | float |  |
| `portcalls_7d_avg` | float |  |
| `portcalls_z` | float | z-score 7d avg so với 365 ngày trước (theo generator.yaml) |

### `fct_chokepoint_daily`

Khóa chính: `chokepoint_code, date`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `chokepoint_code` | string |  |
| `date` | date |  |
| `date_key` | int |  |
| `n_total` | float |  |
| `n_container` | float |  |
| `capacity` | float |  |
| `n_total_7d_avg` | float |  |
| `pct_vs_2023_baseline` | float | n_total_14d_avg / mean(2023-01-01..2023-10-31) - 1 |

### `fct_weather_daily`

Khóa chính: `province_code, date`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `province_code` | string |  |
| `date` | date |  |
| `date_key` | int |  |
| `precipitation_mm` | float |  |
| `rain_mm` | float |  |
| `temp_max_c` | float |  |
| `temp_min_c` | float |  |
| `wind_max_kmh` | float |  |
| `weather_code` | int |  |
| `is_heavy_rain` | bool | precipitation_mm >= 30 |

### `fct_gscpi_monthly`

Khóa chính: `month_start`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `month_start` | date |  |
| `gscpi` | float |  |
| `gscpi_mom_change` | float |  |

### `dq_issue_log`

Khóa chính: `issue_id`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `issue_id` | string |  |
| `source_table` | string | Tên bảng generated |
| `record_key` | string | Cùng định dạng với manifest |
| `defect_type` | string |  |
| `column_name` | string |  |
| `action` | string | fixed \| quarantined \| dropped \| imputed |
| `detected_at` | timestamp |  |

### `pipeline_run_log`

Khóa chính: `run_id`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `run_id` | string |  |
| `started_at` | timestamp |  |
| `finished_at` | timestamp |  |
| `status` | string | success \| failed |
| `trigger` | string | local \| github_actions \| backfill |
| `ops_cutoff_date` | date |  |
| `rows_ingested` | int |  |
| `rows_generated` | int |  |

## Kết quả phân tích (schema `analytics`)

### `chokepoint_events`

Khóa chính: `chokepoint_code, start_date, direction`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `chokepoint_code` | string |  |
| `start_date` | date |  |
| `end_date` | date |  |
| `direction` | string | drop \| surge |
| `magnitude_pct` | float | % thay đổi so với baseline (âm = giảm) |
| `method` | string | ví dụ pelt+stl_zscore |

### `customer_scores`

Khóa chính: `customer_id`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `customer_id` | string |  |
| `recency_days` | int |  |
| `frequency` | int |  |
| `monetary_vnd` | float |  |
| `rfm_segment` | string | Champions, Loyal, At Risk, Hibernating... |
| `cluster_id` | int |  |
| `cluster_name` | string |  |
| `p_alive` | float | BG/NBD |
| `expected_orders_12m` | float | BG/NBD |
| `clv_12m_vnd` | float | BG/NBD x Gamma-Gamma (theo contribution margin) |
| `churn_prob_180d` | float | Mô hình phân loại churn |

### `process_variants`

Khóa chính: `variant_id`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `variant_id` | string |  |
| `variant_path` | string | Chuỗi event_type nối bằng ' > ' |
| `cases` | int |  |
| `case_share` | float |  |
| `median_hours` | float | order -> kết thúc |
| `p90_hours` | float |  |
| `is_happy_path` | bool |  |

### `forecast`

Khóa chính: `series_id, model, forecast_origin, target_date`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `series_id` | string | national \| <warehouse_id> \| <warehouse_id>\|<category> \| port:<port_code> |
| `level` | string | national \| warehouse \| warehouse_category \| port |
| `model` | string | Tên mô hình; 'reconciled' cho dự báo đã hòa hợp |
| `forecast_origin` | date |  |
| `target_date` | date |  |
| `horizon` | int | ngày (hoặc tuần cho port) |
| `yhat` | float |  |
| `yhat_p10` | float |  |
| `yhat_p50` | float |  |
| `yhat_p90` | float |  |
| `actual` | float | null nếu tương lai |

### `safety_stock`

Khóa chính: `warehouse_id, sku`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `warehouse_id` | string |  |
| `sku` | string |  |
| `abc_class` | string | A \| B \| C |
| `xyz_class` | string | X \| Y \| Z |
| `service_level_target` | float |  |
| `demand_mean_daily` | float |  |
| `demand_sd_daily` | float |  |
| `lead_time_mean_days` | float |  |
| `lead_time_sd_days` | float |  |
| `safety_stock_units` | float |  |
| `reorder_point_units` | float |  |
| `current_reorder_point_units` | float | Ước tính từ hành vi đặt PO thực tế |

### `lp_allocation`

Khóa chính: `scenario, province_code, warehouse_id, carrier_code`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `scenario` | string | current \| optimized |
| `province_code` | string |  |
| `warehouse_id` | string |  |
| `carrier_code` | string |  |
| `parcels_per_day` | float |  |
| `cost_per_parcel_vnd` | float |  |
| `expected_otd` | float |  |

### `scenario_results`

Khóa chính: `scenario_id, metric`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `scenario_id` | string |  |
| `scenario_name` | string |  |
| `metric` | string | revenue_at_risk_vnd \| stockout_days \| extra_freight_usd \| otd_drop_pp ... |
| `p05` | float |  |
| `p50` | float |  |
| `p95` | float |  |
| `n_sims` | int |  |

### `shap_importance`

Khóa chính: `model, feature`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `model` | string |  |
| `feature` | string |  |
| `mean_abs_shap` | float |  |
| `rank` | int |  |

## Dữ liệu vĩ mô thật (lake `raw/`)

### `portwatch_ports`

### `portwatch_chokepoints`

### `gscpi`

### `weather`

## Dữ liệu vận hành giả lập (lake `generated/`)

### `customers`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `customer_id` | string | Mã khách 'C' + 7 chữ số |
| `customer_since` | date | Ngày đăng ký tài khoản |
| `province_raw` | string | Tỉnh/thành theo địa chỉ mặc định, CÓ THỂ là tên cũ (63 tỉnh) hoặc biến thể viết |
| `district_type` | string | urban \| suburban \| rural |
| `acquisition_channel` | string | organic \| paid_search \| social \| marketplace \| referral |
| `is_member` | bool | Thành viên chương trình loyalty |
| `updated_at` | timestamp | Thời điểm cập nhật bản ghi |

### `suppliers`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `supplier_id` | string | Mã NCC 'S' + 3 chữ số |
| `supplier_name` | string | Tên hư cấu |
| `country_code` | string | VN \| CN \| KR \| JP \| US \| EU |
| `supply_mode` | string | domestic_truck \| ocean_import |
| `origin_port_code` | string | Cảng xuất (null nếu domestic) |
| `default_lane_id` | string | Lane mặc định (null nếu domestic) |
| `production_lead_days` | int | Thời gian sản xuất/chuẩn bị hàng trung bình |
| `on_time_ready_rate` | float | Tỉ lệ sẵn hàng đúng hạn (thuộc tính ẩn có công bố) |
| `payment_terms` | string | NET30 \| NET45 \| NET60 \| TT_ADVANCE |
| `incoterm` | string | FOB \| EXW \| CIF \| DAP |

### `products`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `sku` | string | Mã SKU 'SKU-' + 5 chữ số, chữ hoa |
| `product_name` | string | Tên hư cấu |
| `category` | string | Theo config/reference/categories.csv |
| `subcategory` | string | Theo categories.csv |
| `brand` | string | Thương hiệu hư cấu |
| `supplier_id` | string | FK suppliers |
| `origin_country` | string | VN \| CN \| KR \| JP \| US \| EU |
| `unit_cost_usd` | float | Giá vốn / đơn vị (USD) |
| `list_price_vnd` | int | Giá niêm yết (VND) |
| `weight_kg` | float | Khối lượng; có lỗi missing_weight |
| `length_cm` | float |  |
| `width_cm` | float |  |
| `height_cm` | float |  |
| `is_fragile` | bool | Hàng dễ vỡ |
| `is_bulky` | bool | Hàng cồng kềnh |
| `launch_date` | date | Ngày mở bán |
| `updated_at` | timestamp |  |

### `purchase_orders`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `po_id` | string | 'PO' + 8 chữ số |
| `supplier_id` | string | FK suppliers |
| `warehouse_id` | string | Kho nhận |
| `po_date` | date | Ngày đặt hàng NCC |
| `requested_ready_date` | date | Ngày yêu cầu sẵn hàng |
| `actual_ready_date` | date | Ngày sẵn hàng thực tế (null nếu chưa) |
| `po_status` | string | open \| shipped \| received \| cancelled |
| `currency` | string | USD (import) \| VND (domestic) |
| `total_cost` | float | Tổng giá trị theo currency |
| `updated_at` | timestamp |  |

### `po_lines`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `po_id` | string | FK purchase_orders |
| `line_no` | int | Số thứ tự dòng |
| `sku` | string | FK products |
| `qty_ordered` | int |  |
| `qty_shipped` | int |  |
| `qty_received` | int |  |
| `unit_cost` | float | Theo currency của PO |

### `inbound_shipments`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `shipment_id` | string | 'IB' + 8 chữ số |
| `po_id` | string | FK purchase_orders |
| `supplier_id` | string | FK suppliers |
| `mode` | string | ocean_fcl \| ocean_lcl \| truck |
| `lane_id` | string | FK lanes (null nếu truck) |
| `ocean_carrier_code` | string | OC_1..OC_4 (null nếu truck) |
| `container_type` | string | 20GP \| 40GP \| 40HC \| LCL \| TRUCK |
| `teu` | float | TEU quy đổi (LCL < 1) |
| `origin_port_code` | string | null nếu truck |
| `dest_port_code` | string | null nếu truck |
| `dest_warehouse_id` | string | Kho đích |
| `booking_date` | date | Ngày booking |
| `etd_planned` | date | Ngày dự kiến khởi hành |
| `atd` | date | Ngày khởi hành thực tế |
| `eta_planned` | date | ETA tại cảng VN theo lịch (= atd + base_transit_days) |
| `ata_port` | date | Ngày cập cảng VN thực tế |
| `discharge_date` | date |  |
| `customs_release_date` | date |  |
| `wh_arrival_date` | date | Ngày về kho |
| `freight_cost` | float | Cước; có lỗi currency_mismatch |
| `freight_currency` | string | USD \| VND |
| `surcharge_usd` | float | Phụ phí mùa cao điểm |
| `shipment_status` | string | booked \| in_transit \| at_port \| customs \| delivered |
| `updated_at` | timestamp |  |

### `inbound_events`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `event_id` | string | Mã sự kiện duy nhất |
| `shipment_id` | string | FK inbound_shipments |
| `event_type` | string | BOOKED \| GATE_IN_ORIGIN \| DEPARTED \| ARRIVED_DEST_PORT \| DISCHARGED \| CUSTOMS_RELEASED \| DELIVERED_WH |
| `event_ts_raw` | string | ISO-8601 có offset; lỗi timestamp_missing_tz = không offset (thực chất UTC) |
| `location_code` | string | Mã cảng/kho |
| `published_date` | date | Ngày bản ghi xuất hiện trong hệ thống (late-arriving) |

### `inventory_daily`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `snapshot_date` | date |  |
| `warehouse_id` | string |  |
| `sku` | string |  |
| `on_hand_qty` | int | Tồn vật lý cuối ngày |
| `reserved_qty` | int | Đã giữ cho đơn chưa xuất |
| `inbound_open_qty` | int | Đang trên đường về |
| `received_qty` | int | Nhận trong ngày |
| `shipped_qty` | int | Xuất trong ngày |
| `backorder_qty` | int | Đang nợ khách |

### `orders`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `order_id` | string | 'OD' + 10 chữ số |
| `customer_id` | string | FK customers |
| `order_ts_raw` | string | ISO-8601 +07:00 |
| `channel` | string | web \| app \| marketplace_a \| marketplace_b \| social_commerce |
| `device` | string | mobile \| desktop (app luôn mobile) |
| `campaign_code` | string | Mã chiến dịch áp dụng (null nếu không) |
| `payment_method` | string | cod \| ewallet \| card \| bank_transfer \| bnpl |
| `ship_to_province_raw` | string | Có lỗi tên tỉnh cũ/biến thể |
| `ship_to_district_type` | string | urban \| suburban \| rural |
| `warehouse_id` | string | Kho mặc định phục vụ tỉnh nhận (kho xuất thực tế ở parcels.warehouse_id) |
| `service_level` | string | standard \| express \| same_day |
| `promised_delivery_date` | date | Ngày cam kết giao |
| `subtotal_vnd` | int | Tổng tiền hàng trước giảm giá |
| `discount_vnd` | int |  |
| `shipping_fee_vnd` | int | Phí ship khách trả |
| `total_vnd` | int | subtotal - discount + shipping_fee |
| `order_status` | string | placed \| packed \| shipped \| delivered \| cancelled \| returned \| failed_delivery |
| `cancel_reason` | string | stockout \| customer_request \| payment_failed \| fraud_check \| address_issue \| null |
| `updated_at` | timestamp |  |

### `order_items`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `order_id` | string | FK orders |
| `item_no` | int |  |
| `sku` | string | Có lỗi sku_format |
| `qty` | int | Có lỗi non_positive_qty |
| `unit_price_vnd` | int |  |
| `discount_vnd` | int | Giảm giá cho dòng |
| `item_status` | string | fulfilled \| backordered \| cancelled_stockout \| cancelled_other \| returned \| pending |

### `parcels`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `parcel_id` | string | 'PC' + 10 chữ số |
| `order_id` | string | FK orders |
| `carrier_code` | string | LM_A..LM_E; có lỗi missing_carrier |
| `service_level` | string |  |
| `warehouse_id` | string | Kho THỰC TẾ xuất hàng (có thể khác kho mặc định của đơn) |
| `is_cross_warehouse` | bool | Xuất từ kho khác kho mặc định do hết hàng |
| `dest_province_raw` | string | Có lỗi tên tỉnh |
| `zone` | string | intra_city \| intra_region \| inter_region \| remote |
| `distance_km` | float | Haversine kho -> tâm tỉnh đích x 1.25 |
| `weight_kg` | float | Có lỗi missing_weight |
| `cod_amount_vnd` | int | 0 nếu trả trước |
| `shipping_cost_vnd` | int | Chi phí trả hãng vận chuyển theo rate card |
| `packed_ts_raw` | string | ISO-8601 +07:00 |
| `handover_ts_raw` | string |  |
| `first_attempt_ts_raw` | string |  |
| `delivered_ts_raw` | string | null nếu chưa giao/giao thất bại |
| `attempts` | int | Số lần giao |
| `parcel_status` | string | created \| in_transit \| delivered \| failed \| returned_to_sender |
| `fail_reason` | string | customer_unreachable \| refused \| wrong_address \| weather \| null |
| `is_damaged` | bool | Khách báo hư hỏng khi nhận |
| `updated_at` | timestamp |  |

### `parcel_events`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `event_id` | string |  |
| `parcel_id` | string | FK parcels |
| `event_type` | string | ORDER_RELEASED \| PICK_STARTED \| PICKED \| PACKED \| HANDED_OVER \| ARRIVED_HUB \| MISROUTED \| ADDRESS_CORRECTED \| OUT_FOR_DELIVERY \| DELIVERY_ATTEMPT_FAILED \| DELIVERED \| RETURN_TO_SENDER |
| `event_ts_raw` | string | Có lỗi timestamp_missing_tz, out_of_order_event |
| `hub_code` | string | Mã hub (province_code của hub) hoặc warehouse_id cho bước trong kho |
| `resource` | string | Tài nguyên thực hiện: wave/ca kho (WH_WAVE_AM/PM) hoặc carrier_code (process mining) |
| `published_date` | date |  |

### `returns`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `return_id` | string | 'RT' + 8 chữ số |
| `order_id` | string | FK orders |
| `sku` | string |  |
| `qty` | int |  |
| `return_reason` | string | damaged \| late_delivery \| wrong_item \| not_as_described \| changed_mind |
| `requested_date` | date |  |
| `received_date` | date | null nếu chưa nhận lại |
| `refund_vnd` | int |  |
| `return_status` | string | requested \| received \| refunded \| rejected |

### `reviews`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `review_id` | string |  |
| `order_id` | string | FK orders |
| `customer_id` | string |  |
| `rating` | int | 1..5 |
| `review_date` | date |  |
| `review_tags` | string | Danh sách tag phân tách ';' (late, damaged, fast, good_packaging...) |

### `payments`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `order_id` | string | FK orders |
| `payment_method` | string |  |
| `amount_vnd` | int | = total_vnd |
| `payment_fee_vnd` | int | Phí cổng thanh toán (cost_rates.csv) |
| `cod_fee_vnd` | int | Phí thu hộ COD |
| `payment_status` | string | pending \| captured \| refunded \| failed \| cod_collected \| cod_failed |
| `updated_at` | timestamp |  |

### `sessions_daily_agg`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `session_date` | date |  |
| `channel` | string | web \| app \| marketplace_a \| marketplace_b \| social_commerce |
| `device` | string | mobile \| desktop |
| `category` | string | Ngành của sản phẩm xem đầu tiên |
| `region` | string | north \| central \| south |
| `sessions` | int |  |
| `product_views` | int | Số session có xem sản phẩm |
| `stockout_views` | int | Số session mà sản phẩm xem đang hết hàng |
| `add_to_cart` | int |  |
| `checkout_start` | int |  |
| `orders_placed` | int | Khớp đúng số đơn của orders theo cùng chiều |
| `avg_shipping_fee_shown_vnd` | float |  |
| `avg_promised_days_shown` | float |  |

### `sessions_sample`

| Cột | Kiểu | Mô tả |
|---|---|---|
| `session_id` | string | 'SS' + 12 chữ số |
| `session_ts_raw` | string | ISO-8601 +07:00 |
| `customer_id` | string | null nếu khách vãng lai/chưa đăng nhập |
| `channel` | string |  |
| `device` | string |  |
| `region` | string |  |
| `category` | string |  |
| `viewed_sku` | string | null nếu không xem sản phẩm |
| `saw_stockout` | bool | SKU xem đang hết hàng |
| `shipping_fee_shown_vnd` | int | Phí ship hiển thị ở checkout (null nếu chưa tới checkout) |
| `promised_days_shown` | int |  |
| `reached_step` | string | session \| product_view \| add_to_cart \| checkout_start \| purchase |
| `order_id` | string | Đơn tạo ra (null nếu không mua) |
