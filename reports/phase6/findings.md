# Phase 6 - Phát hiện nhân quả & khách hàng

> Tự sinh từ các notebook đã thực thi (reports/notebooks). Mỗi dòng ghi rõ nguồn (notebook/bảng) và loại dữ liệu (thật = PortWatch/GSCPI/Open-Meteo; giả lập = dữ liệu vận hành của công ty hư cấu LP Commerce).

## 06_cohort_churn

- Retention TB tháng 1/3/6: 16.4%/12.7%/8.9% trên 60 cohort tháng. _(nguồn: marts.agg_cohort_retention; dữ liệu giả lập)_
- Khách mới có đơn đầu giao trễ chỉ mua lại trong 180 ngày với xác suất bằng 0.769 lần nhóm đúng hạn (CI95 0.755-0.783; thô 38.5% vs 49.9%, n=124,243). _(nguồn: fct_order + fct_parcel + dim_customer; dữ liệu giả lập)_
- Cox PH: hazard mua đơn thứ 2 khi đơn đầu trễ HR=0.693 (CI95 0.681-0.705); concordance 0.532. _(nguồn: fct_order + fct_parcel; dữ liệu giả lập)_
- Định nghĩa churn = 210 ngày không mua (P80/P90 khoảng cách mua: 161/261 ngày); mô hình LightGBM chia theo thời gian đạt AUC 0.603 so với 0.568 của baseline chỉ dùng recency. _(nguồn: reports/phase6/churn.json; dữ liệu giả lập)_

## 06_customer_clv_funnel_segments

- BG/NBD trên holdout 180 ngày: MAE 0.290 đơn/khách so với 1.235 của baseline tốc độ lịch sử, tương quan dự báo-thực tế 0.44; CLV 12 tháng TB 131,343 VND lợi nhuận góp/khách. _(nguồn: reports/phase6/clv.json; dữ liệu giả lập)_
- Xem SKU đang hết hàng làm xác suất thêm giỏ giảm 55.5% (CI95 53.1-57.8%; 6.6% vs 14.9%); bước view→giỏ chỉ giữ 14.3% lượt xem. _(nguồn: reports/phase6/funnel.json; dữ liệu giả lập)_
- Mỗi +30.000 VND phí ship hiển thị làm odds hoàn tất thanh toán nhân 0.54; thêm 1 ngày cam kết giao: hệ số logit -0.082. _(nguồn: fct_session_sample; dữ liệu giả lập)_
- K-means chọn k=6 (silhouette 0.30); phân khúc lớn nhất 'Trung thành giá trị cao' chiếm 28.1% khách. _(nguồn: reports/phase6/segmentation.json; dữ liệu giả lập)_
- 57,540 khách thuộc nhóm RFM At Risk/Can't Lose nắm 4.5% CLV 12 tháng dự kiến - ưu tiên win-back. _(nguồn: analytics.customer_scores; dữ liệu giả lập)_

## 06_demand_campaigns

- 11.11 làm số đơn gấp 3.95 lần mức nền cùng thời điểm (CI95 3.45-4.54); giai đoạn thấp nhất (TETOFF) chỉ còn 35% mức nền. _(nguồn: fct_order + dim_date; dữ liệu giả lập)_
- Mô hình NB GLM giải thích nhu cầu ngày với MAPE 13.7% trên 1,799 ngày. _(nguồn: fct_order; dữ liệu giả lập)_

## 06_lastmile_experience_rdd

- Mỗi 10mm mưa tại tỉnh nhận vào ngày giao làm last-mile chậm thêm 4.95 giờ (CI95 4.91-5.00, n=475,166 kiện). _(nguồn: fct_parcel + fct_weather_daily; dữ liệu giả lập + thật)_
- Đơn giao trễ (không hư hỏng) có rating TB 3.48 so với 4.40 khi đúng hạn: giảm 0.90 sao (CI95 0.89-0.92); hư hỏng giảm thêm 1.87 sao. _(nguồn: fct_review + fct_parcel; dữ liệu giả lập)_
- RDD tại 16:00: ngày cam kết giao nhảy +1.03 ngày (CI95 0.96-1.11); OTD thay đổi +14.0 điểm %; mật độ đơn liên tục (McCrary p=0.22); placebo 14:00/18:00: +0.00/+0.03. _(nguồn: reports/phase6/rdd_cutoff.json; dữ liệu giả lập)_

## 06_redsea_disruption

- PELT phát hiện điểm gãy Bab el-Mandeb tuần 01/01/2024: lượt tàu -55% so với trung vị 52 tuần trước; Mũi Hảo Vọng tăng +81% từ 01/01/2024. _(nguồn: analytics.chokepoint_events; dữ liệu thật)_
- DiD: gián đoạn Biển Đỏ làm transit lane EU tăng 12.1 ngày (CI95 11.8-12.5); placebo sớm 1 năm +0.23 ngày; kiểm định xu hướng song song p=0.07. _(nguồn: reports/phase6/redsea_did.json; dữ liệu giả lập + thật)_
- Mỗi +1 điểm GSCPI làm cước/TEU tăng 17.9% so với mức nền (CI95 17.8-18.1%); đi vòng Mũi Hảo Vọng nhân cước ×1.35. _(nguồn: fct_inbound_shipment + fct_gscpi_monthly; dữ liệu giả lập + thật)_
