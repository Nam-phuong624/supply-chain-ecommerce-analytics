# 03 — Đặc tả bộ sinh dữ liệu vận hành (Synthetic Operations Generator)

> Tham số: `config/generator.yaml` (FILE KHÓA). Schema đầu ra: `contracts/generated_contract.yml` (FILE KHÓA).
> Mục tiêu: mô phỏng **LP Commerce** — nhà bán lẻ TMĐT hư cấu tại Việt Nam, nhập hàng từ VN/CN/KR/JP/US/EU,
> bán qua web/app/marketplace, giao toàn quốc từ 3 kho. Mọi kết quả vận hành chịu tác động của **tín hiệu thật**
> (PortWatch, GSCPI, thời tiết) theo các công thức dưới đây.

## 1. Nguyên tắc thiết kế

| Nguyên tắc | Yêu cầu cụ thể |
|---|---|
| Mô phỏng theo ngày (day-step) | Vòng lặp từng ngày `d`; trạng thái mang sang ngày sau (đơn đang mở, kiện đang giao, tồn kho, lô đang chạy, backorder) |
| Chỉ dùng thông tin đã có tại ngày `d` | Không nhìn trước dữ liệu vĩ mô tương lai. Sự kiện phụ thuộc dữ liệu ngày tương lai được giữ trong state, chốt khi mô phỏng tới ngày đó |
| Tất định (deterministic) | RNG theo ngày: `np.random.default_rng([seed, yyyymmdd, stream_id])`; thực thể tĩnh sinh từ `seed`. Cùng seed + cùng input → output giống hệt |
| Idempotent | Chạy lại cùng khoảng ngày không sinh trùng (xóa phần output của khoảng đó trước khi ghi, khôi phục state snapshot) |
| Không lộ sự thật ẩn | Không xuất cột `routing`, `is_diverted`, multiplier chiến dịch, hệ số ground truth |
| Hiệu năng | Backfill 2022→nay ≤ 20 phút trên laptop (vectorize theo ngày bằng numpy/pandas, không lặp từng đơn trong Python nếu tránh được) |

## 2. CLI (hợp đồng — được kiểm thử)

```
python run.py generate
    # tiếp tục từ state (ngày cuối đã mô phỏng + 1) tới ops_cutoff_date; lake mặc định data/lake
python run.py generate --start 2024-01-01 --end 2024-01-14 --lake <DIR> [--seed 7] [--macro-lake data/lake]
    # nếu <DIR> không có state ở (start-1): COLD START tại start (khởi tạo thực thể + tồn kho ban đầu)
    # nếu đã có output cho ngày >= start: xóa output đó, khôi phục snapshot state tại start-1 rồi sinh lại
    # nếu thiếu state (start-1) mà lake còn output TRƯỚC start: báo lỗi, không xóa gì (ADR-014)
```

- `ops_cutoff_date = min(max(date) của portwatch_ports cho 4 cảng VN, max(date) của portwatch_chokepoints cho chokepoint bắt buộc, max(date) weather cho 34 tỉnh)`.
- Ghi output: `<lake>/generated/<table>/year_month=YYYY-MM/part-<start>_<end>.parquet` (zstd). Compaction tháng đã đóng → `part-compacted.parquet` (nội dung không đổi).
- State: `<lake>/_state/current/` + snapshot cuối mỗi lần chạy `<lake>/_state/snapshots/<YYYY-MM-DD>/` (giữ 10 snapshot gần nhất + snapshot cuối mỗi tháng).
- Bảng có `updated_at` là **change log (CDC)**: mỗi lần trạng thái thay đổi → ghi 1 phiên bản mới. Staging lấy bản mới nhất theo `updated_at`.
- Bảng sự kiện append-only; ~3% sự kiện có `published_date = event_date + 1..2` (late-arriving) — sự kiện có `published_date > end` được giữ trong state và phát hành ở lần chạy sau.

## 3. Khởi tạo thực thể (từ seed, không phụ thuộc ngày)

| Thực thể | Quy tắc |
|---|---|
| Suppliers | Số lượng theo `scale.n_suppliers`; NCC nước ngoài gắn cảng xuất xứ + lane mặc định theo `lanes.csv` (CN chia đều Shanghai/Ningbo/Shenzhen; KR→L05; JP→L06; US→L07; EU→L08/L09/L10 theo kho đích) |
| Products | 420 SKU; ngành theo `categories.sku_share`; nguồn cung theo `src_*`; giá log-normal quanh `price_vnd_median`; `unit_cost_usd = list_price_vnd/25000 × U(0.35, 0.55)`; 10% SKU có `launch_date` rải trong kỳ mô phỏng |
| Customers | 25.000 khách ban đầu (`customer_since` 2019–2021, đều đang 'sống'), tỉnh theo `demand_weight`, `lambda_i ~ Gamma` độc lập với tỉnh/kênh; khách mới sinh hằng ngày để bù phần đơn còn thiếu |
| Mức phổ biến SKU | Zipf (s=1.1) trong mỗi ngành, cố định theo seed |
| Tồn kho ban đầu | `initial_days_of_cover` × nhu cầu kỳ vọng cho mỗi (kho, SKU) |

## 4. Vòng lặp mô phỏng ngày `d`

1. **Lịch**: thứ, `campaign_code` (multiplier lớn nhất nếu trùng), cửa sổ Tết (`tet_dates.csv`).
2. **Nhận hàng inbound** đến kho trong ngày → cộng `on_hand` (trước khi xử lý đơn); giải phóng backorder theo FIFO.
3. **Nhu cầu**: `λ_d = base × (1+g)^(t/365) × weekly[dow] × (1 + A·sin(2π(doy−244)/365)) × campaign_mult`; số đơn `N_d ~ NegBin(mean=λ_d, k=40)`.
4. **Tạo đơn**: chọn khách (khách cũ còn 'sống' theo trọng số `lambda_i`, phần còn lại là khách mới — xem 6b yaml), thiết bị (app luôn mobile), tỉnh nhận = tỉnh khách (5% địa chỉ khác), kho = `serving_warehouse_id`, kênh, thanh toán, dịch vụ (`same_day` chỉ khi intra_city, ngược lại nâng thành express); số dòng & số lượng theo `scale`; giảm giá chiến dịch áp cho 70% dòng. Giờ đặt theo phân phối giờ (đỉnh 20–22h; ngày chiến dịch có đỉnh 0–1h).
   - Quy tắc tiền: `subtotal = Σ qty×unit_price`; `discount (đơn) = Σ discount dòng`; `total = subtotal − discount + shipping_fee`.
5. **Phân bổ tồn kho**: theo thứ tự thời gian đặt. Thiếu hàng → `stockout_item_cancel_prob` hủy dòng (`cancelled_stockout`), còn lại `backordered` (chờ ≤ 14 ngày rồi hủy). Mọi dòng bị hủy → đơn `cancelled`, `cancel_reason = stockout`. Hủy khác: customer_request 3%, payment_failed 1.5% (trả trước), fraud_check 0.3%, address_issue 0.5%.
6. **Xử lý trong kho (có mốc cutoff 16:00 — phục vụ RDD)**:
   - `release_ts = order_ts` nếu đặt trước 16:00, ngược lại 07:00 sáng hôm sau. Đây là **cơ chế duy nhất** thay đổi đột ngột tại 16:00 (không thay đổi giá, kênh, hãng… tại mốc này) để thiết kế RDD hợp lệ.
   - Sự kiện kho: ORDER_RELEASED → PICK_STARTED → PICKED → PACKED → HANDED_OVER (`resource` = `WH_WAVE_AM/PM`). 2% lấy sai hàng → PICK_STARTED lặp lại (biến thể quy trình cho process mining).
   - `pack_hours ~ N(6,3)` + `10 × max(0, orders_d/capacity − 1)` giờ khi quá tải; không bàn giao 22h–6h.
   - **Công suất hãng** (`carrier_capacity.csv`, tăng 20%/năm, ×1.8 ngày chiến dịch): vượt công suất → chuyển hãng còn chỗ; hết chỗ → bàn giao trễ 1 ngày.
   - **Xuất kho chéo**: dòng hàng hết ở kho mặc định nhưng còn ở kho khác → 50% xuất từ kho khác (`parcels.is_cross_warehouse = true`, zone/khoảng cách/chi phí tính theo kho xuất). Tạo dữ liệu quan sát cho bài toán LP phân bổ tỉnh–kho–hãng.
7. **Giao chặng cuối**:
   - `zone` theo quy tắc trong yaml; hãng theo `carrier_mix` lọc theo dịch vụ hỗ trợ.
   - `hours_0 = base_delivery_hours[service][zone] × carrier_speed_multiplier × LogNormal(0, 0.25)`.
   - Ngày giao dự kiến `OFD_date = date(handover_ts + hours_0)`; **chờ tới khi mô phỏng tới `OFD_date`** để đọc `rain_mm` thật tại tỉnh đích.
   - `last_mile_hours = hours_0 + 5.0 × min(rain_mm, 80)/10` (← ground truth `rain_lastmile_delay_hours_per_10mm`).
   - Giao thất bại với xác suất theo yaml (COD cao hơn, mưa > 30mm thêm 4%); mỗi lần thất bại +24h; quá 3 lần → `returned_to_sender`.
   - Tracking events: ARRIVED_HUB (inter_region/remote), [MISROUTED 1.5% → +18..30h], [ADDRESS_CORRECTED 1–2% → +12h], OUT_FOR_DELIVERY, [DELIVERY_ATTEMPT_FAILED], DELIVERED | RETURN_TO_SENDER (`resource` = carrier_code).
   - `promised_delivery_date` theo `promised_days` (+1 nếu đặt sau 16:00, + số ngày TETOFF). `is_late = delivered_date > promised`.
8. **Sau giao**: hư hỏng (`damage_prob`), đánh giá (xác suất & phân phối sao theo yaml; hư hỏng ưu tiên phân phối `damaged`), trả hàng (`return_prob_extra` + tỷ lệ nền ngành).
   - **Thanh toán** (`payments`): 1 dòng/đơn; `payment_fee_vnd` theo `cost_rates.csv`; COD: `cod_fee_vnd = 0.8% × cod_amount`, trạng thái `cod_collected`/`cod_failed`.
   - **Vòng đời khách** (mục 6b yaml): khi đơn kết thúc (giao/hoàn), quyết định khách "rời bỏ" với xác suất 0.30 (0.45 nếu là ĐƠN ĐẦU và giao trễ; 0.60 nếu hư hỏng; ×0.8 nếu member). Khách còn "sống" được chọn làm người mua ở các ngày sau theo trọng số `lambda_i` (Gamma, TB 4 đơn/năm). Không lộ trạng thái sống/chết ra dữ liệu.
8b. **Phễu (sessions)** — sinh SAU khi biết số đơn của ngày, suy ngược số phiên:
   - Với mỗi ô (ngày × kênh × thiết bị × ngành × vùng): biết `orders_placed` (đúng bằng số đơn đã sinh). Tỷ lệ bước theo `funnel.base_step_rates`, nhân hệ số thiết bị; view rơi vào SKU hết hàng với xác suất = tỷ lệ hết hàng (trọng số phổ biến) → `P(cart)` × 0.45 (← ground truth `stockout_view_cart_drop` = 0.55); `P(purchase|checkout)` giảm theo phí ship & số ngày cam kết hiển thị.
   - Suy ngược: `checkout_start ≈ orders/p_purchase`, `add_to_cart ≈ checkout/p_checkout`, … dùng phân phối nhị thức nghịch (negative binomial) để có số nguyên nhất quán và giảm dần.
   - `sessions_sample`: lấy mẫu 2% phiên ở mức chi tiết, sinh hành vi từng phiên theo đúng các xác suất trên; phiên mua gắn `order_id` thật.
9. **Tồn kho cuối ngày** → `inventory_daily` (chỉ cặp kho–SKU có phát sinh trong 90 ngày gần nhất hoặc còn tồn).
10. **Bổ sung hàng (s, S)**: xét mỗi (kho, SKU) cuối ngày; tạo PO (gom theo NCC/kho/tuần). NCC sẵn hàng sau `production_lead_days` (trễ theo `on_time_ready_rate`).
11. **Inbound đường biển**:
    - Booking khi PO sẵn hàng; khởi hành chuyến gần nhất theo `sailings_per_week`; chọn container theo `container_choice`; hãng tàu theo `ocean_carrier_mix`.
    - **Đi vòng Biển Đỏ** (chỉ lane `is_redsea_exposed`): tín hiệu = TB 14 ngày `n_total` BAB_EL_MANDEB / TB 2023-01-01..2023-10-31 tính tại `atd`; vào chế độ đi vòng khi < 0.60, thoát khi > 0.75 (hysteresis).
    - `transit_days = base + 12.0×is_diverted + 0.8×max(0, z_origin) + N(0, transit_sd)` (← ground truth `redsea_diversion_extra_transit_days`).
    - `eta_planned = atd + base_transit_days` (lịch công bố không tính đi vòng).
    - Tại cảng VN: `port_dwell = 1.5 + 1.2×max(0, z_dest) + Gamma(2, 0.5)`, chờ tới ngày `ata_port` để đọc `z_dest` thật; hải quan theo yaml; về kho theo `port_to_wh_days`.
    - **Cước**: `freight_cost_usd = teu × base_cost × max(0.5, 1 + 0.18×GSCPI_asof(booking)) × 1.35^is_diverted × LogNormal(0, 0.08)` + phụ phí mùa cao điểm (← ground truth `gscpi_freight_cost_sensitivity`). `GSCPI_asof(d)` = giá trị tháng M dùng được từ ngày 6 của tháng M+1.
    - Nội địa (`truck`): lead time theo `domestic_truck_lead_days`, không có lane/cảng.
12. **z-score cảng**: `z = (portcalls_7d_avg − mean_365d) / sd_365d` theo ngày, chỉ dùng dữ liệu ≤ ngày đang xét.

## 5. Cài lỗi dữ liệu (defects) & manifest

- Áp dụng **sau** khi mô phỏng xong, lúc ghi output: chọn ngẫu nhiên (RNG riêng `stream_id=999`) theo `defects.<type>.rate` trên bản ghi của bảng tương ứng.
- Mỗi lỗi ghi 1 dòng vào `generated/_defects` với `source_table`, `record_key`, `defect_type`, `column_name`, `injected_date`.
- Cách cài:
  - `duplicate_record`: ghi thêm 1 bản sao y hệt (cùng `updated_at`).
  - `legacy_province_name`: thay bằng `legacy_name`/`legacy_name_ascii` (dòng `merged`) **ứng với đúng tỉnh mới**.
  - `province_alias_variant`: thay bằng một alias của đúng tỉnh (chỉ với tỉnh có alias).
  - `timestamp_missing_tz`: đổi về UTC và bỏ offset (`2024-03-01T01:15:00`).
  - `out_of_order_event`: dịch timestamp sự kiện trung gian (ARRIVED_HUB/OUT_FOR_DELIVERY) về trước mốc liền trước 1–6 giờ.
  - `non_positive_qty`: qty = 0 hoặc −qty.
  - `missing_weight`: null; `sku_format`: chữ thường và/hoặc khoảng trắng thừa.
  - `currency_mismatch`: `freight_cost × 25000`, giữ `freight_currency='USD'`.
  - `missing_carrier`: null.
- Một bản ghi có thể dính nhiều loại lỗi; manifest ghi từng loại.

## 6. Kiểm tra nội bộ Claude Code nên tự viết (tests/unit)

- Tất định: 2 lần sinh 7 ngày cùng seed → hash giống nhau.
- Bảo toàn tồn kho: `on_hand(d) = on_hand(d−1) + received − shipped + adjustments`.
- Không có sự kiện nào có timestamp > `end` 23:59 (trừ khi bị cài lỗi out_of_order? — không, lỗi chỉ dịch lùi).
- Đơn đặt sau `ops_cutoff_date` = 0.
- Tỷ lệ lỗi trong manifest ≈ `rate` (±30%).
- Ước lượng nhanh trên dữ liệu sinh: transit lane EU trong giai đoạn đi vòng − ngoài giai đoạn ≈ 12 ngày.
- `Σ orders_placed (sessions_daily_agg)` = số đơn theo ngày; phễu giảm dần qua các bước.
- Promised days nhảy +1 đúng tại 16:00 và không có bước nhảy ở 14:00/18:00.
- Tỷ lệ mua lần 2 trong 180 ngày: nhóm đơn đầu trễ / đúng hạn ≈ 0.79 (khách không member, đơn đầu không hư hỏng).
