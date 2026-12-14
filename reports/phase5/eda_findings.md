# Phase 5 - Phát hiện EDA

> Tự sinh từ các notebook đã thực thi (reports/notebooks). Mỗi dòng ghi rõ nguồn (notebook/bảng) và loại dữ liệu (thật = PortWatch/GSCPI/Open-Meteo; giả lập = dữ liệu vận hành của công ty hư cấu LP Commerce).

## 05_commercial_overview

- Đơn không hủy TB 182/ngày năm 2022 lên 398/ngày năm 2026 (CAGR ≈ 21.6%/năm). _(nguồn: fct_order; dữ liệu giả lập)_
- Ngày 11.11 có số đơn gấp 3.90 lần trung vị ±14 ngày thường (dao động 3.40-4.63 qua 5 năm) - tỷ lệ thô, chưa khử xu hướng/mùa vụ. _(nguồn: fct_order + dim_date; dữ liệu giả lập)_
- Trong cửa sổ nghỉ Tết, số đơn TB 118/ngày, chỉ bằng 46% ngày thường không chiến dịch (260/ngày). _(nguồn: fct_order + dim_date; dữ liệu giả lập)_
- COD chiếm 38.0% số đơn, kênh app 37.1%; tỷ lệ hủy cao nhất ở bank_transfer (7.2%) và thấp nhất ở ewallet (7.0%). _(nguồn: fct_order; dữ liệu giả lập)_
- Ngành electronics_accessories dẫn đầu với 21.9% GMV dòng hàng; 3 ngành đầu chiếm 55.2%. _(nguồn: fct_order_item + dim_product; dữ liệu giả lập)_
- Tỷ lệ chuyển đổi phiên→đơn toàn kỳ 2.82%; cao nhất ở app (4.47%), thấp nhất ở social_commerce (1.29%); bước view→giỏ hàng chỉ giữ 14.3% phiên. _(nguồn: fct_funnel_daily; dữ liệu giả lập)_
- 33.7% đơn 12 tháng gần nhất là đơn đầu tiên của khách; 58.7% trong 194,791 khách đã mua có từ 2 đơn trở lên. _(nguồn: fct_order + dim_customer; dữ liệu giả lập)_

## 05_logistics_overview

- OTD toàn kỳ 82.6%: cao nhất zone intra_city (86.6%), thấp nhất inter_region (27.9%); giữa các hãng chênh 6.3 điểm % (LM_A vs LM_C). _(nguồn: fct_parcel; dữ liệu giả lập)_
- Ngày giao mưa > 60mm, last-mile TB 92.8 giờ so với 52.5 giờ khi không mưa (+40.4 giờ, chưa kiểm soát zone/hãng). _(nguồn: fct_parcel + fct_weather_daily; dữ liệu giả lập + thật)_
- Kiện COD giao thất bại/hoàn 0.04% so với 0.01% kiện trả trước; 7.2% kiện COD phải giao từ 2 lần trở lên. _(nguồn: fct_parcel; dữ liệu giả lập)_
- Lane châu Âu (L08-L10): transit TB 34.7 ngày (khởi hành 01-06/2023) tăng lên 46.1 ngày (02-06/2024), +11.3 ngày - trùng thời điểm Bab el-Mandeb sụt giảm. _(nguồn: fct_inbound_shipment + fct_chokepoint_daily; dữ liệu giả lập + thật)_
- Tương quan giữa GSCPI as-of booking và cước/TEU chuẩn hóa theo lane là 0.89 trên 20,548 lô biển. _(nguồn: fct_inbound_shipment + fct_gscpi_monthly; dữ liệu giả lập + thật)_
- Tỷ lệ hết hàng TB: FC_DN 19.2%, FC_HCM 10.9%, FC_HN 10.9%. _(nguồn: fct_inventory_daily; dữ liệu giả lập)_
- Chi phí phục vụ TB 63,253 VND/đơn (last-mile 59%), bằng 6.0% AOV; biên lợi nhuận góp 35.9% doanh thu thuần. _(nguồn: fct_order; dữ liệu giả lập)_

## 05_macro_overview

- Bab el-Mandeb: TB 74.6 lượt tàu/ngày (01-10/2023) giảm còn 32.6 (02-06/2024), tức -56%. _(nguồn: fct_chokepoint_daily; dữ liệu thật)_
- Mũi Hảo Vọng tăng +83% (48.9 → 89.3 lượt/ngày) trong khi kênh Suez -45% - dấu hiệu tàu đi vòng châu Phi. _(nguồn: fct_chokepoint_daily; dữ liệu thật)_
- Kể từ 10/2023, lần đầu Bab el-Mandeb thấp hơn baseline 2023 trên 40% (TB 14 ngày) là 14/01/2024; mức gần nhất (06/12/2026) vẫn -63% so với baseline. _(nguồn: fct_chokepoint_daily; dữ liệu thật)_
- Cát Lái: TB 11.9 lượt tàu/ngày năm 2019 so với 12.9 năm 2025; z-score 7 ngày cao nhất 1.53 ngày 19/03/2023. _(nguồn: fct_port_daily; dữ liệu thật)_
- GSCPI đạt đỉnh 4.43 vào 12/2021; TB năm 2024 là -0.30; giá trị mới nhất 1.08 (11/2026). _(nguồn: fct_gscpi_monthly; dữ liệu thật)_
- Miền Nam: 5.5% ngày mưa lớn (>=30mm) ở tháng cao điểm 9 so với 0.1% ở tháng 3; miền Trung cao điểm tháng 11 (14.0%). _(nguồn: fct_weather_daily; dữ liệu thật)_
