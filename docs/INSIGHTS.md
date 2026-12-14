# INSIGHTS — LogiPulse VN

> Mọi con số đều truy vết được về notebook đã thực thi (`reports/notebooks/`), bảng (`marts.*`, `analytics.*`) hoặc file JSON trong `reports/`.
> **Loại dữ liệu:**
> - **thật**: PortWatch, GSCPI, Open-Meteo.
> - **giả lập**: vận hành của LP Commerce, một công ty hư cấu.
> - **giả lập + thật**: hiệu ứng sinh ra từ tín hiệu thật.
>
> Mốc dữ liệu vận hành `ops_cutoff_date` = 2026-12-04.

## 1. Biển Đỏ: lượt tàu qua Bab el-Mandeb giảm hơn một nửa và chưa hồi phục
- Thuật toán phát hiện điểm gãy (PELT, xác nhận bằng z-score STL) tìm ra điểm gãy tuần 01/01/2024: lượt tàu thấp hơn **55%** so với trung vị 52 tuần trước. Cùng lúc, Mũi Hảo Vọng tăng **+81%**.
- Mức gần nhất (06/12/2026) vẫn thấp hơn baseline 2023 khoảng **63%**.
- **Loại dữ liệu:** thật.
- **Bằng chứng:** `reports/notebooks/06_redsea_disruption.ipynb`, bảng `analytics.chokepoint_events`, `reports/notebooks/05_macro_overview.ipynb`, hình `reports/figures/06_chokepoint_events.png`.
- **Khuyến nghị:** coi tuyến châu Âu là "đi vòng mặc định" khi lập kế hoạch 2027, thay vì chờ tuyến trở lại bình thường. Theo dõi tín hiệu hồi phục bằng chính bảng sự kiện PELT (một đoạn `surge` mới ở Bab el-Mandeb).

## 2. Hàng châu Âu về chậm thêm khoảng 12 ngày vì đi vòng
- So sánh DiD giữa lane châu Âu (L08–L10) và các lane châu Á/Mỹ: transit tăng **12,1 ngày** (CI95 11,8–12,5; n = 20.548 lô).
- Kiểm tra độ tin cậy:
  - Placebo dời mốc sớm 1 năm chỉ cho **+0,23 ngày**.
  - Event study cho thấy các quý trước sự kiện có hệ số quanh 0 (kiểm định xu hướng song song p = 0,07). Các quý sau tăng ổn định khoảng 12 ngày.
- **Loại dữ liệu:** giả lập + thật (chế độ đi vòng do dữ liệu thật PortWatch kích hoạt).
- **Bằng chứng:** `reports/phase6/redsea_did.json`, hình `reports/figures/06_event_study_redsea.png`.
- **Khuyến nghị:** cộng 12 ngày vào lead time kế hoạch của nhà cung cấp EU. Với hàng EU nhóm A, chuyển một phần sang đặt hàng sớm hơn một chu kỳ, hoặc tìm nguồn thay thế ở châu Á.

## 3. Cước biển nhạy với GSCPI: +1 điểm GSCPI ≈ +18% cước/TEU
- Hồi quy phi tuyến cho kết quả: mỗi +1 điểm GSCPI (giá trị as-of tại ngày booking) làm cước/TEU tăng **17,9%** so với mức nền (CI95 17,8–18,0%).
- Lô đi vòng Mũi Hảo Vọng bị nhân cước thêm **×1,35**.
- Kịch bản GSCPI +2σ trong 6 tháng làm phát sinh thêm khoảng **21 nghìn USD** cước. Con số nhỏ vì LP Commerce nhập chủ yếu hàng LCL.
- **Loại dữ liệu:** giả lập + thật.
- **Bằng chứng:** `reports/phase6/params/gscpi_freight_cost_sensitivity.json`, `analytics.scenario_results` (S4_GSCPI_2SD), hình `reports/figures/06_gscpi_freight_fit.png`.
- **Khuyến nghị:** dùng GSCPI làm chỉ báo sớm cho ngân sách cước. Khi GSCPI > 1, chốt hợp đồng cước kỳ hạn hoặc gom LCL thành chuyến lớn hơn.

## 4. Mưa làm chậm giao khoảng 5 giờ mỗi 10 mm
- Ước lượng có kiểm soát (fixed effects zone × dịch vụ × hãng, chỉ xét kiện giao lần 1, mưa ≤ 80 mm): mỗi **10 mm** mưa tại tỉnh nhận làm last-mile chậm thêm **4,95 giờ** (CI95 4,91–5,00; n = 475.166 kiện).
- Khi mưa trên 60 mm, last-mile trung bình **92,8 giờ**, so với 52,5 giờ ngày khô.
- Kịch bản mùa mưa kéo dài 60 ngày kèm Cái Mép tắc 2 tuần làm OTD giảm khoảng **8,5 điểm %** (P5–P95: 6–11).
- **Loại dữ liệu:** giả lập + thật (mưa thật từ Open-Meteo).
- **Bằng chứng:** `reports/notebooks/06_lastmile_experience_rdd.ipynb`, `reports/phase6/params/rain_lastmile_delay_hours_per_10mm.json`, `analytics.scenario_results` (S3_CAIMEP_RAIN).
- **Khuyến nghị:** khi dự báo mưa lớn tại tỉnh nhận, nới ngày cam kết giao thêm 1 ngày cho miền Trung (tháng 10–11) và miền Nam (tháng 9). Ưu tiên hãng có OTD mùa mưa tốt hơn.

## 5. Giao trễ đơn đầu tiên làm mất gần 1/4 khả năng khách quay lại
- Xét khách mới không phải member, đơn đầu không hư hỏng. Nếu đơn đầu bị giao trễ, xác suất mua lại trong 180 ngày chỉ bằng **0,769 lần** nhóm giao đúng hạn (CI95 0,755–0,783). Tỷ lệ thô: 38,5% so với 49,9% (n = 124.243).
- Mô hình Cox cho kết quả cùng chiều: HR = **0,69**.
- Cohort có đơn đầu trễ có retention tháng 3 thấp hơn **2,4 điểm %**.
- **Loại dữ liệu:** giả lập.
- **Bằng chứng:** `reports/phase6/churn.json`, `reports/phase6/cohort.json`, hình `reports/figures/06_km_second_order.png`.
- **Khuyến nghị:** ưu tiên SLA cho **đơn đầu tiên** (giao express miễn phí hoặc chọn hãng OTD cao). Khi đơn đầu trễ, tự động gửi voucher xin lỗi trong 24 giờ. Với CLV 12 tháng khoảng 131 nghìn VND/khách, mỗi kiện trễ ở đơn đầu làm mất khoảng **30 nghìn VND** lợi nhuận kỳ vọng (ước tính thô: 131.343 × (1 − 0,769)).

## 6. Hết hàng làm mất hơn một nửa lượt thêm giỏ
- Khi khách xem một SKU đang hết hàng, tỷ lệ thêm giỏ giảm **55,5%** (CI95 53,1–57,8%; ước lượng Mantel-Haenszel phân tầng theo kênh × thiết bị × ngành). Tỷ lệ thô: 6,6% so với 14,9%.
- Kho FC_DN hết hàng **19,2%** số ngày-SKU, so với khoảng 10,9% ở 2 kho còn lại.
- **Loại dữ liệu:** giả lập.
- **Bằng chứng:** `reports/phase6/funnel.json`, `reports/notebooks/05_logistics_overview.ipynb`, hình `reports/figures/05_stockout_by_wh.png`.
- **Khuyến nghị:** ẩn hoặc hạ thứ hạng SKU hết hàng trong kết quả tìm kiếm và gợi ý sản phẩm thay thế. Tăng safety stock cho FC_DN (xem insight 9).

## 7. Mốc cutoff 16:00 tạo bước nhảy +1 ngày cam kết, không có "dồn đơn"
- Phân tích RDD (local linear, kernel tam giác, h = 60 phút) cho thấy đơn đặt sau 16:00 có ngày cam kết giao muộn hơn **+1,03 ngày** (CI95 0,96–1,11).
- Kiểm tra độ tin cậy:
  - Mật độ đơn quanh mốc liên tục (McCrary p = 0,22), tức khách không chủ động dồn đơn trước 16:00.
  - Placebo ở 14:00 và 18:00 cho hiệu ứng gần 0 (+0,00 / +0,03).
  - OTD của đơn sau cutoff cao hơn **14 điểm %**, vì có thêm 1 ngày dư.
- **Loại dữ liệu:** giả lập.
- **Bằng chứng:** `reports/phase6/rdd_cutoff.json`, hình `reports/figures/06_rdd_cutoff.png`.
- **Khuyến nghị:** thử dời cutoff sang 17:00 ở FC_HCM/FC_HN (công suất pick-pack còn dư theo LP). Hiển thị đồng hồ đếm ngược tới cutoff để tăng đơn đi trong ngày.

## 8. Ngày đôi 11.11 gấp gần 4 lần mức nền, dự báo phải có lịch chiến dịch
- NB GLM ước lượng 11.11 làm số đơn gấp **3,95 lần** mức nền (CI95 3,45–4,54). Kỳ nghỉ Tết chỉ còn **35%** mức nền.
- Dự báo đơn 28 ngày phân cấp (toàn quốc → kho → kho × ngành, hòa hợp OLS) đạt WAPE **16,8%**, so với **30,8%** của seasonal naive 7 ngày. Khoảng P10–P90 phủ **79%** giá trị thực trên 8 gốc dự báo.
- **Loại dữ liệu:** giả lập.
- **Bằng chứng:** `reports/phase7/forecast_backtest.json`, `analytics.forecast`, `reports/phase6/params/campaign_1111_demand_multiplier.json`.
- **Khuyến nghị:** dùng dự báo đã hòa hợp làm đầu vào cho công suất hãng và nhân sự kho. Đặt trước công suất hãng ×3–4 cho tuần ngày đôi, và mở rộng ca kho FC_HCM từ 2 ngày trước chiến dịch.

## 9. Chính sách safety stock theo ABC nâng fill rate từ 87% lên 99%, đổi lại gấp đôi tồn kho
- Mô phỏng Monte Carlo (200 lần × 122 SKU-kho, 365 ngày, nhu cầu và lead time ngẫu nhiên) so sánh hai chính sách:
  - Điểm đặt hàng đề xuất, với SS = z·√((L+R)σd² + d²σL²) và mức phục vụ A 98% / B 95% / C 90%: fill rate **98,9%**.
  - Điểm đặt hàng hiện tại, ước tính từ hành vi đặt PO thực tế: fill rate **87,2%**.
- Giá trị tồn trung bình của nhóm mô phỏng tăng từ **0,30 lên 0,60 tỷ VND**.
- 41% SKU-kho có nhu cầu rất biến động (nhóm Z).
- **Loại dữ liệu:** giả lập.
- **Bằng chứng:** `reports/phase7/inventory_policy.json`, `analytics.safety_stock`, hình `reports/figures/07_inventory_policy_sim.png`.
- **Khuyến nghị:** áp dụng chính sách đề xuất trước cho nhóm **A** (tạo 80% GMV), nơi doanh thu mất do hết hàng (insight 6) lớn hơn chi phí lưu kho. Với nhóm C-Z, giữ mức phục vụ 90% và chấp nhận backorder.

## 10. Tối ưu phân bổ tỉnh → kho → hãng tiết kiệm khoảng 15% chi phí kỳ vọng mà không giảm OTD
- Bài toán quy hoạch tuyến tính (HiGHS) có 34 ràng buộc nhu cầu tỉnh, công suất hãng theo kho, công suất kho và OTD tối thiểu. Mục tiêu gồm chi phí giao, pick-pack và phạt trễ (phạt = CLV × (1 − 0,769)).
- Kết quả: chi phí kỳ vọng giảm từ **22,6 xuống 19,1 triệu VND/ngày** (−15,5%, khoảng **1,28 tỷ VND/năm**). OTD đạt 82,8%, không thấp hơn mức hiện tại 82,7%.
- Phần lớn khoản tiết kiệm đến từ việc bỏ xuất kho chéo (7,1% → 0%). Đây là **cận trên**, vì xuất chéo hiện tại phần lớn do hết hàng cục bộ.
- **Loại dữ liệu:** giả lập.
- **Bằng chứng:** `reports/phase7/lp_allocation.json`, `analytics.lp_allocation`, hình `reports/figures/07_lp_carrier_mix.png`.
- **Khuyến nghị:** chuyển dần khối lượng sang tổ hợp hãng × tỉnh theo nghiệm LP. Kết hợp với insight 9 để giảm hết hàng cục bộ, vì đó mới là nguyên nhân gốc của xuất kho chéo.

## 11. Rủi ro trễ có thể dự báo ngay lúc bàn giao: 10% kiện rủi ro nhất trễ tới 78%
- Mô hình LightGBM chỉ dùng thông tin có tại thời điểm bàn giao (độ dư thời gian tới hạn cam kết, tải của hãng, mưa dự báo, zone…). Trên dữ liệu năm 2026, mô hình đạt AUC **0,832**, so với **0,666** của mô hình logistic chỉ dùng zone + dịch vụ. Brier score 0,086.
- Nhóm 10% kiện có rủi ro cao nhất bị trễ thực tế **78,5%**, so với 16,5% bình quân.
- Theo SHAP, yếu tố mạnh nhất là `slack_hours`.
- **Loại dữ liệu:** giả lập + thật (mưa).
- **Bằng chứng:** `reports/phase7/delay_model.json`, `analytics.shap_importance`, hình `reports/figures/07_delay_shap.png`.
- **Khuyến nghị:** chấm điểm rủi ro mỗi kiện khi bàn giao. Với kiện trong top 10%, nâng lên express hoặc chuyển hãng còn công suất, đồng thời chủ động báo khách. Ưu tiên kiện thuộc đơn đầu tiên (insight 5).

## 12. Chuỗi giao hàng: 77% kiện đi đúng luồng chuẩn, nút thắt nằm ở hub → giao
- Process mining trên 486.509 kiện cho kết quả:
  - **43** biến thể quy trình. Happy path chiếm **76,8%**, trung vị 57 giờ từ lúc đặt đến khi kết thúc.
  - Tỷ lệ làm lại (pick lặp hoặc giao nhầm tuyến) là **3,46%**.
  - Nút thắt lớn nhất: ARRIVED_HUB → OUT_FOR_DELIVERY, chờ trung vị **50,4 giờ** (P90 76,7 giờ).
- Về chi phí phục vụ: trung bình **63.253 VND/đơn**, trong đó last-mile chiếm 59%. Có **15,6%** đơn bị lỗ lợi nhuận góp.
- **Loại dữ liệu:** giả lập.
- **Bằng chứng:** `reports/phase7/process_mining.json`, `analytics.process_variants`, `reports/phase7/cost_to_serve.json`.
- **Khuyến nghị:** đàm phán SLA "hub → out for delivery ≤ 24 giờ" với các hãng, vì bước này chiếm phần lớn thời gian chờ. Với các đơn lỗ (giá trị thấp, vùng xa, COD), đặt ngưỡng freeship theo zone thay vì một mức chung.
