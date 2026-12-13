# 05 — Đặc tả Power BI (PBIP: TMDL + PBIR)

> Claude Code viết dự án Power BI dưới dạng **văn bản** (Power BI Project) để version control và kiểm thử được.
> Người dùng mở `powerbi/LogiPulse.pbip` bằng Power BI Desktop (Windows, bản mới) để xem/hoàn thiện giao diện.

## 1. Cấu trúc thư mục bắt buộc

```
powerbi/
  LogiPulse.pbip
  README_POWERBI.md                    # hướng dẫn mở, đổi DataRoot, refresh, publish, gateway, xác nhận thủ công
  LogiPulse.SemanticModel/
    definition.pbism
    definition/
      model.tmdl                        # culture vi-VN, ref tới tables, expressions
      expressions.tmdl                  # parameter DataRoot + hàm fnLoad
      relationships.tmdl                # >= 20 relationship
      tables/<table>.tmdl               # 1 file / bảng marts + analytics_<bảng> (trừ fct_parcel_event, fct_session_sample, pipeline_run_log)
      tables/_WhatIf_*.tmdl             # bảng tham số what-if (GENERATESERIES)
      tables/_TimeCalc.tmdl             # calculation group time intelligence
      tables/_FieldParams.tmdl          # field parameter (NAMEOF) đổi measure/chiều
      tables/_Measures.tmdl             # bảng measure riêng (khuyến nghị)
  LogiPulse.Report/
    definition.pbir
    definition/
      report.json, version.json
      pages/pages.json
      pages/<page_id>/page.json         # displayName theo mục 5
      pages/<page_id>/visuals/<visual_id>/visual.json
      bookmarks/                        # bookmark kể chuyện 'từ eo biển tới giỏ hàng'
    StaticResources/RegisteredResources/<theme>.json   # theme màu thống nhất
```

Tham khảo schema PBIR/TMDL mới nhất (Microsoft Learn) trước khi viết; nếu không chắc định dạng visual, ưu tiên visual đơn giản (card, line, clustered bar, table, matrix, map/filled map, slicer).

## 2. Nguồn dữ liệu tham số hóa (Power Query M)

```m
// expressions.tmdl
expression DataRoot = "C:\LogiPulse\exports\powerbi\" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]

// Mỗi bảng: đọc Parquet. Hai chế độ:
// (a) Local:  Parquet.Document(File.Contents(DataRoot & "fct_order.parquet"))
// (b) Web (khuyến nghị cho refresh trên Power BI Service, không cần gateway khi repo public):
//     DataRoot = "https://raw.githubusercontent.com/<user>/<repo>/data-store/exports/powerbi/"
//     Parquet.Document(Web.Contents(DataRoot, [RelativePath = "fct_order.parquet"]))
```
- Bắt buộc dùng `Web.Contents(DataRoot, [RelativePath=...])` (URL gốc tĩnh) để Power BI Service chấp nhận refresh theo lịch; chuỗi URL ghép động sẽ bị coi là "dynamic data source" không refresh được.
- Viết hàm `fnLoad = (name as text) => if Text.StartsWith(DataRoot, "http") then Parquet.Document(Web.Contents(DataRoot, [RelativePath = name & ".parquet"])) else Parquet.Document(File.Contents(DataRoot & name & ".parquet"))`.
- Nếu repo private: dùng thư mục OneDrive/SharePoint đồng bộ (connector SharePoint Folder) hoặc on-premises data gateway (personal mode) — ghi rõ trong README_POWERBI.md.

## 3. Mô hình
- Star schema đúng như `contracts/marts_contract.yml`; quan hệ 1-* single direction từ dim → fact.
- `dim_date` đánh dấu Date table (`dataCategory: Time`, key = `date`). Quan hệ phụ (inactive) cho `fct_parcel.delivered_date`, `fct_inbound_shipment.ata_port` → dùng `USERELATIONSHIP`.
- Ẩn cột khóa kỹ thuật ở fact; định dạng: VND `#,0 "₫"`, % `0.0%`, giờ `0.0`.
- Không nạp `fct_parcel_event` và `fct_session_sample` (quá lớn/mẫu, chỉ cho phân tích).
- Nạp kết quả phân tích từ schema `analytics` (xuất thành `exports/powerbi/analytics_<bảng>.parquet`): chokepoint_events, customer_scores, process_variants, forecast, safety_stock, lp_allocation, scenario_results, shap_importance.
- Danh sách relationship tối thiểu (≥ 20):

| From (many) | To (one) |
|---|---|
| fct_order.order_date_key | dim_date.date_key |
| fct_order.customer_id | dim_customer.customer_id |
| fct_order.ship_to_province_code | dim_province.province_code |
| fct_order.warehouse_id | dim_warehouse.warehouse_id |
| fct_order.campaign_code | dim_campaign.campaign_code |
| fct_order_item.order_id | fct_order.order_id |
| fct_order_item.sku | dim_product.sku |
| fct_parcel.order_id | fct_order.order_id |
| fct_parcel.carrier_code | dim_carrier.carrier_code |
| fct_parcel.dest_province_code | dim_province.province_code |
| fct_inbound_shipment.lane_id | dim_lane.lane_id |
| fct_inbound_shipment.supplier_id | dim_supplier.supplier_id |
| fct_inbound_shipment.dest_warehouse_id | dim_warehouse.warehouse_id |
| fct_po_line.sku | dim_product.sku |
| fct_inventory_daily.date_key | dim_date.date_key |
| fct_inventory_daily.sku | dim_product.sku |
| fct_inventory_daily.warehouse_id | dim_warehouse.warehouse_id |
| fct_port_daily.port_code | dim_port.port_code |
| fct_port_daily.date_key | dim_date.date_key |
| fct_chokepoint_daily.chokepoint_code | dim_chokepoint.chokepoint_code |
| fct_chokepoint_daily.date_key | dim_date.date_key |
| fct_weather_daily.province_code | dim_province.province_code |
| fct_review.order_id | fct_order.order_id |
| fct_return.order_id | fct_order.order_id |
| dim_product.supplier_id | dim_supplier.supplier_id |

## 4. Measures (≥ 30; tên bắt buộc in đậm)

| Measure | DAX gợi ý |
|---|---|
| **GMV** | `CALCULATE(SUM(fct_order[gmv_vnd]), fct_order[is_cancelled] = FALSE())` |
| **Orders** | `CALCULATE(COUNTROWS(fct_order), fct_order[is_cancelled] = FALSE())` |
| **AOV** | `DIVIDE([GMV], [Orders])` |
| **Cancel Rate %** | `DIVIDE(CALCULATE(COUNTROWS(fct_order), fct_order[is_cancelled]), COUNTROWS(fct_order))` |
| **OTD %** | `DIVIDE(CALCULATE(COUNTROWS(fct_parcel), fct_parcel[is_on_time] = TRUE()), CALCULATE(COUNTROWS(fct_parcel), fct_parcel[parcel_status] = "delivered"))` |
| **OTD % LY** | `CALCULATE([OTD %], SAMEPERIODLASTYEAR(dim_date[date]))` |
| **Avg Last Mile Hours** | `CALCULATE(AVERAGE(fct_parcel[last_mile_hours]), fct_parcel[parcel_status] = "delivered")` |
| **Late Parcels** | `CALCULATE(COUNTROWS(fct_parcel), fct_parcel[is_on_time] = FALSE())` |
| **Failed Delivery %** | theo định nghĩa KPI (04_ANALYSIS_SPEC) |
| **Return Rate %** | theo định nghĩa KPI |
| **Avg Rating** | `AVERAGE(fct_review[rating])` |
| **Stockout Rate %** | `DIVIDE(CALCULATE(COUNTROWS(fct_inventory_daily), fct_inventory_daily[is_stockout]), COUNTROWS(fct_inventory_daily))` |
| **Days of Cover** | `AVERAGE(fct_inventory_daily[days_of_cover])` |
| **Inbound Ocean Transit Days** | `CALCULATE(AVERAGE(fct_inbound_shipment[ocean_transit_days]), fct_inbound_shipment[mode] <> "truck")` |
| **ETA Delay Days** | `AVERAGE(fct_inbound_shipment[eta_delay_days])` |
| **Freight Cost per TEU** | `DIVIDE(SUM(fct_inbound_shipment[freight_cost_usd]), SUM(fct_inbound_shipment[teu]))` |
| **Chokepoint Transits vs 2023 %** | `AVERAGE(fct_chokepoint_daily[pct_vs_2023_baseline])` |
| **Port Calls 7D** | `AVERAGE(fct_port_daily[portcalls_7d_avg])` |
| **GSCPI** | `AVERAGE(fct_gscpi_monthly[gscpi])` |
| **GMV YoY %** | `VAR ly = CALCULATE([GMV], SAMEPERIODLASTYEAR(dim_date[date])) RETURN DIVIDE([GMV] - ly, ly)` |
| **Data As Of** | `MAX(fct_order[order_ts_local])` (hoặc từ pipeline_run_log nếu nạp) |
| **Rows Quarantined** | `CALCULATE(COUNTROWS(dq_issue_log), dq_issue_log[action] = "quarantined")` |
| **Contribution Margin** | `SUM(fct_order[contribution_margin_vnd])` |
| **Cost to Serve per Order** | `DIVIDE(SUM(fct_order[cost_to_serve_vnd]), [Orders])` |
| **Cumulative GMV %** | Pareto: xếp hạng SKU theo GMV bằng `RANKX`/`WINDOW`, cộng dồn ÷ tổng |
| **OTD UCL** / **OTD LCL** | SPC p-chart: `p̄ ± 3·sqrt(p̄(1−p̄)/n)` theo tuần |
| **Retention Rate** | `DIVIDE(SUM(agg_cohort_retention[active_customers]), SUM(agg_cohort_retention[cohort_size]))` |
| **Session Conversion %** | `DIVIDE(SUM(fct_funnel_daily[orders_placed]), SUM(fct_funnel_daily[sessions]))` |
| **Cart Rate %** | `DIVIDE(SUM(fct_funnel_daily[add_to_cart]), SUM(fct_funnel_daily[product_views]))` |
| **Revenue at Risk P95** | từ `analytics_scenario_results` (metric = revenue_at_risk_vnd) theo kịch bản chọn |
| **Scenario Revenue Impact** | what-if: `[GMV] × [Diversion Months Value]/12 × hệ số độ nhạy` (độ nhạy lấy từ Phase 6–7) |
| **Optimized Cost Saving %** | so sánh scenario current vs optimized trong `analytics_lp_allocation` |
| **CLV 12M** | `SUM(analytics_customer_scores[clv_12m_vnd])` |
| Thêm ≥ 12 measure | GMV MTD/YTD, Orders LY, Units, COD Share %, Express Share %, Avg Port Dwell Days, Diversion-era Transit Delta, Customers Active 90D, Churn Prob Avg, Forecast P10/P50/P90, Safety Stock Units, Happy Path Share… (tổng ≥ 45) |

## 5. Trang báo cáo (≥ 10; `displayName` phải chứa từ khóa in đậm)

| Trang | Visual & kỹ thuật |
|---|---|
| **Executive** Overview | KPI cards (GMV, Orders, OTD %, Contribution Margin, Avg Rating, Revenue at Risk P95), GMV vs LY, smart narrative/ô text insight, bookmark dẫn dắt câu chuyện |
| Global **Disruption** Monitor | Line chart transits vs 2023 có **anomaly detection**, overlay `analytics_chokepoint_events`, GSCPI, port calls + forecast P10–P90 |
| **Inbound** Supply | Transit theo lane trước/sau gián đoạn, ETA delay, cước/TEU, dwell theo cảng |
| **Inventory** & Stockout | Ma trận ABC-XYZ, Pareto SKU (Cumulative GMV %), safety stock đề xuất vs hiện tại, days of cover |
| **Last-Mile** Delivery | Bản đồ OTD theo tỉnh, **SPC control chart** OTD tuần (UCL/LCL), OTD theo hãng/zone, mưa vs giờ giao, process variants (happy path, MISROUTED) |
| **Customer Lifecycle** & **Funnel** | Ma trận cohort (first_late vs first_on_time), đường retention, phễu session → purchase theo kênh/thiết bị, tác động hết hàng, phân khúc + CLV |
| **Root Cause** & **What-if** | **Decomposition Tree** (OTD/Contribution Margin), **Key Influencers** (is_on_time, rating thấp) — kèm chú thích "tương quan ≠ nhân quả, xem DiD/RDD"; slicer what-if (số tháng đi vòng, % tăng cước, safety stock) → Scenario Revenue Impact; bảng Monte Carlo P05/P50/P95 |
| **Cost to Serve** & Network | Driver tree chi phí/đơn, waterfall net revenue → margin, so sánh phân bổ LP current vs optimized |
| Forecasts | Dự báo phân cấp toàn quốc → kho → ngành với dải P10–P90, so với thực tế |
| **Data Quality** & Freshness | Data As Of, lỗi theo loại/hành động, đối chiếu KPI với expected_kpis |
| Trang drill-through / tooltip | Chi tiết theo tỉnh hoặc lane (drill-through), tooltip page cho bản đồ |

Tổng ≥ 40 visual. Dùng **field parameters** (đổi measure/chiều), **calculation group** (Current/LY/YoY/MTD/YTD), `USERELATIONSHIP` cho ngày giao/ngày cập cảng.
Không dùng visual Q&A (Microsoft đã thông báo ngừng hỗ trợ). README_POWERBI.md ghi rõ cách bật/kiểm tra Key Influencers, Decomposition Tree, anomaly detection.

## 6. Xác nhận thủ công (người dùng — sau khi /goal hoàn tất)
1. Mở `LogiPulse.pbip` → đặt `DataRoot` = đường dẫn tuyệt đối tới `exports\powerbi\` → Refresh.
2. Trang Data Quality & Freshness: đối chiếu GMV, Orders, OTD %, Avg Rating với `reports/kpis/expected_kpis.csv`.
3. Sửa giao diện nếu cần (Desktop sẽ ghi lại PBIR) → commit.
4. Chạy `python run.py gate 8 --confirm-manual`.
5. (Tùy chọn) Publish lên Power BI Service, đổi `DataRoot` sang URL raw GitHub của nhánh `data-store`, đặt scheduled refresh sau giờ chạy GitHub Actions.
