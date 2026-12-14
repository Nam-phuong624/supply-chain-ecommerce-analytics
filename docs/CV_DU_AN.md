# LogiPulse VN: Từ eo biển tới giỏ hàng

**Dự án phân tích dữ liệu end-to-end (portfolio)** · Vai trò: Data Analyst / Analytics Engineer · 12/2026
**[Họ và tên]** · [Email] · [Điện thoại] · Mã nguồn: github.com/Nam-phuong624/logipulse-vn

## Bài toán

Khủng hoảng Biển Đỏ buộc tàu đi vòng Mũi Hảo Vọng. Một nhà bán lẻ online tại Việt Nam bị ảnh hưởng **ở đâu, bao nhiêu, và nên làm gì**? Dự án nối dữ liệu vĩ mô **thật** (IMF PortWatch, chỉ số GSCPI của NY Fed, thời tiết Open-Meteo) với dữ liệu vận hành **giả lập** của một công ty hư cấu: 3 kho, 34 tỉnh, 539 nghìn đơn hàng giai đoạn 2022–2026.

## Công việc thực hiện

### 1. Thu thập dữ liệu vĩ mô thật
- Viết bộ nạp Python cho 3 nguồn: lượt tàu tại 9 eo biển và 12 cảng (IMF PortWatch, phân trang ArcGIS), GSCPI (NY Fed) và mưa/nhiệt độ cho 34 tỉnh (Open-Meteo).
- Nạp tăng dần theo mốc dữ liệu đã có, kéo lại 7–30 ngày gần nhất để cập nhật số liệu bị điều chỉnh; ghi đè theo khóa (thực thể, ngày) vào Parquet.
- Thử lại với thời gian chờ tăng dần; nguồn hỏng thì báo lỗi và dừng, không thay bằng số liệu bịa.

### 2. Sinh dữ liệu vận hành giả lập
- Mô phỏng từng ngày đơn hàng, giao hàng, tồn kho, nhập khẩu, phiên truy cập, đánh giá và trả hàng.
- Gắn với tín hiệu thật: lượt tàu Bab el-Mandeb kích hoạt đi vòng, GSCPI đẩy cước biển, mưa làm chậm giao.
- Cố định seed và lưu trạng thái để chạy tiếp từng ngày cho kết quả giống hệt chạy lại từ đầu; cài sẵn 10 loại lỗi (trùng bản ghi, sai múi giờ, tên tỉnh cũ, lẫn tiền tệ…).

### 3. Làm sạch và mô hình hóa (dbt + DuckDB)
- 55 model qua 3 tầng: staging (khử trùng, chuẩn hóa múi giờ, tiền tệ, địa danh), intermediate (chi phí đơn, cước phân bổ theo SKU) và marts hình sao.
- Tách dòng không hợp lệ vào bảng cách ly, ghi mọi lỗi vào nhật ký chất lượng; phát hiện lỗi cài sẵn với precision/recall ≈ 1,0.
- Định nghĩa schema bằng hợp đồng YAML, sinh tự động **279 dbt test** và từ điển dữ liệu từ đó.

### 4. Phân tích (15 notebook, chạy tự động bằng papermill)
- **Nhân quả:** phát hiện điểm gãy (PELT, STL); DiD có hiệu ứng cố định theo tuyến và tháng, kiểm tra bằng event study và placebo; RDD tại mốc cutoff 16:00 kèm kiểm định McCrary tự cài.
- **Khách hàng:** cohort retention; churn (Kaplan-Meier, Cox, LightGBM chia theo thời gian); CLV BG/NBD + Gamma-Gamma tự cài bằng SciPy; phễu có phân tầng Mantel-Haenszel; phân khúc K-means.
- **Dự báo:** GLM Poisson có lịch chiến dịch, hòa hợp phân cấp toàn quốc → kho → ngành, khoảng P10–P90, backtest trượt gốc dự báo.
- **Tối ưu và mô phỏng:** ABC-XYZ, safety stock, mô phỏng Monte Carlo chính sách đặt hàng; quy hoạch tuyến tính phân bổ tỉnh → kho → hãng (ràng buộc công suất và OTD); 4 kịch bản gián đoạn; process mining; mô hình rủi ro trễ có giải thích bằng SHAP.

### 5. Dashboard Power BI
- Sinh toàn bộ mô hình và báo cáo bằng Python (PBIP: TMDL + PBIR) nên quản lý phiên bản được: 12 trang, 37 quan hệ, hơn 90 measure DAX.
- Dùng calculation group, field parameter, what-if, `USERELATIONSHIP`, drill-through, Key Influencers và Decomposition Tree.
- Mở thử trên Power BI Desktop, đối chiếu KPI với kết quả tính bằng SQL, sửa lỗi hiển thị và vẽ lại biểu đồ cho dễ đọc.

### 6. Tự động hóa và đảm bảo chất lượng
- Một lệnh chạy toàn bộ: nạp → sinh → dbt → kiểm tra chất lượng → xuất dữ liệu.
- Cấu hình GitHub Actions chạy hằng ngày: khôi phục dữ liệu từ nhánh lưu trữ, chặn công bố nếu kiểm tra dữ liệu không đạt, sao lưu hằng tuần, tự tạo issue khi lỗi.
- **173 unit test** chạy offline, CI chạy ruff và unit test mỗi lần push; 11 cổng nghiệm thu theo giai đoạn, đạt mới được gắn tag.

## Dashboard Power BI: kỹ thuật phân tích và kết quả

Trừ số liệu eo biển và GSCPI, các con số dưới đây đến từ dữ liệu giả lập.

| Trang | Kỹ thuật phân tích | Kết quả |
|---|---|---|
| Executive Overview | So sánh cùng kỳ (time intelligence), KPI theo tháng và năm, field parameter đổi chỉ số | GMV 531 tỷ, 501 nghìn đơn không hủy, OTD 82,6%, điểm đánh giá 4,17; GMV tăng từ 71 tỷ (2022) lên 141 tỷ (2026, đến 04/12) |
| Global Disruption | Phát hiện điểm gãy (PELT + STL), so với đường cơ sở 2023 | 90 ngày gần nhất: Bab el-Mandeb **−64%**, Suez **−42%**, Mũi Hảo Vọng **+70%** |
| Inbound Supply | So sánh trước/sau theo tuyến, difference-in-differences đơn giản, `USERELATIONSHIP` | Tuyến châu Âu chậm thêm khoảng **12 ngày**, tuyến khác gần như không đổi; cước 1.245 USD/TEU |
| Inventory & Stockout | ABC-XYZ, Pareto, safety stock và điểm đặt hàng | **103/420 SKU** (25%) tạo 80% doanh số; tỷ lệ hết hàng 13,5%, kho Đà Nẵng cao nhất |
| Last-Mile Delivery | Biểu đồ kiểm soát SPC (p-chart ±3σ), process mining, so sánh hãng | OTD tụt dưới giới hạn kiểm soát, thấp nhất 72% quanh tuần 34; hãng tốt nhất và kém nhất 84% so với 78%; 77% kiện đi đúng luồng chuẩn |
| Customer & Funnel | Cohort retention (tô nhiệt), phễu chuyển đổi, phân khúc K-means, CLV | Chuyển đổi 2,82% (app 4,47%, social 1,29%); quay lại tháng đầu **14%** nếu đơn đầu trễ, **17%** nếu đúng hạn |
| Root Cause & What-if | Decomposition Tree, Key Influencers, tham số what-if, Monte Carlo (P05/P50/P95) | Đơn không hư hỏng được chấm cao hơn 1,89 sao, không trễ cao hơn 0,89 sao; Cái Mép tắc kèm mùa mưa làm OTD giảm 8,5 điểm % |
| Cost to Serve | Cost-to-serve, waterfall lợi nhuận góp, quy hoạch tuyến tính | Doanh thu thuần 516 tỷ còn lợi nhuận góp 185 tỷ (35,8%); 15,6% đơn lỗ; phân bổ tối ưu giảm **17,2%** chi phí giao (15,5% khi tính cả phạt trễ) |
| Forecasts | Dự báo phân cấp có khoảng P10–P90, backtest | WAPE **16,8%** so với 30,8% của seasonal naive; khoảng dự báo phủ 79% giá trị thực |
| Data Quality | Nhật ký lỗi, cách ly dữ liệu, đối chiếu KPI | 252 nghìn vấn đề dữ liệu được ghi nhận và xử lý, 1.725 dòng bị cách ly |

Ngoài ra có trang drill-through theo tỉnh và tooltip bản đồ.

## Kết quả nổi bật

| Câu hỏi | Kỹ thuật | Phát hiện | Dữ liệu |
|---|---|---|---|
| Biển Đỏ gián đoạn mức nào? | PELT, STL | Lượt tàu qua Bab el-Mandeb **giảm 55%** từ 01/2024 | Thật |
| Hàng châu Âu chậm bao lâu? | DiD, event study, placebo | **+12,1 ngày** vận chuyển (CI95 11,8–12,5) | Giả lập + thật |
| Giao trễ đơn đầu có sao không? | Modified Poisson, Cox | Khả năng mua lại trong 180 ngày còn **0,77 lần** | Giả lập |
| Dự báo đơn 28 ngày chính xác đến đâu? | GLM Poisson, hòa hợp phân cấp | WAPE **16,8%**, so với 30,8% của seasonal naive | Giả lập |
| Chính sách tồn kho nào tốt hơn? | Mô phỏng Monte Carlo | Fill rate **87% → 99%**, đổi lại giá trị tồn gấp đôi | Giả lập |
| Tiết kiệm chi phí giao ở đâu? | Quy hoạch tuyến tính (HiGHS) | Giảm **15,5%** chi phí kỳ vọng (mức trần) | Giả lập |
| Kiện nào sẽ giao trễ? | LightGBM, SHAP | **AUC 0,83**; 10% rủi ro nhất trễ 78,5% | Giả lập + thật |

## Công nghệ

**Dữ liệu:** Python 3.12, SQL, DuckDB, dbt · **Phân tích và ML:** pandas, statsmodels, scikit-learn, LightGBM, SHAP, lifelines, ruptures, pm4py, SciPy · **BI:** Power BI, DAX, TMDL/PBIR · **Vận hành:** Git, GitHub Actions, pytest, ruff · **Trợ lý lập trình AI:** Claude Code

> **Lưu ý về dữ liệu:** kết quả trên dữ liệu giả lập chứng minh phương pháp phân tích khôi phục đúng hiệu ứng đã cài (7/7 tham số ẩn nằm trong dung sai), không phải hành vi thị trường thật.
