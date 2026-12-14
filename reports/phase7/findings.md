# Phase 7 - Phát hiện nâng cao

> Tự sinh từ các notebook đã thực thi (reports/notebooks). Mỗi dòng ghi rõ nguồn (notebook/bảng) và loại dữ liệu (thật = PortWatch/GSCPI/Open-Meteo; giả lập = dữ liệu vận hành của công ty hư cấu LP Commerce).

## 07_cost_to_serve

- Chi phí phục vụ TB 63,253 VND/đơn, lợi nhuận góp TB 369,243 VND; 15.6% đơn bị lỗ. _(nguồn: reports/phase7/cost_to_serve.json; dữ liệu giả lập)_
- Tỉnh có lợi nhuận góp/đơn thấp nhất là TQG (347,485 VND, 16.4% đơn lỗ); last-mile chiếm 3.6% doanh thu thuần. _(nguồn: reports/phase7/cost_to_serve.json; dữ liệu giả lập)_

## 07_delay_risk_model

- Mô hình rủi ro trễ tại lúc bàn giao đạt AUC 0.832 so với 0.666 của logistic(zone, dịch vụ) trên dữ liệu 2026 (Brier 0.086); yếu tố mạnh nhất: slack_hours. _(nguồn: reports/phase7/delay_model.json; dữ liệu giả lập)_
- 10% kiện rủi ro cao nhất có tỷ lệ trễ thực tế 78.5% so với 16.5% bình quân - nhóm nên ưu tiên chuyển express/cảnh báo khách. _(nguồn: analytics.shap_importance + fct_parcel; dữ liệu giả lập)_

## 07_forecasting

- Dự báo lượt tàu 8 tuần (4 cảng VN, 8 gốc rolling): MASE 0.85 so với 1.67 của seasonal naive; khoảng P10-P90 phủ 80% giá trị thực. _(nguồn: reports/phase7/forecast_backtest.json; dữ liệu thật)_
- Dự báo đơn 28 ngày phân cấp (28 chuỗi, 8 gốc): WAPE 16.8% so với 30.8% của seasonal naive 7 ngày; toàn quốc 13.4% vs 26.7%; khoảng P10-P90 phủ 79%. _(nguồn: reports/phase7/forecast_backtest.json; dữ liệu giả lập)_

## 07_inventory_policy

- Mô phỏng 200 lần × 122 SKU-kho: chính sách safety stock theo ABC đạt fill rate 98.9% so với 88.5% hiện tại; giá trị tồn TB 0.64 so với 0.33 tỷ VND. _(nguồn: reports/phase7/inventory_policy.json; dữ liệu giả lập)_
- Phân loại 1,260 SKU-kho: 25% là nhóm A (80% GMV), 41% nhu cầu rất biến động (Z, CV tuần > 1); lead time nhập TB 27 ngày. _(nguồn: analytics.safety_stock; dữ liệu giả lập)_

## 07_lp_allocation

- LP phân bổ 34 tỉnh × 3 kho × hãng giảm chi phí kỳ vọng từ 22.6 xuống 19.1 triệu VND/ngày (15.5%, ≈ 1.28 tỷ VND/năm) trong khi OTD 82.8% ≥ hiện tại 82.7%. _(nguồn: reports/phase7/lp_allocation.json; dữ liệu giả lập)_
- Tỷ lệ kiện xuất từ kho không phải kho phục vụ mặc định: 7.1% hiện tại → 0.0% sau tối ưu. _(nguồn: analytics.lp_allocation; dữ liệu giả lập)_

## 07_process_mining

- 486,509 kiện, 43 biến thể quy trình; luồng chuẩn chiếm 76.8% (trung vị 57 giờ từ đặt đến kết thúc); tỷ lệ làm lại (pick lặp/giao nhầm tuyến) 3.46%. _(nguồn: analytics.process_variants; dữ liệu giả lập)_
- Nút thắt lớn nhất là ARRIVED_HUB → OUT_FOR_DELIVERY: chờ trung vị 50.4 giờ (P90 76.7 giờ) trên 74,392 lượt chuyển. _(nguồn: reports/phase7/process_mining.json; dữ liệu giả lập)_

## 07_scenarios_montecarlo

- Biển Đỏ đóng thêm 6 tháng: doanh thu rủi ro trung vị 0.05 tỷ VND (P5-P95 0.00-0.41); 3 tháng: 0.02 tỷ VND. _(nguồn: analytics.scenario_results; dữ liệu giả lập + thật)_
- GSCPI +2σ trong 6 tháng làm cước biển tăng thêm 21 nghìn USD (P5-P95 21-22). _(nguồn: analytics.scenario_results; dữ liệu giả lập + thật)_
