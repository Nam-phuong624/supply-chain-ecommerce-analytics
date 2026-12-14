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

## Kết quả nổi bật

| Câu hỏi | Phát hiện | Dữ liệu |
|---|---|---|
| Biển Đỏ gián đoạn mức nào? | Lượt tàu qua Bab el-Mandeb **giảm 55%** từ 01/2024 | Thật |
| Hàng châu Âu chậm bao lâu? | **+12,1 ngày** vận chuyển (DiD, CI95 11,8–12,5) | Giả lập + thật |
| Giao trễ đơn đầu có sao không? | Khả năng mua lại trong 180 ngày còn **0,77 lần** | Giả lập |
| Dự báo đơn 28 ngày chính xác đến đâu? | WAPE **16,8%**, so với 30,8% của seasonal naive | Giả lập |
| Chính sách tồn kho nào tốt hơn? | Fill rate **87% → 99%**, đổi lại giá trị tồn gấp đôi | Giả lập |
| Tiết kiệm chi phí giao ở đâu? | Phân bổ tối ưu giảm **15,5%** chi phí kỳ vọng (mức trần) | Giả lập |
| Kiện nào sẽ giao trễ? | LightGBM đạt **AUC 0,83**; 10% rủi ro nhất trễ 78,5% | Giả lập + thật |

## Công nghệ

**Dữ liệu:** Python 3.12, SQL, DuckDB, dbt · **Phân tích và ML:** pandas, statsmodels, scikit-learn, LightGBM, SHAP, lifelines, ruptures, pm4py, SciPy · **BI:** Power BI, DAX, TMDL/PBIR · **Vận hành:** Git, GitHub Actions, pytest, ruff · **Trợ lý lập trình AI:** Claude Code

> **Lưu ý về dữ liệu:** kết quả trên dữ liệu giả lập chứng minh phương pháp phân tích khôi phục đúng hiệu ứng đã cài (7/7 tham số ẩn nằm trong dung sai), không phải hành vi thị trường thật.
