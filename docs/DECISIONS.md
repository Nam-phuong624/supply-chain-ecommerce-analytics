# DECISIONS — Nhật ký quyết định thiết kế (ADR)

Mỗi quyết định là một mục `## ADR-XXX: <tiêu đề>` gồm: **Bối cảnh**, **Quyết định**, **Phương án đã cân nhắc**, **Hệ quả**.

## ADR-000: Khóa tiêu chí nghiệm thu bằng fingerprint
**Bối cảnh:** Agent tự triển khai và tự kiểm thử có rủi ro nới lỏng test.
**Quyết định:** Kiểm thử nghiệm thu, contract và cấu hình sự thật được khóa (gates/LOCK + git tag kit-v1).
**Hệ quả:** Muốn đổi tiêu chí phải do con người chủ động mở khóa và tạo fingerprint mới.

## ADR-001: Điều phối bằng `run.py` + `commands.py` import lười
**Bối cảnh:** Windows không có `make`; `run.py --help` phải nhanh và hợp đồng CLI cố định.
**Quyết định:** mỗi subcommand ánh xạ tới `module:function` trong `commands._IMPL`, import khi gọi; module chưa có → exit 3.
**Phương án đã cân nhắc:** Typer/Click (đổi hợp đồng CLI), Makefile (không chạy trên Windows).
**Hệ quả:** thêm subcommand mới chỉ cần thêm module; test unit kiểm tra mọi subcommand có hàm.

## ADR-002: Xác thực push qua credential helper `gh auth git-credential` (repo-local)
**Bối cảnh:** Git Credential Manager không có thông tin đăng nhập và bị tắt tương tác; `gh` CLI đã đăng nhập.
**Quyết định:** `git config --local credential.https://github.com.helper '!gh auth git-credential'` (reset helper hệ thống cho github.com).
**Phương án đã cân nhắc:** `gh auth setup-git` (sửa cấu hình global — tránh), lưu token vào remote URL (cấm).
**Hệ quả:** push tự động, không token nào nằm trong repo; người dùng có thể gỡ bằng `git config --local --unset-all credential.https://github.com.helper`.

## ADR-003: Đổi endpoint PortWatch cảng sang `Daily_Ports_Data`; GSCPI đọc bằng xlrd
**Bối cảnh:** `Daily_Trade_Data` trong `config/sources.yaml` trả lỗi ArcGIS 499 (không tồn tại). File GSCPI `.xlsx` thực chất là `.xls`.
**Quyết định:** dùng `Daily_Ports_Data` (cùng schema: portcalls*, import*, export*); thêm `xlrd>=2.0.1`.
**Phương án đã cân nhắc:** `Daily_Trade_Data_WLD/REG` (dữ liệu tổng hợp theo quốc gia/vùng, không theo cảng) — loại.
**Hệ quả:** contract raw giữ nguyên; endpoint và mapping ghi ở `docs/SOURCE_NOTES.md`.

## ADR-004: Lake raw phân vùng theo năm, upsert ghi lại phân vùng bị ảnh hưởng
**Bối cảnh:** nguồn bị điều chỉnh (revision) và cần incremental rẻ.
**Quyết định:** `raw/<source>/year=YYYY/part-0.parquet`; mỗi lần ingest kéo `watermark − lookback` rồi upsert theo `(entity_id, date)` giữ `_ingested_at` mới nhất; GSCPI tải lại toàn bộ + lưu vintage.
**Phương án đã cân nhắc:** append file mới mỗi lần (phải dedupe khi đọc, dễ trùng khóa); Delta/Iceberg (quá nặng).
**Hệ quả:** khóa luôn duy nhất trên đĩa; lần chạy hằng ngày chỉ viết lại phân vùng năm hiện tại.

## ADR-005: Bộ sinh day-step có state snapshot, phân vùng tháng, lịch sử đóng băng
**Bối cảnh:** dữ liệu vận hành phải chạy được incremental hằng ngày, tất định, idempotent, và nhất quán với backfill.
**Quyết định:** mô phỏng từng ngày. Snapshot trạng thái (khách, tồn kho, đơn mở) được lưu cuối mỗi tháng và ngày cuối vào `generated/_state`. Mỗi dòng mang `_batch_date` (kiểu CDC). Sinh lại từ ngày `s` thì xóa các dòng có `_batch_date ≥ s` và khôi phục snapshot `s − 1`. Tháng đã đóng được compaction.
**Phương án đã cân nhắc:** sinh lại toàn bộ mỗi ngày (≈ 9 phút, lịch sử thay đổi khi vĩ mô revision); sinh theo lô tháng (không đáp ứng freshness ngày).
**Hệ quả:** unit test chứng minh incremental = backfill và chạy lại idempotent. Revision vĩ mô không làm đổi quá khứ đã sinh.

## ADR-006: Khởi tạo khách "đang sống" với xác suất p0 theo nhu cầu đầu kỳ
**Bối cảnh:** cold start với `n_customers_initial` khách, mỗi khách có tốc độ mua λ. Nếu tất cả đều đang sống thì đơn tháng đầu vọt lên gấp vài lần mức nền.
**Quyết định:** `p0 = min(1, 0.72 · base_level(d0) · 365 / Σλ)` (≈ 0,42 với seed mặc định). Như vậy khách cũ tạo khoảng 72% nhu cầu đầu kỳ, phần còn lại đến từ khách mới.
**Hệ quả:** chuỗi đơn ngày không có bước nhảy ở 2022-01. Tham số này được suy từ cấu hình chứ không phải sự thật ẩn mà phân tích cần khôi phục.

## ADR-007: GSCPI → cước: chỉ số LCL bị loại khỏi mô hình khi không biến thiên
**Bối cảnh:** toàn bộ 20.763 lô đường biển của LP Commerce là LCL (còn lại là xe tải), nên biến chỉ báo LCL hằng số và mô hình NLS `log(cước/nền) = a + log(1+γ·g) + δ·đi_vòng + λ·LCL` không xác định được.
**Quyết định:** `gscpi_sensitivity` tự bỏ λ khi biến không đổi (trả `lcl_multiplier = None`), dùng bootstrap 200 lần để lấy CI.
**Hệ quả:** γ = 0,179 nằm trong dung sai. Kịch bản GSCPI +2σ cho thêm cước nhỏ (≈ 21 nghìn USD), vì quy mô nhập khẩu bằng LCL nhỏ.

## ADR-008: LP phân bổ bằng SciPy HiGHS thay vì PuLP/CBC
**Bối cảnh:** `pulp` 4.x trên Windows không kèm solver CBC, và API `LpVariable(lowBound=…)` đã đổi.
**Quyết định:** dựng ma trận ràng buộc thưa và giải bằng `scipy.optimize.linprog(method="highs")`. Biến được gộp theo (tỉnh, kho, hãng), với OTD/chi phí gán trọng số theo số kiện.
**Phương án đã cân nhắc:** OR-Tools (thêm phụ thuộc nặng), cài CBC thủ công (không tái lập được trên CI).
**Hệ quả:** giải trong < 1 giây, không cần binary ngoài. Các giới hạn được ghi trong `lp_allocation.json` (nghiệm là cận trên vì giả định kho được chọn luôn có hàng).

## ADR-009: Churn: quần thể khách còn hoạt động 90 ngày + LightGBM điều chuẩn mạnh
**Bối cảnh:** trong dữ liệu, tần suất mua không phụ thuộc thuộc tính khách, nên recency gần như là thống kê đủ. Trên toàn bộ khách, mô hình chỉ hơn baseline recency 0,014 AUC.
**Quyết định:**
- Chấm điểm trên khách có đơn trong 90 ngày trước mốc.
- Churn = 210 ngày không mua (khoảng P80–P90 của khoảng cách giữa hai lần mua).
- Chia dữ liệu theo thời gian, và loại snapshot huấn luyện có nhãn chồng lấn mốc test.
- LightGBM `num_leaves=7, min_child_samples=500`, subsample/colsample 0,8.
**Hệ quả:** AUC 0,603 so với 0,568 của baseline. Giới hạn này được ghi trong README và `churn.json`.

## ADR-010: BG/NBD tự cài bằng SciPy, tham số log bị chặn [−7, 7]
**Bối cảnh:** không dùng `lifetimes` (theo CLAUDE.md). Khi fit không chặn, a và b chạy tới hàng triệu, làm `hyp2f1` cực chậm (notebook treo hơn 8 phút).
**Quyết định:** L-BFGS-B trên log-tham số với biên [−7, 7], `rfm_summary` được vector hóa, Gamma-Gamma fit riêng cho CLV.
**Hệ quả:** notebook CLV chạy khoảng 2 phút. Holdout MAE 0,29 so với 1,23 của baseline.

## ADR-011: Power BI — quan hệ tỉnh đích, ngày giao và ngày cập cảng để inactive
**Bối cảnh:** `fct_parcel` có hai đường tới `dim_province` (qua đơn và trực tiếp) và hai khóa ngày. `fct_inbound_shipment` có ngày khởi hành và ngày cập cảng. Để tất cả active sẽ gây mơ hồ đường lọc.
**Quyết định:** quan hệ `fct_parcel.dest_province_code`, `fct_parcel.delivered_date` và `fct_inbound_shipment.ata_port` để inactive. Measure gọi `USERELATIONSHIP` khi cần.
**Hệ quả:** mô hình không còn đường lọc mơ hồ. PBIP được sinh tất định bằng `logipulse.export.pbip`, và bộ sinh tự kiểm tra mọi cột/measure được tham chiếu.

## ADR-012: Pipeline chạy dbt trong tiến trình và đóng kết nối DuckDB sau mỗi lần
**Bối cảnh:** gọi `dbtRunner` trong cùng tiến trình giữ kết nối DuckDB ở mức lớp. Bước `dq` mở file ở chế độ read-only thì gặp lỗi "different configuration".
**Quyết định:** `run_dbt` gọi `DuckDBConnectionManager.close_all_connections()` trong `finally`. Mỗi bước pipeline tự mở và đóng kết nối riêng.
**Hệ quả:** một tiến trình chạy hết ingest → export (khoảng 45 giây khi không có ngày mới), không vi phạm quy tắc một tiến trình ghi warehouse.

## ADR-013: Trạng thái GitHub Actions lưu ở nhánh mồ côi `data-store`
**Bối cảnh:** runner bị xóa sau mỗi lần chạy. `actions/cache` hết hạn sau 7 ngày, artifact có hạn, LFS có hạn mức thấp.
**Quyết định:** mỗi lần chạy force-push một commit snapshot duy nhất (lake + exports + KPI + last_run) lên nhánh `data-store`. Thứ Hai backup thành Release asset (giữ 8 bản). Cổng DQ chạy trước khi publish.
**Hệ quả:** `main` chỉ chứa code. Power BI đọc thẳng URL raw của `data-store`. Backfill đầy đủ qua `workflow_dispatch full_backfill=true`.

## ADR-014: `generate --start` không được cold start đè lên lịch sử đã có
**Bối cảnh:** chỉ giữ 10 snapshot gần nhất + snapshot cuối tháng. `--start S` không có snapshot `S − 1` từng bị coi là cold start và xóa toàn bộ output, kể cả trước `S`.
**Quyết định:** nếu lake còn bản ghi `_batch_date < S` mà không có state `S − 1` thì báo lỗi kèm các ngày `--start` dùng được; không xóa gì. Lake không có dữ liệu trước `S` (lake trống, hoặc `S` = `ops_history_start`) vẫn cold start như cũ.
**Phương án đã cân nhắc:** tự lùi về snapshot gần nhất trước `S` (âm thầm sinh lại khoảng rộng hơn yêu cầu); giữ mọi snapshot (tốn đĩa).
**Hệ quả:** muốn cold start giữa chừng trên lake đã có lịch sử thì phải dùng thư mục `--lake` mới.

## ADR-015: Truy vấn phân tích trả thứ tự ổn định
**Bối cảnh:** DuckDB đa luồng trả dòng theo thứ tự không cố định. Lấy mẫu, bootstrap, K-means và thứ tự cạnh quy trình đổi giữa các lần chạy dù đã cố định seed; số trong INSIGHTS.md không còn khớp báo cáo (fill rate hiện tại 85,3% → 88,5% → 87,2% trên cùng dữ liệu).
**Quyết định:** `analysis.db.q()` thêm `order by all` cho truy vấn không có `ORDER BY` cấp ngoài cùng; truy vấn có `ORDER BY` phải đủ khóa để không còn hòa. `run.py docs` đối chiếu số chính của insight với file bằng chứng.
**Phương án đã cân nhắc:** `SET threads=1` (chậm hơn, vẫn phụ thuộc thứ tự vật lý sau mỗi lần build); sửa từng notebook (dễ sót).
**Hệ quả:** đã chạy phân tích hai lần có build lại warehouse ở giữa; sai khác còn lại chỉ ở chữ số thứ ~15 của số thực (cộng đa luồng).

## ADR-016: PBIP phải mở được trên Desktop 2.144; measure theo định nghĩa KPI
**Bối cảnh:** lần đầu mở trên Power BI Desktop 2.144, dự án không nạp được (schema `definition.pbir` 2.0.0, thiếu thuộc tính bắt buộc, compatibility level mặc định 1700). Sau khi nạp: Pareto SKU phẳng, % sự kiện sai 100 lần, cước/TEU gồm cả xe tải, "Diversion-era Transit Delta" so tuyến EU với tuyến Á, dự báo cộng dồn mọi cấp và mô hình.
**Quyết định:** ghim schema PBIR 1.x và compatibility level 1600. Pareto dùng `Product Sales` từ `fct_order_item`. `Return Rate %` và `Freight Cost per TEU` theo định nghĩa KPI (khác DAX ghi ở spec 05 cho cước/TEU: loại `truck` vì không có TEU). Delta đi vòng là DiD trước/sau mốc `BAB_EL_MANDEB` phát hiện được. Dự báo mặc định toàn quốc, `reconciled`.
**Phương án đã cân nhắc:** yêu cầu nâng cấp Desktop (người đọc portfolio không chắc có bản mới).
**Hệ quả:** 111 file JSON kiểm tra bằng schema của microsoft/json-schemas; test đơn vị chặn các lỗi trên tái diễn.

## ADR-017: Biểu đồ xu hướng theo tháng, ít đường, màu gắn với thực thể
**Bối cảnh:** các biểu đồ đường vẽ theo ngày qua 5–8 năm, tới 12 đường chồng nhau, không đọc được; biểu đồ "cảng VN" lẫn cảng nước ngoài.
**Quyết định:** xu hướng gom theo `month_start`; cột tổng bỏ tháng chưa trọn. Eo biển: 3 tuyến bị ảnh hưởng + thanh so sánh cả 9 tuyến. Lane: 2 đường (qua Biển Đỏ / khác) + thanh trước–sau theo từng tuyến. Retention: trễ và đúng hạn, tháng 1–24. Đường tham chiếu (UCL/LCL, P10/P90) xám đứt nét. Bảng 4 màu đã kiểm tra mù màu.
**Phương án đã cân nhắc:** small multiples (chật trên trang 1280×720); giữ theo ngày và thêm thanh zoom (vẫn rối ở khung nhìn mặc định).
**Hệ quả:** biến động trong tháng không còn thấy trên trang tổng quan; dự báo vẫn theo ngày (không cộng được phân vị theo tuần) và có thanh zoom.
**Bổ sung cùng ngày:** so sánh kênh dùng thanh xếp hạng, phễu chỉ dùng cho các bước phiên → đơn; waterfall là cầu doanh thu thuần → lợi nhuận góp (bảng `_MarginSteps`); ma trận cohort tô nhiệt, tháng 1–12, bỏ tháng chưa trọn; chi phí theo tỉnh chỉ hiện 10 tỉnh cao nhất.

## ADR-018: Thẻ tổng không cộng các dòng loại trừ nhau hoặc khác nền
**Bối cảnh:** thẻ "Revenue at Risk P95" cộng P95 của 3 kịch bản (706 triệu), trong đó "đóng thêm 3 tháng" và "đóng thêm 6 tháng" loại trừ nhau. Thẻ "Retention Rate" (8,4%) gộp ba nhóm cohort chồng nhau và cả tháng 0.
**Quyết định:** `Revenue at Risk P50/P95` lấy kịch bản lớn nhất trong ngữ cảnh lọc (410 triệu), tiêu đề thẻ nêu tên kịch bản. Trang Customer dùng `Retention Rate (tháng trọn)` lọc nhóm `all`, tháng 1 (16,8%), tiêu đề "Quay lại tháng đầu". Measure `Retention Rate` giữ đúng DAX của spec 05.
**Phương án đã cân nhắc:** cộng phân vị của kịch bản kết hợp (không có mô phỏng chung, không suy ra được từ từng phân vị).
**Hệ quả:** khi chọn một kịch bản, thẻ hiện đúng kịch bản đó; dòng tổng trong bảng theo kịch bản là giá trị lớn nhất, không phải tổng.
