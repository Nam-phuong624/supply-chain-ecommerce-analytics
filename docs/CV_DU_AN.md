# LogiPulse VN: Từ eo biển tới giỏ hàng

**Dự án phân tích dữ liệu end-to-end (portfolio)** · Vai trò: Data Analyst / Analytics Engineer · 12/2026
**[Họ và tên]** · [Email] · [Điện thoại] · Mã nguồn: github.com/Nam-phuong624/logipulse-vn

## Bài toán

Khủng hoảng Biển Đỏ buộc tàu đi vòng Mũi Hảo Vọng. Một nhà bán lẻ online tại Việt Nam bị ảnh hưởng **ở đâu, bao nhiêu, và nên làm gì**? Dự án nối dữ liệu vĩ mô **thật** (IMF PortWatch, chỉ số GSCPI của NY Fed, thời tiết Open-Meteo) với dữ liệu vận hành **giả lập** của một công ty hư cấu: 3 kho, 34 tỉnh, 539 nghìn đơn hàng giai đoạn 2022–2026.

## Công việc thực hiện

- **Pipeline dữ liệu:** nạp tăng dần 3 nguồn API, có retry và cập nhật dữ liệu bị điều chỉnh; bộ sinh dữ liệu có seed cố định, phản ứng theo tín hiệu thật và cài sẵn 10 loại lỗi dữ liệu.
- **Mô hình hóa và chất lượng:** 55 model dbt trên DuckDB (staging → marts hình sao), **279 dbt test**, nhật ký lỗi dữ liệu; phát hiện lỗi cài sẵn với precision/recall ≈ 1,0.
- **Phân tích:** 15 notebook về nhân quả (DiD, RDD), khách hàng (cohort, churn, CLV, funnel), dự báo phân cấp, tồn kho (Monte Carlo), tối ưu phân bổ (quy hoạch tuyến tính), process mining.
- **Trực quan hóa:** Power BI dạng mã nguồn (PBIP), 12 trang, star schema 37 quan hệ, hơn 90 measure DAX, what-if, drill-through.
- **Kỹ thuật phần mềm:** **173 unit test**, CI trên GitHub Actions, workflow chạy hằng ngày (đã cấu hình), 11 cổng nghiệm thu tự động theo giai đoạn.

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
