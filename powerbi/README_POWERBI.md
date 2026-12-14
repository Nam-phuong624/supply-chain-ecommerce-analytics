# LogiPulse VN — Power BI (PBIP: TMDL + PBIR)

Dự án Power BI được lưu dưới dạng **văn bản** (Power BI Project) để version control và kiểm thử tự động.
Toàn bộ thư mục `powerbi/` được sinh tất định bởi `python -m logipulse.export.pbip` từ `contracts/*.yml`.
Nếu chỉnh giao diện trong Desktop, hãy commit thay đổi PBIR do Desktop ghi lại và **không** chạy lại bộ sinh, vì bộ sinh sẽ ghi đè các chỉnh sửa đó.

## 1. Chuẩn bị dữ liệu
```powershell
.venv\Scripts\python.exe run.py export     # -> exports\powerbi\*.parquet + _manifest.json + reports\kpis\expected_kpis.csv
```
36 file Parquet được xuất ra: toàn bộ marts (trừ `pipeline_run_log`) và `analytics_<bảng>`.
Riêng `fct_parcel_event` và `fct_session_sample` có xuất nhưng không nạp vào model vì quá lớn hoặc chỉ là mẫu.

## 2. Mở & đặt DataRoot
1. Cài Power BI Desktop (đã mở thử được trên bản 2.144). Nếu không mở được `.pbip`, bật *Preview features → Power BI Project (.pbip) save option*, *TMDL view* và *PBIR*.
   Bản đồ cần bật *File → Options → Global → Security → Use Map and Filled Map visuals*.
2. Mở `powerbi/LogiPulse.pbip`.
3. Vào *Transform data → Edit parameters*. Đặt **DataRoot** = đường dẫn tuyệt đối tới `exports\powerbi\`, có dấu `\` ở cuối, ví dụ `E:\logipulse-vn\exports\powerbi\`.
4. Bấm **Refresh**.

Mọi bảng đều đọc qua hàm `fnLoad(name)`:
- Nếu DataRoot là đường dẫn local, hàm dùng `Parquet.Document(File.Contents(DataRoot & name & ".parquet"))`.
- Nếu DataRoot bắt đầu bằng `http`, hàm dùng `Parquet.Document(Web.Contents(DataRoot, [RelativePath = name & ".parquet"]))`. URL gốc tĩnh giúp Power BI Service chấp nhận scheduled refresh (không bị coi là dynamic data source).

## 3. Refresh trên Power BI Service
- **Repo public:**
  1. Publish báo cáo.
  2. Trong *Settings → Parameters*, đổi `DataRoot` = `https://raw.githubusercontent.com/<user>/logipulse-vn/data-store/exports/powerbi/`.
  3. Đặt credentials *Anonymous* cho Web.
  4. Đặt scheduled refresh sau giờ chạy GitHub Actions `daily-pipeline`.
- **Repo private:** có hai cách.
  - Đồng bộ `exports/powerbi` lên OneDrive/SharePoint và dùng connector SharePoint Folder.
  - Hoặc cài **on-premises data gateway** (personal mode) trên máy có thư mục `exports/powerbi`, rồi map nguồn File vào gateway.

## 4. Mô hình
- **Star schema** theo `contracts/marts_contract.yml`, gồm 37 relationship dim → fact (1-*, lọc một chiều).
- `dim_date` được đánh dấu Date table (`dataCategory: Time`, key = `date`).
- **Quan hệ inactive:**
  - `fct_parcel.delivered_date` và `fct_inbound_shipment.ata_port` → `dim_date`. Measure `OTD % by Delivery Date` và `Inbound Transit by Arrival` dùng `USERELATIONSHIP`.
  - `fct_parcel.dest_province_code` → `dim_province`. Quan hệ này để inactive nhằm tránh đường lọc mơ hồ qua `fct_order`. Measure `OTD % by Dest Province` dùng `USERELATIONSHIP` + `CROSSFILTER`.
- **Measures:** 76 measure, nằm trong `_Measures` và các bảng what-if, chia theo thư mục hiển thị.
- **Calculation group** `_TimeCalc`: Current / LY / YoY / YoY % / MTD / YTD.
- **Field parameter** `_FieldParams` (`NAMEOF`): đổi KPI trên trang Executive.
- **What-if** (`GENERATESERIES` + `SELECTEDVALUE`):
  - Số tháng đi vòng.
  - % tăng cước.
  - Độ nhạy hết hàng.
  - Ba tham số này cấp đầu vào cho measure `Scenario Revenue Impact`.
- **Pareto/ABC:** `Cumulative GMV %` và `SKU GMV Rank` dùng `RANKX`.
- **SPC p-chart:** `OTD UCL` / `OTD LCL` = p̄ ± 3·sqrt(p̄(1−p̄)/n).

## 5. Trang báo cáo (12)
- Executive Overview
- Global Disruption Monitor
- Inbound Supply
- Inventory & Stockout
- Last-Mile Delivery
- Customer Lifecycle & Funnel
- Root Cause & What-if
- Cost to Serve & Network
- Forecasts
- Data Quality & Freshness
- Province Detail (drill-through)
- Map Tooltip (tooltip page)

Năm bookmark kể chuyện "từ eo biển tới giỏ hàng" nằm trong `definition/bookmarks/`.

### Visual AI cần kiểm tra thủ công
- **Key Influencers** (trang Root Cause & What-if):
  - Mục tiêu là measure `Avg Rating` (model cấm implicit measure), giải thích bằng giao trễ / hư hỏng, *Expand by* `review_id`.
  - Desktop mặc định hỏi yếu tố làm điểm *Increase*; đổi sang *Decrease* để xem nguyên nhân rating thấp.
  - Ghi chú: đây là **tương quan**. Kết quả nhân quả nằm ở DiD/RDD (reports/phase6).
- **Decomposition Tree** (cùng trang):
  - Phân tích `OTD %` theo hãng → vùng → kho.
  - Bấm dấu `+` để chọn AI split *High value / Low value*.
- **Anomaly detection** (trang Global Disruption Monitor):
  1. Chọn line chart "Ba tuyến bị ảnh hưởng". Desktop chỉ bật được khi biểu đồ có một đường: bỏ *Legend* và lọc còn một eo biển.
  2. Vào *Analytics pane → Find anomalies → On*, đặt sensitivity khoảng 70%.
  3. Đối chiếu với bảng sự kiện PELT bên cạnh (`analytics_chokepoint_events`).
- Không dùng visual Q&A (Microsoft đã ngừng hỗ trợ).

## 6. Xác nhận thủ công (sau khi /goal hoàn tất)
1. Mở `LogiPulse.pbip`, đặt DataRoot, rồi Refresh. Không được có lỗi tải bảng.
2. Mở trang **Data Quality & Freshness**. Đối chiếu GMV, Orders, OTD %, Avg Rating với `reports/kpis/expected_kpis.csv` (dòng `scope = all`; Avg Rating nằm ở trang Executive Overview). Sai lệch phải < 0.1%.
3. Đóng mà **không lưu**. Desktop lưu lại sẽ ghi khác bộ sinh và làm test `test_committed_pbip_matches_generator` fail.
4. Chạy `python run.py gate 8 --confirm-manual`.

## 7. Giới hạn đã biết
- Đã mở và Refresh trên Desktop 2.144, xem 11 trang. Chưa xem được: visual bản đồ (bị tắt trong cài đặt bảo mật của máy thử) và trang Map Tooltip.
- `Contribution Margin` tính trên mọi đơn (theo spec 05), thấp hơn KPI `contribution_margin_total_vnd` (chỉ đơn không hủy) khoảng 0,16%.
- Bộ sinh có kiểm tra mọi cột và measure mà visual tham chiếu đều tồn tại trong model.
- Theme tùy biến nằm ở `StaticResources/RegisteredResources/LogiPulseTheme.json`. Nếu Desktop báo thiếu base theme, chọn *View → Themes → Default*, rồi lưu lại.
