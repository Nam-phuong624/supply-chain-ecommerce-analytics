# 02 — Đặc tả dữ liệu (Data Specification)

> Nguồn sự thật máy đọc được: `contracts/*.yml` (FILE KHÓA). Tài liệu này được sinh từ contracts + phần mô tả kiến trúc.
> Nếu có mâu thuẫn, **contracts thắng**.

## 1. Các lớp dữ liệu

| Lớp | Vị trí | Định dạng | Nội dung | Ai ghi |
|---|---|---|---|---|
| raw (thật) | `data/lake/raw/<source>/` | Parquet, phân vùng `year=YYYY` | PortWatch cảng, PortWatch chokepoint, GSCPI, Open-Meteo | `run.py ingest` |
| generated (giả lập, BẨN) | `data/lake/generated/<table>/` | Parquet, phân vùng `year_month=YYYY-MM` | 15 bảng hệ thống nguồn (OMS/WMS/TMS) + manifest lỗi `_defects` | `run.py generate` |
| state | `data/lake/_state/` | Parquet/JSON | Trạng thái mô phỏng (đơn đang mở, tồn kho, lô đang chạy, watermark) | `run.py generate` |
| staging | DuckDB `staging.*` | bảng | Làm sạch, chuẩn hóa kiểu, khử trùng, chuẩn hóa tỉnh/SKU/tz/tiền tệ | dbt |
| intermediate | DuckDB `intermediate.*` | view/bảng | Logic nghiệp vụ trung gian (zone, as-of join GSCPI, z-score...) | dbt |
| marts | DuckDB `marts.*` | bảng | Star schema + `dq_issue_log` + `pipeline_run_log` | dbt |
| exports | `exports/powerbi/*.parquet` | Parquet | Bản sao marts cho Power BI | `run.py export` |

Warehouse: `data/warehouse/logipulse.duckdb`. Toàn bộ `data/` **không** commit vào nhánh `main` (đồng bộ qua nhánh `data-store`, xem 06_AUTOMATION_SPEC).

### Quy ước chung
- Thời gian vận hành: chuỗi ISO-8601 có offset `+07:00` ở lớp generated (`*_ts_raw`); staging chuyển thành `TIMESTAMP` **giờ VN naive** (`*_ts_local`).
- Thời gian vĩ mô: `date` theo UTC (PortWatch), theo giờ địa phương (Open-Meteo, `timezone=Asia/Bangkok` = UTC+7).
- Tiền: `*_vnd` (số nguyên VND), `*_usd` (float). Tỷ giá cố định `fx_rate_usd_vnd = 25000` (generator.yaml).
- `record_key` của manifest/dq log = giá trị khóa chính của bảng generated; khóa ghép nối bằng `|` theo đúng thứ tự trong contract (ví dụ `OD0000001234|2`).
- Upsert: bảng có `updated_at` giữ bản ghi mới nhất theo khóa; bảng sự kiện là append-only, khử trùng theo `event_id`.
- Late-arriving: `published_date` cho biết ngày bản ghi xuất hiện; incremental dbt dùng `published_date`/`updated_at` làm watermark.

### Giá trị chuẩn của tỉnh (quan trọng cho làm sạch)
- Giá trị sạch ở `*province_raw` = đúng `province_name` trong `config/reference/provinces.csv` (34 tỉnh sau 01/07/2025).
- Lỗi `legacy_province_name` = một `legacy_name` **hoặc** `legacy_name_ascii` lấy từ các dòng `change_type = merged` của `province_legacy_map.csv`.
- Lỗi `province_alias_variant` = một `alias` trong `province_aliases.csv`.
- Staging ánh xạ cả 3 loại về `province_code`; ghi `dq_issue_log` cho 2 loại lỗi.

## 2. Bảng tham chiếu (config/reference — FILE KHÓA)

| File | Nội dung |
|---|---|
| provinces.csv | 34 tỉnh/thành: mã, tên, vùng, kho phục vụ, tọa độ tỉnh lỵ (xấp xỉ), trọng số nhu cầu |
| province_legacy_map.csv | 63 tỉnh cũ → mã tỉnh mới |
| province_aliases.csv | Biến thể viết (TP HCM, Saigon, Hanoi…) → mã tỉnh |
| warehouses.csv | 3 kho fulfillment (TP.HCM, Bắc Ninh, Đà Nẵng) + công suất + cảng nhập |
| ports.csv | 4 cảng VN + 8 cảng xuất xứ, gợi ý tên để map PortWatch |
| chokepoints.csv | 9 chokepoint (5 bắt buộc) |
| lanes.csv | 10 tuyến biển, transit/cước nền, cờ đi qua Biển Đỏ |
| lane_chokepoints.csv | Chuỗi chokepoint theo tuyến chính / tuyến đi vòng |
| carriers.csv | 5 hãng last-mile + 4 hãng tàu (hư cấu) |
| categories.csv | 8 ngành hàng TMĐT: tỷ trọng SKU, giá, cân nặng, tỷ lệ trả, cơ cấu nguồn cung |
| campaigns.csv | Ngày đôi 1.1–12.12, Black Friday, trước Tết, nghỉ Tết, ngày lương |
| tet_dates.csv, fixed_holidays.csv | Lịch Tết âm lịch 2019–2028, ngày lễ cố định |
| rate_card_last_mile.csv | Biểu phí hãng giao theo dịch vụ × vùng × cân nặng |
| carrier_capacity.csv | Công suất kiện/ngày theo kho × hãng (cho LP & mô phỏng) |
| cost_rates.csv | Đơn giá chi phí: pick-pack, lưu kho, phí thanh toán, COD, giao thất bại, hoàn, hải quan, lưu bãi, vận tải nội địa |

Phase 1 tạo thêm (không khóa): `portwatch_id_map.csv` (entity_type, entity_code, portwatch_id, portwatch_name).

## 3. Lớp raw — dữ liệu vĩ mô thật

### raw/portwatch_ports
Khóa duy nhất: `entity_id, date` · lịch sử bắt đầu ≤ 2019-01-31 · độ trễ tối đa 30 ngày

| Cột bắt buộc | Kiểu | Mô tả |
|---|---|---|
| `date` | date | Ngày (UTC) của số liệu |
| `entity_id` | string | port_code nội bộ (VN_CATLAI...) - map từ portid qua portwatch_id_map.csv |
| `portwatch_id` | string | portid gốc của PortWatch |
| `portcalls` | number | Tổng lượt tàu ghé |
| `_ingested_at` | timestamp | Thời điểm ingest (vintage) |
| `_source` | string | URL/endpoint nguồn |

_Giữ thêm toàn bộ cột gốc của nguồn._

### raw/portwatch_chokepoints
Khóa duy nhất: `entity_id, date` · lịch sử bắt đầu ≤ 2019-01-31 · độ trễ tối đa 30 ngày

| Cột bắt buộc | Kiểu | Mô tả |
|---|---|---|
| `date` | date |  |
| `entity_id` | string | chokepoint_code nội bộ |
| `portwatch_id` | string |  |
| `n_total` | number | Tổng lượt tàu đi qua |
| `_ingested_at` | timestamp |  |
| `_source` | string |  |

_Giữ thêm toàn bộ cột gốc của nguồn._

### raw/gscpi
Khóa duy nhất: `entity_id, date` · lịch sử bắt đầu ≤ 2019-01-31 · độ trễ tối đa 80 ngày

| Cột bắt buộc | Kiểu | Mô tả |
|---|---|---|
| `date` | date | Ngày đầu tháng |
| `entity_id` | string | luôn = 'GSCPI' |
| `gscpi` | number | Giá trị chỉ số |
| `_ingested_at` | timestamp |  |
| `_source` | string |  |

_Giữ thêm toàn bộ cột gốc của nguồn._

### raw/weather
Khóa duy nhất: `entity_id, date` · lịch sử bắt đầu ≤ 2022-01-01 · độ trễ tối đa 10 ngày

| Cột bắt buộc | Kiểu | Mô tả |
|---|---|---|
| `date` | date | Ngày theo giờ địa phương |
| `entity_id` | string | province_code |
| `precipitation_sum` | number | mm |
| `temperature_2m_max` | number | °C |
| `_ingested_at` | timestamp |  |
| `_source` | string |  |

_Giữ thêm toàn bộ cột gốc của nguồn._

## 4. Lớp generated — hệ thống nguồn giả lập (CỐ Ý BẨN)

| Bảng | Grain | Khóa |
|---|---|---|
| `customers` | 1 dòng / khách hàng (bản mới nhất, upsert theo updated_at) | `customer_id` |
| `suppliers` | 1 dòng / nhà cung cấp | `supplier_id` |
| `products` | 1 dòng / SKU | `sku` |
| `purchase_orders` | 1 dòng / PO (upsert theo updated_at) | `po_id` |
| `po_lines` | 1 dòng / dòng hàng PO | `po_id, line_no` |
| `inbound_shipments` | 1 dòng / lô vận chuyển inbound (container/LCL/xe tải) - upsert theo updated_at | `shipment_id` |
| `inbound_events` | 1 dòng / mốc sự kiện của lô inbound (append-only) | `event_id` |
| `inventory_daily` | 1 dòng / kho / SKU / ngày (chốt cuối ngày) | `snapshot_date, warehouse_id, sku` |
| `orders` | 1 dòng / đơn hàng (upsert theo updated_at; có lỗi duplicate_record) | `order_id` |
| `order_items` | 1 dòng / dòng hàng trong đơn | `order_id, item_no` |
| `parcels` | 1 dòng / kiện giao (1 đơn = 1 kiện) - upsert theo updated_at | `parcel_id` |
| `parcel_events` | 1 dòng / sự kiện tracking (append-only) | `event_id` |
| `returns` | 1 dòng / yêu cầu trả hàng | `return_id` |
| `reviews` | 1 dòng / đánh giá | `review_id` |
| `payments` | 1 dòng / đơn hàng (upsert theo updated_at) | `order_id` |
| `sessions_daily_agg` | 1 dòng / ngày x kênh x thiết bị x ngành x vùng (append, khóa duy nhất) | `session_date, channel, device, category, region` |
| `sessions_sample` | Mẫu 2% session ở mức chi tiết | `session_id` |

### generated/customers
1 dòng / khách hàng (bản mới nhất, upsert theo updated_at)

| Cột | Kiểu | Mô tả |
|---|---|---|
| `customer_id` | string | Mã khách 'C' + 7 chữ số |
| `customer_since` | date | Ngày đăng ký tài khoản |
| `province_raw` | string | Tỉnh/thành theo địa chỉ mặc định, CÓ THỂ là tên cũ (63 tỉnh) hoặc biến thể viết |
| `district_type` | string | urban | suburban | rural |
| `acquisition_channel` | string | organic | paid_search | social | marketplace | referral |
| `is_member` | bool | Thành viên chương trình loyalty |
| `updated_at` | timestamp | Thời điểm cập nhật bản ghi |

### generated/suppliers
1 dòng / nhà cung cấp

| Cột | Kiểu | Mô tả |
|---|---|---|
| `supplier_id` | string | Mã NCC 'S' + 3 chữ số |
| `supplier_name` | string | Tên hư cấu |
| `country_code` | string | VN | CN | KR | JP | US | EU |
| `supply_mode` | string | domestic_truck | ocean_import |
| `origin_port_code` | string | Cảng xuất (null nếu domestic) |
| `default_lane_id` | string | Lane mặc định (null nếu domestic) |
| `production_lead_days` | int | Thời gian sản xuất/chuẩn bị hàng trung bình |
| `on_time_ready_rate` | float | Tỉ lệ sẵn hàng đúng hạn (thuộc tính ẩn có công bố) |
| `payment_terms` | string | NET30 | NET45 | NET60 | TT_ADVANCE |
| `incoterm` | string | FOB | EXW | CIF | DAP |

### generated/products
1 dòng / SKU

| Cột | Kiểu | Mô tả |
|---|---|---|
| `sku` | string | Mã SKU 'SKU-' + 5 chữ số, chữ hoa |
| `product_name` | string | Tên hư cấu |
| `category` | string | Theo config/reference/categories.csv |
| `subcategory` | string | Theo categories.csv |
| `brand` | string | Thương hiệu hư cấu |
| `supplier_id` | string | FK suppliers |
| `origin_country` | string | VN | CN | KR | JP | US | EU |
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

### generated/purchase_orders
1 dòng / PO (upsert theo updated_at)

| Cột | Kiểu | Mô tả |
|---|---|---|
| `po_id` | string | 'PO' + 8 chữ số |
| `supplier_id` | string | FK suppliers |
| `warehouse_id` | string | Kho nhận |
| `po_date` | date | Ngày đặt hàng NCC |
| `requested_ready_date` | date | Ngày yêu cầu sẵn hàng |
| `actual_ready_date` | date | Ngày sẵn hàng thực tế (null nếu chưa) |
| `po_status` | string | open | shipped | received | cancelled |
| `currency` | string | USD (import) | VND (domestic) |
| `total_cost` | float | Tổng giá trị theo currency |
| `updated_at` | timestamp |  |

### generated/po_lines
1 dòng / dòng hàng PO

| Cột | Kiểu | Mô tả |
|---|---|---|
| `po_id` | string | FK purchase_orders |
| `line_no` | int | Số thứ tự dòng |
| `sku` | string | FK products |
| `qty_ordered` | int |  |
| `qty_shipped` | int |  |
| `qty_received` | int |  |
| `unit_cost` | float | Theo currency của PO |

### generated/inbound_shipments
1 dòng / lô vận chuyển inbound (container/LCL/xe tải) - upsert theo updated_at

| Cột | Kiểu | Mô tả |
|---|---|---|
| `shipment_id` | string | 'IB' + 8 chữ số |
| `po_id` | string | FK purchase_orders |
| `supplier_id` | string | FK suppliers |
| `mode` | string | ocean_fcl | ocean_lcl | truck |
| `lane_id` | string | FK lanes (null nếu truck) |
| `ocean_carrier_code` | string | OC_1..OC_4 (null nếu truck) |
| `container_type` | string | 20GP | 40GP | 40HC | LCL | TRUCK |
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
| `freight_currency` | string | USD | VND |
| `surcharge_usd` | float | Phụ phí mùa cao điểm |
| `shipment_status` | string | booked | in_transit | at_port | customs | delivered |
| `updated_at` | timestamp |  |

### generated/inbound_events
1 dòng / mốc sự kiện của lô inbound (append-only)

| Cột | Kiểu | Mô tả |
|---|---|---|
| `event_id` | string | Mã sự kiện duy nhất |
| `shipment_id` | string | FK inbound_shipments |
| `event_type` | string | BOOKED | GATE_IN_ORIGIN | DEPARTED | ARRIVED_DEST_PORT | DISCHARGED | CUSTOMS_RELEASED | DELIVERED_WH |
| `event_ts_raw` | string | ISO-8601 có offset; lỗi timestamp_missing_tz = không offset (thực chất UTC) |
| `location_code` | string | Mã cảng/kho |
| `published_date` | date | Ngày bản ghi xuất hiện trong hệ thống (late-arriving) |

### generated/inventory_daily
1 dòng / kho / SKU / ngày (chốt cuối ngày)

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

### generated/orders
1 dòng / đơn hàng (upsert theo updated_at; có lỗi duplicate_record)

| Cột | Kiểu | Mô tả |
|---|---|---|
| `order_id` | string | 'OD' + 10 chữ số |
| `customer_id` | string | FK customers |
| `order_ts_raw` | string | ISO-8601 +07:00 |
| `channel` | string | web | app | marketplace_a | marketplace_b | social_commerce |
| `device` | string | mobile | desktop (app luôn mobile) |
| `campaign_code` | string | Mã chiến dịch áp dụng (null nếu không) |
| `payment_method` | string | cod | ewallet | card | bank_transfer | bnpl |
| `ship_to_province_raw` | string | Có lỗi tên tỉnh cũ/biến thể |
| `ship_to_district_type` | string | urban | suburban | rural |
| `warehouse_id` | string | Kho mặc định phục vụ tỉnh nhận (kho xuất thực tế ở parcels.warehouse_id) |
| `service_level` | string | standard | express | same_day |
| `promised_delivery_date` | date | Ngày cam kết giao |
| `subtotal_vnd` | int | Tổng tiền hàng trước giảm giá |
| `discount_vnd` | int |  |
| `shipping_fee_vnd` | int | Phí ship khách trả |
| `total_vnd` | int | subtotal - discount + shipping_fee |
| `order_status` | string | placed | packed | shipped | delivered | cancelled | returned | failed_delivery |
| `cancel_reason` | string | stockout | customer_request | payment_failed | fraud_check | address_issue | null |
| `updated_at` | timestamp |  |

### generated/order_items
1 dòng / dòng hàng trong đơn

| Cột | Kiểu | Mô tả |
|---|---|---|
| `order_id` | string | FK orders |
| `item_no` | int |  |
| `sku` | string | Có lỗi sku_format |
| `qty` | int | Có lỗi non_positive_qty |
| `unit_price_vnd` | int |  |
| `discount_vnd` | int | Giảm giá cho dòng |
| `item_status` | string | fulfilled | backordered | cancelled_stockout | cancelled_other | returned | pending |

### generated/parcels
1 dòng / kiện giao (1 đơn = 1 kiện) - upsert theo updated_at

| Cột | Kiểu | Mô tả |
|---|---|---|
| `parcel_id` | string | 'PC' + 10 chữ số |
| `order_id` | string | FK orders |
| `carrier_code` | string | LM_A..LM_E; có lỗi missing_carrier |
| `service_level` | string |  |
| `warehouse_id` | string | Kho THỰC TẾ xuất hàng (có thể khác kho mặc định của đơn) |
| `is_cross_warehouse` | bool | Xuất từ kho khác kho mặc định do hết hàng |
| `dest_province_raw` | string | Có lỗi tên tỉnh |
| `zone` | string | intra_city | intra_region | inter_region | remote |
| `distance_km` | float | Haversine kho -> tâm tỉnh đích x 1.25 |
| `weight_kg` | float | Có lỗi missing_weight |
| `cod_amount_vnd` | int | 0 nếu trả trước |
| `shipping_cost_vnd` | int | Chi phí trả hãng vận chuyển theo rate card |
| `packed_ts_raw` | string | ISO-8601 +07:00 |
| `handover_ts_raw` | string |  |
| `first_attempt_ts_raw` | string |  |
| `delivered_ts_raw` | string | null nếu chưa giao/giao thất bại |
| `attempts` | int | Số lần giao |
| `parcel_status` | string | created | in_transit | delivered | failed | returned_to_sender |
| `fail_reason` | string | customer_unreachable | refused | wrong_address | weather | null |
| `is_damaged` | bool | Khách báo hư hỏng khi nhận |
| `updated_at` | timestamp |  |

### generated/parcel_events
1 dòng / sự kiện tracking (append-only)

| Cột | Kiểu | Mô tả |
|---|---|---|
| `event_id` | string |  |
| `parcel_id` | string | FK parcels |
| `event_type` | string | ORDER_RELEASED | PICK_STARTED | PICKED | PACKED | HANDED_OVER | ARRIVED_HUB | MISROUTED | ADDRESS_CORRECTED | OUT_FOR_DELIVERY | DELIVERY_ATTEMPT_FAILED | DELIVERED | RETURN_TO_SENDER |
| `event_ts_raw` | string | Có lỗi timestamp_missing_tz, out_of_order_event |
| `hub_code` | string | Mã hub (province_code của hub) hoặc warehouse_id cho bước trong kho |
| `resource` | string | Tài nguyên thực hiện: wave/ca kho (WH_WAVE_AM/PM) hoặc carrier_code (process mining) |
| `published_date` | date |  |

### generated/returns
1 dòng / yêu cầu trả hàng

| Cột | Kiểu | Mô tả |
|---|---|---|
| `return_id` | string | 'RT' + 8 chữ số |
| `order_id` | string | FK orders |
| `sku` | string |  |
| `qty` | int |  |
| `return_reason` | string | damaged | late_delivery | wrong_item | not_as_described | changed_mind |
| `requested_date` | date |  |
| `received_date` | date | null nếu chưa nhận lại |
| `refund_vnd` | int |  |
| `return_status` | string | requested | received | refunded | rejected |

### generated/reviews
1 dòng / đánh giá

| Cột | Kiểu | Mô tả |
|---|---|---|
| `review_id` | string |  |
| `order_id` | string | FK orders |
| `customer_id` | string |  |
| `rating` | int | 1..5 |
| `review_date` | date |  |
| `review_tags` | string | Danh sách tag phân tách ';' (late, damaged, fast, good_packaging...) |

### generated/payments
1 dòng / đơn hàng (upsert theo updated_at)

| Cột | Kiểu | Mô tả |
|---|---|---|
| `order_id` | string | FK orders |
| `payment_method` | string |  |
| `amount_vnd` | int | = total_vnd |
| `payment_fee_vnd` | int | Phí cổng thanh toán (cost_rates.csv) |
| `cod_fee_vnd` | int | Phí thu hộ COD |
| `payment_status` | string | pending | captured | refunded | failed | cod_collected | cod_failed |
| `updated_at` | timestamp |  |

### generated/sessions_daily_agg
1 dòng / ngày x kênh x thiết bị x ngành x vùng (append, khóa duy nhất)

| Cột | Kiểu | Mô tả |
|---|---|---|
| `session_date` | date |  |
| `channel` | string | web | app | marketplace_a | marketplace_b | social_commerce |
| `device` | string | mobile | desktop |
| `category` | string | Ngành của sản phẩm xem đầu tiên |
| `region` | string | north | central | south |
| `sessions` | int |  |
| `product_views` | int | Số session có xem sản phẩm |
| `stockout_views` | int | Số session mà sản phẩm xem đang hết hàng |
| `add_to_cart` | int |  |
| `checkout_start` | int |  |
| `orders_placed` | int | Khớp đúng số đơn của orders theo cùng chiều |
| `avg_shipping_fee_shown_vnd` | float |  |
| `avg_promised_days_shown` | float |  |

### generated/sessions_sample
Mẫu 2% session ở mức chi tiết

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
| `reached_step` | string | session | product_view | add_to_cart | checkout_start | purchase |
| `order_id` | string | Đơn tạo ra (null nếu không mua) |

### generated/_defects (manifest lỗi = đáp án cho Phase 3)

| Cột | Kiểu | Mô tả |
|---|---|---|
| `source_table` | string | Tên bảng generated |
| `record_key` | string | Khóa chính của bản ghi lỗi; khóa ghép nối bằng '|' theo thứ tự trong 'key' |
| `defect_type` | string | Một trong các khóa của config/generator.yaml > defects (trừ fx_rate_usd_vnd) |
| `column_name` | string | Cột bị lỗi (null với duplicate_record) |
| `injected_date` | date | Ngày mô phỏng phát sinh lỗi |

## 5. Lớp staging (dbt) — cột tối thiểu bắt buộc

Mỗi bảng generated (17 bảng) → `staging.stg_<table>`; mỗi nguồn raw → `staging.stg_<source>`. Ngoài các cột gốc đã chuẩn hóa, bắt buộc có:

| Bảng | Cột bắt buộc thêm |
|---|---|
| stg_orders | `order_ts_local` (TIMESTAMP), `ship_to_province_code` (1 dòng/đơn sau khử trùng) |
| stg_customers | `province_code` |
| stg_order_items | `sku` chuẩn `SKU-#####`, `qty > 0` (dòng lỗi → `staging.quarantine_order_items`) |
| stg_parcels | `dest_province_code`, `carrier_code` ('UNKNOWN' nếu thiếu), `weight_kg` (impute theo tổng khối lượng SKU) |
| stg_parcel_events | `event_ts_local` (TIMESTAMP, đã sửa thiếu tz & sai thứ tự) |
| stg_inbound_events | `event_ts_local` |
| stg_inbound_shipments | `freight_cost_usd` (đã sửa currency_mismatch), `teu` |
| stg_products | `weight_kg` (impute theo median subcategory) |
| stg_payments | 1 dòng/đơn, khử trùng CDC |
| stg_sessions_daily_agg, stg_sessions_sample | `session_ts_local` (TIMESTAMP) cho bảng mẫu |

`marts.dq_issue_log` được xây cùng staging (Phase 3) — mỗi lỗi phát hiện ghi đúng `source_table` + `record_key` + `defect_type` như manifest. Recall ≥ 95% và precision ≥ 90% cho từng loại lỗi.

**Cách phát hiện gợi ý:**
- `duplicate_record`: cùng khóa xuất hiện > 1 lần (ghi 1 dòng log cho khóa đó).
- `timestamp_missing_tz`: chuỗi không có `+07:00`/`Z`/offset → hiểu là UTC, cộng 7 giờ.
- `out_of_order_event`: timestamp phá vỡ thứ tự nghiệp vụ PACKED < HANDED_OVER < … < DELIVERED → sửa bằng nội suy giữa 2 mốc lân cận, `is_ts_corrected = true`.
- `currency_mismatch`: `freight_cost / teu` lớn bất thường (> 20,000 USD/TEU) → chia 25,000.
- Các lỗi còn lại: so khớp quy tắc (regex SKU, qty ≤ 0, null weight/carrier, tra bảng tỉnh).

## 6. Lớp marts — star schema (nguồn cho Power BI)

```
               dim_date ─┬─────────────┬──────────────┬────────────────┐
                          │             │              │                │
dim_customer ── fct_order ── fct_order_item ── dim_product ── dim_supplier
     │             │  │                                            │
dim_province ──────┤  └── fct_parcel ── fct_parcel_event          fct_po_line
     │             │          │  └── dim_carrier                     │
     │      dim_warehouse ────┴──── fct_inventory_daily     fct_inbound_shipment ── dim_lane ── dim_port
     │             │                                               │
 fct_weather_daily └── fct_return / fct_review          fct_gscpi_monthly (as-of)
                                                         fct_port_daily ── dim_port
                                                         fct_chokepoint_daily ── dim_chokepoint
```


| Bảng | Grain | PK |
|---|---|---|
| `dim_date` | 1 dòng / ngày từ 2019-01-01 tới ops_cutoff_date + 60 ngày | `date_key` |
| `dim_province` | 34 tỉnh/thành sau 01/07/2025 | `province_code` |
| `dim_warehouse` |  | `warehouse_id` |
| `dim_customer` |  | `customer_id` |
| `dim_supplier` |  | `supplier_id` |
| `dim_product` |  | `sku` |
| `dim_carrier` |  | `carrier_code` |
| `dim_port` |  | `port_code` |
| `dim_chokepoint` |  | `chokepoint_code` |
| `dim_lane` |  | `lane_id` |
| `dim_campaign` |  | `campaign_code` |
| `fct_order` | 1 dòng / đơn hàng (đã khử trùng lặp) | `order_id` |
| `fct_order_item` | 1 dòng / dòng hàng | `order_id, item_no` |
| `fct_parcel` | 1 dòng / kiện giao | `parcel_id` |
| `fct_parcel_event` | 1 dòng / sự kiện tracking (khử trùng, timestamp đã chuẩn hóa giờ VN) | `event_id` |
| `fct_inbound_shipment` | 1 dòng / lô inbound | `shipment_id` |
| `fct_po_line` | 1 dòng / dòng PO | `po_id, line_no` |
| `fct_inventory_daily` | 1 dòng / ngày / kho / SKU | `snapshot_date, warehouse_id, sku` |
| `fct_return` |  | `return_id` |
| `fct_review` |  | `review_id` |
| `fct_funnel_daily` | 1 dòng / ngày x kênh x thiết bị x ngành x vùng | `session_date, channel, device, category, region` |
| `fct_session_sample` | Mẫu 2% session | `session_id` |
| `agg_cohort_retention` | 1 dòng / tháng cohort x nhóm cohort x số tháng kể từ đơn đầu | `cohort_month, cohort_group, months_since_first` |
| `fct_port_daily` | 1 dòng / cảng / ngày | `port_code, date` |
| `fct_chokepoint_daily` | 1 dòng / chokepoint / ngày | `chokepoint_code, date` |
| `fct_weather_daily` |  | `province_code, date` |
| `fct_gscpi_monthly` |  | `month_start` |
| `dq_issue_log` | 1 dòng / (bảng nguồn, khóa bản ghi, loại lỗi) được phát hiện | `issue_id` |
| `pipeline_run_log` | 1 dòng / lần chạy pipeline | `run_id` |

### marts.dim_date
1 dòng / ngày từ 2019-01-01 tới ops_cutoff_date + 60 ngày

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `date_key` | int | PK | YYYYMMDD |
| `date` | date | not null |  |
| `year` | int | not null |  |
| `quarter` | int |  |  |
| `month` | int | not null; ∈ [1, 12] |  |
| `month_name` | string |  | Tháng 1..Tháng 12 |
| `iso_week` | int |  |  |
| `day_of_week` | int | not null; ∈ [1, 7] | 1=Thứ 2 ... 7=Chủ nhật |
| `is_weekend` | bool | not null |  |
| `is_vn_holiday` | bool | not null | Ngày lễ cố định + các ngày Tết (tet-1..tet+3) |
| `is_tet_period` | bool | not null | Thuộc cửa sổ TETOFF |
| `campaign_code` | string |  | Chiến dịch có multiplier cao nhất trong ngày (null nếu không) |

### marts.dim_province
34 tỉnh/thành sau 01/07/2025

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `province_code` | string | PK |  |
| `province_name` | string | not null |  |
| `region` | string | not null; ∈ {north, central, south} | north | central | south |
| `serving_warehouse_id` | string | not null |  |
| `lat` | float | not null |  |
| `lon` | float | not null |  |

### marts.dim_warehouse


| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `warehouse_id` | string | PK |  |
| `warehouse_name` | string | not null |  |
| `province_code` | string | not null; FK→dim_province.province_code |  |
| `region` | string | not null |  |
| `lat` | float |  |  |
| `lon` | float |  |  |
| `daily_capacity_orders` | int | not null |  |

### marts.dim_customer


| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `customer_id` | string | PK |  |
| `customer_since` | date | not null |  |
| `province_code` | string | not null; FK→dim_province.province_code | Đã chuẩn hóa về 34 tỉnh |
| `district_type` | string | not null; ∈ {urban, suburban, rural} |  |
| `acquisition_channel` | string |  |  |
| `is_member` | bool |  |  |
| `first_order_date` | date |  |  |
| `lifetime_orders` | int |  | Số đơn không hủy |
| `lifetime_gmv_vnd` | float |  |  |
| `cohort_month` | date |  | Ngày đầu tháng của đơn đầu tiên (null nếu chưa mua) |
| `first_order_is_late` | bool |  | Đơn đầu tiên giao trễ (null nếu chưa giao xong) |
| `first_order_is_damaged` | bool |  |  |
| `last_order_date` | date |  |  |
| `days_since_last_order` | int |  | Tính tới ops_cutoff_date |

### marts.dim_supplier


| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `supplier_id` | string | PK |  |
| `supplier_name` | string |  |  |
| `country_code` | string | not null |  |
| `supply_mode` | string | not null; ∈ {domestic_truck, ocean_import} |  |
| `origin_port_code` | string |  |  |
| `default_lane_id` | string |  |  |

### marts.dim_product


| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `sku` | string | PK | Đã chuẩn hóa chữ hoa, không khoảng trắng |
| `product_name` | string |  |  |
| `category` | string | not null |  |
| `subcategory` | string |  |  |
| `brand` | string |  |  |
| `supplier_id` | string | not null; FK→dim_supplier.supplier_id |  |
| `origin_country` | string |  |  |
| `unit_cost_usd` | float | not null |  |
| `list_price_vnd` | float | not null |  |
| `weight_kg` | float | not null; ∈ [0.01, 200] | Đã điền khuyết (impute) nếu thiếu |
| `volume_cm3` | float |  |  |
| `is_fragile` | bool |  |  |
| `is_bulky` | bool |  |  |

### marts.dim_carrier


| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `carrier_code` | string | PK | Gồm cả 'UNKNOWN' cho kiện thiếu hãng |
| `carrier_name` | string | not null |  |
| `carrier_type` | string | not null | last_mile | ocean | unknown |

### marts.dim_port


| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `port_code` | string | PK |  |
| `port_name` | string | not null |  |
| `country_iso3` | string | not null |  |
| `role` | string | not null | origin | destination |
| `portwatch_id` | string |  |  |
| `lat` | float |  |  |
| `lon` | float |  |  |

### marts.dim_chokepoint


| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `chokepoint_code` | string | PK |  |
| `chokepoint_name` | string | not null |  |
| `portwatch_id` | string |  |  |

### marts.dim_lane


| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `lane_id` | string | PK |  |
| `origin_port_code` | string | not null; FK→dim_port.port_code |  |
| `dest_port_code` | string | not null; FK→dim_port.port_code |  |
| `origin_region` | string | not null |  |
| `base_transit_days` | float | not null |  |
| `base_cost_usd_per_teu` | float | not null |  |
| `is_redsea_exposed` | bool | not null |  |
| `lane_label` | string |  | Ví dụ 'Rotterdam → Cái Mép' |

### marts.dim_campaign


| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `campaign_code` | string | PK |  |
| `campaign_name` | string | not null |  |
| `campaign_type` | string | not null |  |
| `discount_pct` | float |  |  |

### marts.fct_order
1 dòng / đơn hàng (đã khử trùng lặp)

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `order_id` | string | PK |  |
| `order_date_key` | int | not null; FK→dim_date.date_key | Theo ngày giờ VN |
| `order_ts_local` | timestamp | not null | Giờ VN (naive, đã chuẩn hóa) |
| `customer_id` | string | not null; FK→dim_customer.customer_id |  |
| `channel` | string | ∈ {web, app, marketplace_a, marketplace_b, social_commerce} |  |
| `campaign_code` | string | FK→dim_campaign.campaign_code |  |
| `payment_method` | string | ∈ {cod, ewallet, card, bank_transfer, bnpl} |  |
| `ship_to_province_code` | string | not null; FK→dim_province.province_code |  |
| `ship_to_district_type` | string |  |  |
| `warehouse_id` | string | not null; FK→dim_warehouse.warehouse_id |  |
| `service_level` | string | not null; ∈ {standard, express, same_day} |  |
| `promised_delivery_date` | date | not null |  |
| `order_status` | string | not null; ∈ {placed, packed, shipped, delivered, cancelled, returned, failed_delivery} |  |
| `cancel_reason` | string |  |  |
| `items_count` | int |  |  |
| `units` | int |  |  |
| `subtotal_vnd` | float |  |  |
| `discount_vnd` | float |  |  |
| `shipping_fee_vnd` | float |  |  |
| `gmv_vnd` | float | not null; ∈ [0, 1000000000] | = subtotal_vnd - discount_vnd (giá trị hàng hóa) |
| `is_cancelled` | bool |  | order_status = 'cancelled' |
| `is_returned` | bool |  | Có ít nhất 1 return |
| `is_first_order` | bool |  | Đơn đầu tiên của khách |
| `device` | string | ∈ {mobile, desktop} |  |
| `order_hour_local` | int |  | 0..23 |
| `minutes_from_cutoff` | float |  | Phút so với 16:00 cùng ngày (âm = trước cutoff) - biến chạy cho RDD |
| `is_after_cutoff` | bool |  | Đặt từ 16:00 trở đi |
| `cogs_vnd` | float |  | Σ qty*unit_cost_usd*fx (dòng không hủy) |
| `landed_freight_vnd` | float |  | Cước inbound phân bổ cho các đơn vị bán |
| `pick_pack_vnd` | float |  |  |
| `last_mile_cost_vnd` | float |  | shipping_cost_vnd + chi phí giao thất bại + hoàn |
| `payment_fee_vnd` | float |  |  |
| `cod_fee_vnd` | float |  |  |
| `return_cost_vnd` | float |  | Hoàn tiền + xử lý trả hàng |
| `cost_to_serve_vnd` | float |  | pick_pack + last_mile + payment + cod + return_handling (không gồm COGS/freight) |
| `net_revenue_vnd` | float |  | 0 nếu hủy; ngược lại gmv_vnd + shipping_fee_vnd - refund_vnd |
| `contribution_margin_vnd` | float |  | net_revenue_vnd - cogs_vnd - landed_freight_vnd - cost_to_serve_vnd |

### marts.fct_order_item
1 dòng / dòng hàng

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `order_id` | string | PK; FK→fct_order.order_id |  |
| `item_no` | int | PK |  |
| `order_date_key` | int | not null; FK→dim_date.date_key |  |
| `sku` | string | not null; FK→dim_product.sku |  |
| `qty` | int | not null; ∈ [1, 100] | > 0 sau làm sạch (dòng lỗi bị loại vào quarantine) |
| `unit_price_vnd` | float | not null |  |
| `discount_vnd` | float |  |  |
| `line_amount_vnd` | float | not null | = qty*unit_price_vnd - discount_vnd |
| `cogs_usd` | float |  | = qty*unit_cost_usd |
| `item_status` | string | not null; ∈ {fulfilled, backordered, cancelled_stockout, cancelled_other, returned, pending} |  |

### marts.fct_parcel
1 dòng / kiện giao

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `parcel_id` | string | PK |  |
| `order_id` | string | not null; FK→fct_order.order_id |  |
| `carrier_code` | string | not null; FK→dim_carrier.carrier_code | 'UNKNOWN' nếu thiếu |
| `service_level` | string | not null |  |
| `warehouse_id` | string | not null; FK→dim_warehouse.warehouse_id | Kho xuất thực tế |
| `is_cross_warehouse` | bool |  |  |
| `dest_province_code` | string | not null; FK→dim_province.province_code |  |
| `zone` | string | not null; ∈ {intra_city, intra_region, inter_region, remote} |  |
| `distance_km` | float |  |  |
| `weight_kg` | float | not null |  |
| `shipping_cost_vnd` | float |  |  |
| `cod_amount_vnd` | float |  |  |
| `order_ts_local` | timestamp |  |  |
| `handover_ts_local` | timestamp |  |  |
| `out_for_delivery_date` | date |  | Ngày OUT_FOR_DELIVERY cuối cùng |
| `delivered_ts_local` | timestamp |  |  |
| `delivered_date` | date |  |  |
| `promised_delivery_date` | date | not null |  |
| `attempts` | int | ∈ [0, 3] |  |
| `parcel_status` | string | not null; ∈ {created, in_transit, delivered, failed, returned_to_sender} |  |
| `fail_reason` | string |  |  |
| `is_damaged` | bool |  |  |
| `order_to_delivery_hours` | float |  | delivered - order_ts |
| `last_mile_hours` | float | ∈ [0, 2000] | delivered - handover |
| `is_on_time` | bool |  | delivered_date <= promised_delivery_date; null nếu chưa giao |
| `days_late` | int |  | max(0, delivered_date - promised); null nếu chưa giao |
| `rain_mm_delivery_day` | float |  | precipitation_sum tại tỉnh đích ngày out_for_delivery |

### marts.fct_parcel_event
1 dòng / sự kiện tracking (khử trùng, timestamp đã chuẩn hóa giờ VN)

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `event_id` | string | PK |  |
| `parcel_id` | string | not null; FK→fct_parcel.parcel_id |  |
| `event_type` | string | not null |  |
| `event_ts_local` | timestamp | not null |  |
| `hub_code` | string |  |  |
| `resource` | string |  |  |
| `event_seq` | int |  | Thứ tự sự kiện sau khi sửa out-of-order |
| `is_ts_corrected` | bool |  | Timestamp đã bị sửa (thiếu tz hoặc sai thứ tự) |

### marts.fct_inbound_shipment
1 dòng / lô inbound

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `shipment_id` | string | PK |  |
| `po_id` | string | not null |  |
| `supplier_id` | string | not null; FK→dim_supplier.supplier_id |  |
| `mode` | string | not null; ∈ {ocean_fcl, ocean_lcl, truck} |  |
| `lane_id` | string | FK→dim_lane.lane_id |  |
| `ocean_carrier_code` | string |  |  |
| `container_type` | string |  |  |
| `teu` | float |  |  |
| `origin_port_code` | string |  |  |
| `dest_port_code` | string |  |  |
| `dest_warehouse_id` | string | not null; FK→dim_warehouse.warehouse_id |  |
| `booking_date` | date | not null |  |
| `atd` | date |  |  |
| `eta_planned` | date |  |  |
| `ata_port` | date |  |  |
| `customs_release_date` | date |  |  |
| `wh_arrival_date` | date |  |  |
| `ocean_transit_days` | float | ∈ [0, 120] | ata_port - atd |
| `eta_delay_days` | float |  | ata_port - eta_planned |
| `port_dwell_days` | float |  | customs_release_date - ata_port |
| `booking_to_wh_days` | float |  | wh_arrival_date - booking_date |
| `freight_cost_usd` | float |  | Đã chuẩn hóa về USD |
| `freight_cost_per_teu_usd` | float | ∈ [0, 20000] |  |
| `surcharge_usd` | float |  |  |
| `gscpi_at_booking` | float |  | GSCPI as-of booking_date |
| `shipment_status` | string | not null |  |

### marts.fct_po_line
1 dòng / dòng PO

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `po_id` | string | PK |  |
| `line_no` | int | PK |  |
| `sku` | string | not null; FK→dim_product.sku |  |
| `supplier_id` | string | not null; FK→dim_supplier.supplier_id |  |
| `warehouse_id` | string | not null; FK→dim_warehouse.warehouse_id |  |
| `po_date` | date | not null |  |
| `po_status` | string |  |  |
| `qty_ordered` | int | not null |  |
| `qty_received` | int |  |  |
| `unit_cost_usd` | float |  |  |
| `fill_rate` | float |  | qty_received/qty_ordered (null nếu chưa nhận) |

### marts.fct_inventory_daily
1 dòng / ngày / kho / SKU

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `snapshot_date` | date | PK |  |
| `date_key` | int |  |  |
| `warehouse_id` | string | PK; FK→dim_warehouse.warehouse_id |  |
| `sku` | string | PK; FK→dim_product.sku |  |
| `on_hand_qty` | int | not null |  |
| `reserved_qty` | int |  |  |
| `available_qty` | int | not null | on_hand - reserved |
| `inbound_open_qty` | int |  |  |
| `backorder_qty` | int |  |  |
| `avg_daily_demand_28d` | float |  |  |
| `days_of_cover` | float |  | available / avg_daily_demand_28d |
| `is_stockout` | bool | not null | available_qty <= 0 |

### marts.fct_return


| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `return_id` | string | PK |  |
| `order_id` | string | not null; FK→fct_order.order_id |  |
| `sku` | string |  |  |
| `qty` | int |  |  |
| `return_reason` | string | not null; ∈ {damaged, late_delivery, wrong_item, not_as_described, changed_mind} |  |
| `requested_date` | date | not null |  |
| `received_date` | date |  |  |
| `refund_vnd` | float |  |  |
| `return_status` | string |  |  |

### marts.fct_review


| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `review_id` | string | PK |  |
| `order_id` | string | not null; FK→fct_order.order_id |  |
| `customer_id` | string |  |  |
| `rating` | int | not null; ∈ [1, 5] |  |
| `review_date` | date | not null |  |
| `is_late_order` | bool |  | Join từ fct_parcel.is_on_time = false |
| `is_damaged_order` | bool |  |  |
| `review_tags` | string |  |  |

### marts.fct_funnel_daily
1 dòng / ngày x kênh x thiết bị x ngành x vùng

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `session_date` | date | PK |  |
| `date_key` | int |  |  |
| `channel` | string | PK |  |
| `device` | string | PK |  |
| `category` | string | PK |  |
| `region` | string | PK |  |
| `sessions` | int | not null |  |
| `product_views` | int | not null |  |
| `stockout_views` | int |  |  |
| `add_to_cart` | int | not null |  |
| `checkout_start` | int | not null |  |
| `orders_placed` | int | not null |  |
| `avg_shipping_fee_shown_vnd` | float |  |  |
| `avg_promised_days_shown` | float |  |  |

### marts.fct_session_sample
Mẫu 2% session

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `session_id` | string | PK |  |
| `session_ts_local` | timestamp | not null |  |
| `customer_id` | string |  |  |
| `channel` | string | not null |  |
| `device` | string | not null |  |
| `region` | string |  |  |
| `category` | string |  |  |
| `viewed_sku` | string |  |  |
| `saw_stockout` | bool |  |  |
| `shipping_fee_shown_vnd` | float |  |  |
| `promised_days_shown` | int |  |  |
| `reached_step` | string | not null; ∈ {session, product_view, add_to_cart, checkout_start, purchase} |  |
| `order_id` | string |  |  |

### marts.agg_cohort_retention
1 dòng / tháng cohort x nhóm cohort x số tháng kể từ đơn đầu

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `cohort_month` | date | PK |  |
| `cohort_group` | string | PK; ∈ {all, first_late, first_on_time} | all | first_late | first_on_time |
| `months_since_first` | int | PK | 0..n |
| `cohort_size` | int | not null |  |
| `active_customers` | int | not null | Khách có >=1 đơn không hủy trong tháng đó |
| `retention_rate` | float | not null; ∈ [0, 1] | active_customers / cohort_size |
| `gmv_vnd` | float |  |  |

### marts.fct_port_daily
1 dòng / cảng / ngày

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `port_code` | string | PK; FK→dim_port.port_code |  |
| `date` | date | PK |  |
| `date_key` | int |  |  |
| `portcalls` | float | not null |  |
| `portcalls_container` | float |  |  |
| `import_volume` | float |  | Theo đơn vị nguồn (metric tons) |
| `export_volume` | float |  |  |
| `portcalls_7d_avg` | float |  |  |
| `portcalls_z` | float |  | z-score 7d avg so với 365 ngày trước (theo generator.yaml) |

### marts.fct_chokepoint_daily
1 dòng / chokepoint / ngày

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `chokepoint_code` | string | PK; FK→dim_chokepoint.chokepoint_code |  |
| `date` | date | PK |  |
| `date_key` | int |  |  |
| `n_total` | float | not null |  |
| `n_container` | float |  |  |
| `capacity` | float |  |  |
| `n_total_7d_avg` | float |  |  |
| `pct_vs_2023_baseline` | float |  | n_total_14d_avg / mean(2023-01-01..2023-10-31) - 1 |

### marts.fct_weather_daily


| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `province_code` | string | PK; FK→dim_province.province_code |  |
| `date` | date | PK |  |
| `date_key` | int |  |  |
| `precipitation_mm` | float | not null |  |
| `rain_mm` | float |  |  |
| `temp_max_c` | float |  |  |
| `temp_min_c` | float |  |  |
| `wind_max_kmh` | float |  |  |
| `weather_code` | int |  |  |
| `is_heavy_rain` | bool |  | precipitation_mm >= 30 |

### marts.fct_gscpi_monthly


| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `month_start` | date | PK |  |
| `gscpi` | float | not null |  |
| `gscpi_mom_change` | float |  |  |

### marts.dq_issue_log
1 dòng / (bảng nguồn, khóa bản ghi, loại lỗi) được phát hiện

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `issue_id` | string | PK |  |
| `source_table` | string | not null | Tên bảng generated |
| `record_key` | string | not null | Cùng định dạng với manifest |
| `defect_type` | string | not null; ∈ {duplicate_record, legacy_province_name, province_alias_variant, timestamp_missing_tz, out_of_order_event, non_positive_qty, missing_weight, sku_format, currency_mismatch, missing_carrier} |  |
| `column_name` | string |  |  |
| `action` | string | not null; ∈ {fixed, quarantined, dropped, imputed} | fixed | quarantined | dropped | imputed |
| `detected_at` | timestamp | not null |  |

### marts.pipeline_run_log
1 dòng / lần chạy pipeline

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `run_id` | string | PK |  |
| `started_at` | timestamp | not null |  |
| `finished_at` | timestamp |  |  |
| `status` | string | not null; ∈ {success, failed} | success | failed |
| `trigger` | string |  | local | github_actions | backfill |
| `ops_cutoff_date` | date | not null |  |
| `rows_ingested` | int |  |  |
| `rows_generated` | int |  |  |

## 6b. Lớp analytics — kết quả phân tích (Phase 6–7, nguồn cho Power BI)

Ghi vào DuckDB schema `analytics` (bằng Python sau khi phân tích), xuất ra `exports/powerbi/analytics_<bảng>.parquet`.

| Bảng | Phase | PK |
|---|---|---|
| `chokepoint_events` | 6 | `chokepoint_code, start_date, direction` |
| `customer_scores` | 6 | `customer_id` |
| `process_variants` | 7 | `variant_id` |
| `forecast` | 7 | `series_id, model, forecast_origin, target_date` |
| `safety_stock` | 7 | `warehouse_id, sku` |
| `lp_allocation` | 7 | `scenario, province_code, warehouse_id, carrier_code` |
| `scenario_results` | 7 | `scenario_id, metric` |
| `shap_importance` | 7 | `model, feature` |

### analytics.chokepoint_events
Phase 6

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `chokepoint_code` | string | PK |  |
| `start_date` | date | PK |  |
| `end_date` | date |  |  |
| `direction` | string | PK | drop | surge |
| `magnitude_pct` | float |  | % thay đổi so với baseline (âm = giảm) |
| `method` | string |  | ví dụ pelt+stl_zscore |

### analytics.customer_scores
Phase 6

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `customer_id` | string | PK |  |
| `recency_days` | int |  |  |
| `frequency` | int |  |  |
| `monetary_vnd` | float |  |  |
| `rfm_segment` | string |  | Champions, Loyal, At Risk, Hibernating... |
| `cluster_id` | int |  |  |
| `cluster_name` | string |  |  |
| `p_alive` | float |  | BG/NBD |
| `expected_orders_12m` | float |  | BG/NBD |
| `clv_12m_vnd` | float |  | BG/NBD x Gamma-Gamma (theo contribution margin) |
| `churn_prob_180d` | float |  | Mô hình phân loại churn |

### analytics.process_variants
Phase 7

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `variant_id` | string | PK |  |
| `variant_path` | string |  | Chuỗi event_type nối bằng ' > ' |
| `cases` | int |  |  |
| `case_share` | float |  |  |
| `median_hours` | float |  | order -> kết thúc |
| `p90_hours` | float |  |  |
| `is_happy_path` | bool |  |  |

### analytics.forecast
Phase 7

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `series_id` | string | PK | national | <warehouse_id> | <warehouse_id>|<category> | port:<port_code> |
| `level` | string |  | national | warehouse | warehouse_category | port |
| `model` | string | PK | Tên mô hình; 'reconciled' cho dự báo đã hòa hợp |
| `forecast_origin` | date | PK |  |
| `target_date` | date | PK |  |
| `horizon` | int |  | ngày (hoặc tuần cho port) |
| `yhat` | float |  |  |
| `yhat_p10` | float |  |  |
| `yhat_p50` | float |  |  |
| `yhat_p90` | float |  |  |
| `actual` | float |  | null nếu tương lai |

### analytics.safety_stock
Phase 7

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `warehouse_id` | string | PK |  |
| `sku` | string | PK |  |
| `abc_class` | string |  | A | B | C |
| `xyz_class` | string |  | X | Y | Z |
| `service_level_target` | float |  |  |
| `demand_mean_daily` | float |  |  |
| `demand_sd_daily` | float |  |  |
| `lead_time_mean_days` | float |  |  |
| `lead_time_sd_days` | float |  |  |
| `safety_stock_units` | float |  |  |
| `reorder_point_units` | float |  |  |
| `current_reorder_point_units` | float |  | Ước tính từ hành vi đặt PO thực tế |

### analytics.lp_allocation
Phase 7

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `scenario` | string | PK | current | optimized |
| `province_code` | string | PK |  |
| `warehouse_id` | string | PK |  |
| `carrier_code` | string | PK |  |
| `parcels_per_day` | float |  |  |
| `cost_per_parcel_vnd` | float |  |  |
| `expected_otd` | float |  |  |

### analytics.scenario_results
Phase 7

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `scenario_id` | string | PK |  |
| `scenario_name` | string |  |  |
| `metric` | string | PK | revenue_at_risk_vnd | stockout_days | extra_freight_usd | otd_drop_pp ... |
| `p05` | float |  |  |
| `p50` | float |  |  |
| `p95` | float |  |  |
| `n_sims` | int |  |  |

### analytics.shap_importance
Phase 7

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `model` | string | PK |  |
| `feature` | string | PK |  |
| `mean_abs_shap` | float |  |  |
| `rank` | int |  |  |

## 7. Ước lượng quy mô (để tránh vượt giới hạn Git/Power BI)

| Bảng | Số dòng ước tính (2022 → cuối 2026) |
|---|---|
| fct_order | ~500–650 nghìn |
| fct_order_item | ~0.9–1.1 triệu |
| fct_parcel_event | ~2.5–3 triệu |
| fct_inventory_daily | ~2.2 triệu (chỉ SKU có bán tại kho) |
| fct_inbound_shipment | ~8–12 nghìn |
| fct_funnel_daily | ~150–250 nghìn |
| fct_session_sample | ~0.6–0.9 triệu (mẫu 2%) |
| fct_port_daily / fct_chokepoint_daily | ~25 nghìn / ~20 nghìn |
| Tổng Parquet (zstd) | ~120–200 MB |

Power BI: `fct_parcel_event` và `fct_session_sample` **không** nạp vào model (chỉ dùng cho phân tích); các bảng còn lại < 1,5 triệu dòng, phù hợp Power BI Pro (1 GB/dataset).
