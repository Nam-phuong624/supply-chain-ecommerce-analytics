# 04 — Đặc tả phân tích (Analysis Specification)

> Câu chuyện xuyên suốt: **"Từ eo biển Bab el-Mandeb tới giỏ hàng ở TP.HCM"** — gián đoạn chuỗi cung ứng toàn cầu
> (dữ liệu thật) lan truyền qua nhập hàng → tồn kho → phễu mua → giao hàng → trải nghiệm → vòng đời khách → lợi nhuận.
> Mọi phân tích phải trả lời được: *"chuyện gì xảy ra, vì sao, nếu… thì sao, nên làm gì"*.

## 1. Định nghĩa KPI (nguồn sự thật cho SQL, notebook và DAX)

| kpi_name | Định nghĩa (khớp kiểm thử Phase 5) | Đơn vị |
|---|---|---|
| orders_total | Số đơn `not is_cancelled` | đơn |
| gmv_vnd_total | Σ `gmv_vnd` của đơn không hủy | VND |
| aov_vnd | TB `gmv_vnd` của đơn không hủy | VND |
| cancel_rate | Tỷ lệ đơn `is_cancelled` / tổng đơn | 0–1 |
| otd_rate | Tỷ lệ `is_on_time` trên kiện `delivered` | 0–1 |
| avg_last_mile_hours | TB `last_mile_hours` của kiện đã giao | giờ |
| failed_delivery_rate | Kiện failed/returned_to_sender ÷ kiện ở trạng thái kết thúc | 0–1 |
| return_rate | Tỷ lệ `is_returned` trên đơn delivered/returned | 0–1 |
| avg_rating | TB `rating` | sao |
| stockout_rate | Tỷ lệ dòng `is_stockout` trong fct_inventory_daily | 0–1 |
| inbound_avg_ocean_transit_days | TB `ocean_transit_days` lô đường biển đã cập cảng | ngày |
| freight_cost_per_teu_usd | Σ freight_cost_usd ÷ Σ teu (đường biển, teu > 0) | USD/TEU |
| cost_to_serve_per_order_vnd | TB `cost_to_serve_vnd` đơn không hủy | VND |
| contribution_margin_total_vnd | Σ `contribution_margin_vnd` đơn không hủy | VND |
| session_conversion_rate | Σ orders_placed ÷ Σ sessions (fct_funnel_daily) | 0–1 |
| repeat_customer_rate | Tỷ lệ khách có ≥ 2 đơn trên khách có ≥ 1 đơn | 0–1 |

Chi phí (marts.fct_order): `cost_to_serve = pick_pack + last_mile_cost + payment_fee + cod_fee + return_cost`;
`net_revenue = 0 nếu hủy, ngược lại gmv + shipping_fee − refund`; `contribution_margin = net_revenue − cogs − landed_freight − cost_to_serve`.

`reports/kpis/expected_kpis.csv` (`kpi_name, scope, value, unit, definition`): mỗi KPI có `scope=all` và `scope=year=YYYY`.

## 2. Phase 5 — EDA (≥ 3 notebook `analysis/notebooks/05_*.ipynb` → thực thi vào `reports/notebooks/`)

| Notebook | Nội dung tối thiểu |
|---|---|
| 05_macro_overview | Chokepoint (Bab el-Mandeb, Suez, Cape, Malacca, Taiwan), lượt tàu 4 cảng VN, GSCPI; trước/sau 11/2023 |
| 05_commercial_overview | GMV/đơn theo thời gian, mùa vụ, ngày đôi, Tết, kênh/thiết bị/thanh toán/ngành, phễu tổng quan, khách mới vs cũ |
| 05_logistics_overview | OTD theo kho/zone/hãng/tỉnh, last-mile vs mưa, COD & giao thất bại, inbound theo lane, tồn kho, chi phí/đơn |

Đầu ra: ≥ 8 biểu đồ `reports/figures/05_*.png`; `reports/phase5/eda_findings.md` ≥ 10 gạch đầu dòng có số.

## 3. Phase 6 — Suy luận nhân quả & vòng đời khách hàng (≥ 5 notebook `06_*.ipynb`)

| # | Câu hỏi | Kỹ thuật | Đầu ra kiểm thử |
|---|---|---|---|
| C1 | Khi nào tuyến Biển Đỏ gián đoạn? | STL + rolling z-score + changepoint PELT (2 phương pháp đối chiếu) | `analytics.chokepoint_events` |
| C2 | Gián đoạn làm transit lane EU tăng bao nhiêu? | DiD (treated L08–L10 vs lane châu Á), event study ≥ 6 kỳ, parallel-trends test, placebo, SE cluster lane-tuần; **synthetic control** để đối chiếu (khuyến khích) | `reports/phase6/redsea_did.json`, tham số `redsea_diversion_extra_transit_days` |
| C3 | GSCPI tác động cước? | Hồi quy cost/base ~ GSCPI_asof + diversion + surcharge; bootstrap CI | `gscpi_freight_cost_sensitivity` |
| C4 | Mưa làm chậm giao bao nhiêu? | OLS fixed effects zone×service×carrier, SE robust, kiểm tra tuyến tính theo bins | `rain_lastmile_delay_hours_per_10mm` |
| C5 | Trễ làm giảm rating bao nhiêu? | So sánh có kiểm soát + OLS & ordered logit | `late_delivery_rating_drop` |
| C6 | 11.11 tăng đơn bao nhiêu lần? | Negative Binomial GLM: trend + dow + Fourier + dummy chiến dịch | `campaign_1111_demand_multiplier` |
| C7 | Mốc cutoff 16:00 ảnh hưởng gì? | **Regression discontinuity** (biến chạy `minutes_from_cutoff`): local linear, chọn bandwidth tối ưu (MSE/IK), kernel tam giác; outcome: promised_days, is_on_time, rating; kiểm định mật độ (McCrary/rddensity); placebo cutoff 14:00 & 18:00 | `reports/phase6/rdd_cutoff.json` |
| C8 | Retention theo cohort; đơn đầu trễ ảnh hưởng thế nào? | Ma trận cohort tháng (all / first_late / first_on_time) | `marts.agg_cohort_retention`, `reports/phase6/cohort.json` |
| C9 | Churn: định nghĩa, nguyên nhân, dự báo | Chọn N từ phân phối inter-purchase (P80–P90); Kaplan-Meier thời gian tới đơn 2; Cox PH (kiểm định PH); risk ratio mua lại 180 ngày có kiểm soát cohort; classifier churn (temporal split) | `reports/phase6/churn.json`, tham số `late_first_order_repurchase_ratio_180d` |
| C10 | CLV | BG/NBD + Gamma-Gamma (PyMC-Marketing hoặc tự cài bằng scipy; **không dùng `lifetimes`**); calibration/holdout | `reports/phase6/clv.json`, cột `p_alive`, `clv_12m_vnd` |
| C11 | Phễu: rơi rụng ở đâu, hết hàng/phí ship ảnh hưởng ra sao? | Conversion từng bước theo kênh/thiết bị; so sánh tỷ lệ (z-test, CI) view hết hàng vs còn hàng; hồi quy logistic trên sessions_sample; phễu sau mua (placed → released → handed_over → delivered → reviewed) | `reports/phase6/funnel.json`, tham số `stockout_view_cart_drop` |
| C12 | Phân khúc khách hàng | RFM + K-means/GMM với đặc trưng logistics (tỷ lệ bị trễ, COD, vùng xa, xuất kho chéo); silhouette/elbow; đặt tên & hành động | `analytics.customer_scores`, `reports/phase6/segmentation.json` |

### Định dạng JSON (trường bắt buộc — xem test `test_phase6_causal_customer.py`)
- `param_recovery.json`: `{"params": {name: {estimate, ci_low, ci_high, method, notebook}}}` cho **7** tham số.
- `redsea_did.json`: treated_lanes, control_lanes, pre_period, post_period, estimate_days, ci95, parallel_trends_pvalue, placebo_estimate_days, event_study[].
- `rdd_cutoff.json`: running_variable, cutoff ("16:00"), outcomes{promised_days:{estimate, ci95}, is_on_time:{…}, …}, bandwidth_minutes, kernel, density_test_pvalue, placebo_cutoffs[{cutoff, estimate, ci95}].
- `cohort.json`: retention_m1, retention_m3, retention_m6, late_vs_ontime_m3_gap_pp, notes.
- `churn.json`: churn_definition_days, definition_rationale, km_median_days_to_second_order, cox{covariates, hr_first_order_late, hr_ci95, concordance, ph_assumption_pvalue}, classifier{split, train_end, test_start, auc_model, auc_baseline, features}.
- `clv.json`: model, calibration_end, holdout_days, mae_model, mae_baseline, corr_pred_actual.
- `funnel.json`: overall{view_rate, cart_rate, checkout_rate, purchase_rate, session_conversion}, by_channel{5 kênh}, by_device, stockout_effect, fee_effect, post_purchase_funnel{steps[], rates[]}.
- `segmentation.json`: k, silhouette, features[], segments[].

**Cấm** đọc `config/generator.yaml`/`ground_truth` trong `analysis/`, `src/logipulse/analysis/`, notebook (có test kiểm tra).

## 4. Phase 7 — Dự báo, tối ưu, mô phỏng, process mining, cost-to-serve, ML (≥ 5 notebook `07_*.ipynb`)

| # | Câu hỏi | Kỹ thuật | Đầu ra kiểm thử |
|---|---|---|---|
| P1 | Dự báo lượt tàu tuần 4 cảng VN (8 tuần) | SARIMAX/ETS/LightGBM; rolling-origin ≥ 6 gốc; MASE vs seasonal naive; khoảng P10–P90 | `forecast_backtest.json.port_calls`, `analytics.forecast` (level=port) |
| P2 | Dự báo đơn ngày 28 ngày: toàn quốc → kho → kho×ngành | **Dự báo phân cấp + reconciliation (MinT/OLS, `model='reconciled'`)**, dự báo xác suất (quantile/conformal), WAPE vs seasonal naive 7 ngày; coverage P10–P90 ∈ [0.70, 0.92] | `forecast_backtest.json.demand`, `analytics.forecast` |
| P3 | Tồn kho: ABC-XYZ, safety stock, điểm đặt hàng | ABC (GMV) × XYZ (CV nhu cầu); safety stock từ phân vị dự báo + biến động lead time thật theo lane; **mô phỏng Monte Carlo ≥ 200 lần** so chính sách hiện tại vs đề xuất (fill rate, giá trị tồn) | `analytics.safety_stock`, `reports/phase7/inventory_policy.json` |
| P4 | Phân bổ tỉnh → kho → hãng tối ưu | **Quy hoạch tuyến tính** (PuLP/OR-Tools): min chi phí (last-mile + pick-pack + phạt trễ) s.t. công suất kho & hãng (`carrier_capacity.csv`), OTD tối thiểu, mỗi tỉnh được phục vụ đủ; tham số chi phí/OTD ước lượng từ dữ liệu lịch sử (gồm cả xuất kho chéo) | `analytics.lp_allocation` (current/optimized), `reports/phase7/lp_allocation.json` |
| P5 | Rủi ro doanh thu khi gián đoạn | **Monte Carlo ≥ 1.000 lần**, ≥ 3 kịch bản (Biển Đỏ đóng thêm 3/6 tháng, Cái Mép tắc 2 tuần + mùa mưa, GSCPI +2σ); đầu vào ngẫu nhiên từ phân phối ước lượng ở Phase 6–7 | `analytics.scenario_results`, `reports/phase7/scenarios.json` |
| P6 | Quy trình giao hàng thực tế ra sao? | **Process mining** (pm4py): event log từ fct_parcel_event (case=parcel_id, activity=event_type, timestamp, resource); variants, DFG, thời gian chờ giữa bước, conformance với happy path, rework (PICK_STARTED lặp, MISROUTED) | `analytics.process_variants`, `reports/phase7/process_mining.json` |
| P7 | Lãi/lỗ trên mỗi đơn ở đâu? | **Cost-to-serve**: phân rã chi phí theo tỉnh, zone, thanh toán, hãng, ngành; tỷ lệ đơn lỗ; driver tree | `reports/phase7/cost_to_serve.json` |
| P8 | Kiện nào có nguy cơ trễ (tại thời điểm bàn giao)? | LightGBM vs logistic baseline (zone, service); temporal split; calibration (Brier); SHAP | `reports/phase7/delay_model.json` (+`model_name`), `analytics.shap_importance` |

### JSON Phase 7 (trường bắt buộc — xem `test_phase7_advanced.py`)
- `forecast_backtest.json`: {port_calls, demand}: model, metric, model_score, baseline_name, baseline_score, n_origins, horizon, interval_coverage_p10_p90.
- `inventory_policy.json`: service_level_target, simulated_fill_rate_current/recommended, avg_inventory_value_current/recommended_vnd, n_sims.
- `lp_allocation.json`: solver, status ("Optimal"), objective, constraints, current/optimized_cost_per_day_vnd, current/optimized_otd, min_otd_constraint.
- `scenarios.json`: scenarios[{scenario_id, description, assumptions, random_inputs}].
- `process_mining.json`: n_cases, bottlenecks[≥3], conformance_rate, rework_rate, dfg_edges.
- `cost_to_serve.json`: cost_to_serve_per_order_vnd (= TB SQL), contribution_margin_per_order_vnd, by_province[34], by_payment_method[5], by_zone, loss_making_share, drivers.
- `delay_model.json`: target, model_name, split="temporal", train_end, test_start, auc_model, auc_baseline, features[], calibration_brier. Biến cấm: delivered_ts_local, delivered_date, last_mile_hours, days_late, is_on_time, order_to_delivery_hours, attempts, parcel_status.

## 5. Ngoài phạm vi (ghi vào README "Hướng mở rộng")
Interrupted time series, mediation analysis, Bayes phân cấp cho hãng×tỉnh, Croston/TSB, VAR, độ co giãn giá & ngưỡng freeship, market basket (FP-growth), bài toán vị trí kho p-median, AHP/TOPSIS nhà cung cấp, queueing kho ngày chiến dịch.

## 6. Tiêu chuẩn chất lượng
- Notebook: mục tiêu → dữ liệu → phương pháp → kiểm tra giả định → kết quả → hàm ý nghiệp vụ.
- Tiêu đề biểu đồ nêu insight. Mọi số trong INSIGHTS.md truy vết được.
- Ghi rõ insight dựa trên dữ liệu **thật** (C1, P1) hay **giả lập**.
- Đối chiếu tương quan (Key Influencers trên Power BI) với kết quả nhân quả (DiD/RDD) — nêu rõ khác biệt.
