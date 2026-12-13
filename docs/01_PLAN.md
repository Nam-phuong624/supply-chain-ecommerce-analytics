# 01 — Kế hoạch dự án LogiPulse VN

## 1. Tóm tắt

| Mục | Nội dung |
|---|---|
| Tên | **LogiPulse VN** — Giám sát gián đoạn chuỗi cung ứng & hiệu suất logistics cho TMĐT bán lẻ |
| Bối cảnh | LP Commerce (hư cấu): bán lẻ đa ngành qua web/app/marketplace, 3 kho (TP.HCM, Bắc Ninh, Đà Nẵng), nhập hàng từ VN/Trung Quốc/Hàn/Nhật/Mỹ/EU qua Cát Lái, Cái Mép, Hải Phòng, Đà Nẵng |
| Dữ liệu | **Thật**: IMF PortWatch (cảng + chokepoint, ngày), NY Fed GSCPI (tháng), Open-Meteo (thời tiết 34 tỉnh, ngày). **Giả lập có kiểm soát**: 15 bảng vận hành (đơn, kiện, tracking, tồn kho, PO, container…) được điều khiển bởi tín hiệu thật |
| Câu hỏi lõi | Gián đoạn toàn cầu (Biển Đỏ, tắc cảng, áp lực chuỗi cung ứng) và thời tiết tác động bao nhiêu tới lead time, chi phí, tồn kho, giao hàng và trải nghiệm khách — và nên làm gì? |
| Đầu ra | Pipeline tự cập nhật hằng ngày (GitHub Actions) → DuckDB star schema → Power BI (PBIP) + notebook phân tích + INSIGHTS.md; lịch sử git commit theo từng tác vụ trên GitHub |
| Cách triển khai | Claude Code + `/goal`, 11 phase (0–10), mỗi phase có cổng kiểm thử khóa (`python run.py gate N`); mỗi tác vụ = 1 commit tự push; mỗi cổng PASS = commit + tag `gate-N` |

## 2. Phản biện thiết kế & cách xử lý

| # | Rủi ro / phản biện | Hệ quả nếu bỏ qua | Cách xử lý trong dự án |
|---|---|---|---|
| 1 | Agent tự viết code **và** tự viết test → có thể "nới test cho qua" | Cổng kiểm thử vô nghĩa | Kiểm thử nghiệm thu, contract, config sự thật được **khóa bằng fingerprint SHA-256** + git tag `kit-v1`; điều kiện `/goal` chứa fingerprint → sửa file khóa là goal không bao giờ đạt |
| 2 | Bộ đánh giá của `/goal` chỉ đọc hội thoại, không tự chạy lệnh | Claude có thể "tuyên bố" xong | Điều kiện goal yêu cầu **output nguyên văn** của `python run.py gate all` trong lượt gần nhất |
| 3 | Dữ liệu giả lập quá sạch → phần làm sạch chỉ là hình thức | Không thể hiện kỹ năng cleaning | 10 loại lỗi thực tế (tên tỉnh cũ sau sáp nhập 63→34, alias, thiếu timezone, sự kiện sai thứ tự, sai tiền tệ…) + **manifest đáp án** → đo recall/precision |
| 4 | Dữ liệu giả lập → insight vô giá trị | Nhà tuyển dụng nghi ngờ | (a) cài sự thật ẩn & bắt buộc **ước lượng lại** được (chứng minh phương pháp đúng); (b) phân tích tín hiệu **thật** phải phát hiện sự kiện thật (Biển Đỏ 11/2023); (c) README ghi rõ phạm vi giả lập |
| 5 | Agent "điền đáp án" từ generator.yaml | Gian lận | Test cấm code phân tích tham chiếu `ground_truth`/`generator.yaml`; người dùng review notebook |
| 6 | Hai nguồn không liên quan | Dự án rời rạc | Mọi bảng vận hành join được với vĩ mô qua `date`, `port_code`, `lane_id→chokepoint`, `province_code→weather`, GSCPI as-of |
| 7 | Rò rỉ dữ liệu tương lai (mô phỏng & ML) | Kết quả ảo | Generator day-step chỉ dùng dữ liệu ≤ ngày mô phỏng; mô hình trễ dùng temporal split + danh sách biến cấm |
| 8 | Dữ liệu nguồn bị điều chỉnh (PortWatch sơ bộ, GSCPI revise) | Số liệu lệch, trùng | Cửa sổ kéo lại (revision lookback) + upsert theo khóa + lưu vintage `_ingested_at` |
| 9 | Runner GitHub Actions không giữ trạng thái | Incremental không hoạt động | Nhánh mồ côi `data-store` (snapshot, force-push sau khi cổng DQ đạt) |
| 10 | Power BI không kiểm thử tự động được trọn vẹn & chỉ chạy Windows | Agent không thể "nhìn" dashboard | PBIP dạng văn bản (TMDL/PBIR) → test cấu trúc, measure, quan hệ; phần nhìn là **cổng thủ công** của người dùng |
| 11 | Power BI Service không refresh nguồn URL ghép động | Dashboard không tự cập nhật | `Web.Contents(DataRoot, [RelativePath=…])`; repo public; hoặc OneDrive/gateway |
| 12 | Windows: không có `make`, CRLF, mã hóa tiếng Việt, path có khoảng trắng | Lệnh lỗi vặt | `run.py` thay Makefile; `.gitattributes eol=lf`; fingerprint chuẩn hóa CRLF; `PYTHONUTF8=1`; pathlib |
| 13 | Dung lượng dữ liệu vượt Git/Power BI | Push lỗi, model nặng | Quy mô ~500–650 nghìn đơn; Parquet zstd theo tháng; không nạp bảng sự kiện vào Power BI |
| 14 | API nguồn sập/đổi schema | Pipeline gãy | Retry/backoff, contract test, freshness alert, cấm bịa dữ liệu, tạo issue tự động |
| 15 | Phiên `/goal` rất dài, ngữ cảnh bị nén | Agent quên quyết định | `docs/PROGRESS.md` + `docs/DECISIONS.md` cập nhật sau mỗi phase; commit theo phase; có thể resume |
| 16 | Chi phí/thời gian chạy lớn | Tốn hạn mức | Cho phép chạy từng phase (goal theo phase); generator vectorize, backfill ≤ 20 phút |
| 17 | Sáp nhập tỉnh 2025 → dữ liệu lịch sử dùng tên cũ | Sai phân tích địa lý | Chuẩn hóa về 34 tỉnh, bảng map 63→34 — vừa là thách thức làm sạch thực tế |
| 18 | Churn/phễu/RDD trên dữ liệu giả lập không có cơ chế → "không tìm ra gì" | Phân tích rỗng | Cài cơ chế có kiểm soát: dropout phụ thuộc đơn đầu trễ, hết hàng giảm add-to-cart, cutoff 16:00 duy nhất; 2 tham số mới vào ground truth |
| 19 | Dữ liệu phễu từng sự kiện quá lớn | Vượt Git/Power BI | Bảng tổng hợp ngày×kênh×thiết bị×ngành×vùng + mẫu 2% phiên |
| 20 | Commit thưa/thiếu, lịch sử không gắn với kiểm thử | Khó quay lui, khó chứng minh quy trình | Gate chặn nếu cây chưa sạch hoặc < 3 commit tác vụ/phase; gate tự commit + tag + push; deny force-push/rebase/tag thủ công |
| 21 | Push cần xác thực, agent không được giữ mật khẩu | Push hỏng giữa chừng hoặc lộ token | Người dùng đăng nhập Git Credential Manager **một lần**; không lưu token trong repo; push lỗi chỉ cảnh báo |
| 22 | Email commit hiển thị công khai trên repo public | Lộ thông tin cá nhân | Người dùng đã chọn email này; có thể đổi sang email noreply của GitHub bằng cách sửa `gates/gates.yaml` + relock |

## 3. Kiến trúc

```
                ┌──────────── GitHub Actions (cron 06:17 VN) ────────────┐
                │                                                         │
IMF PortWatch ──┤ ingest (watermark + revision window, retry, contract)   │
NY Fed GSCPI  ──┤        │                                                │
Open-Meteo    ──┤        ▼                                                │
                │  data/lake/raw (Parquet) ──► generate (day-step sim)    │
                │                               │  + defects + manifest   │
                │                               ▼                         │
                │                    data/lake/generated (CDC, Parquet)   │
                │                               │                         │
                │      dbt (DuckDB): staging → intermediate → marts       │
                │      + dbt tests + contract tests + dq_issue_log        │
                │                               │                         │
                │     notebooks (papermill) ◄───┤──► exports/powerbi      │
                │                               │                         │
                │     push snapshot → branch data-store  ─────────────────┼──► Power BI (PBIP)
                └─────────────────────────────────────────────────────────┘     DataRoot = local | raw GitHub URL
```

Stack: Python 3.12 · DuckDB · dbt-core + dbt-duckdb · pandas/pyarrow · statsmodels · scikit-learn · LightGBM · SHAP · ruptures · pandera · papermill · pytest · ruff · GitHub Actions · Power BI Desktop (PBIP/TMDL/PBIR).

## 4. Kế hoạch theo phase (mỗi phase kết thúc bằng `python run.py gate N` PASS → commit + tag `gate-N` + push)

| Phase | Mục tiêu | Công việc chính | Cổng (tests/acceptance) |
|---|---|---|---|
| 0 | Môi trường & khung | venv, deps, package `src/logipulse`, `commands.py`, dbt profile, git identity/remote, PROGRESS/DECISIONS, unit test đầu tiên | Import đủ thư viện, CLI đủ subcommand, ruff sạch, ≥ 3 commit `(p0)` |
| 1 | Ingest dữ liệu thật | ArcGIS phân trang, map portid, GSCPI, Open-Meteo 34 tỉnh, watermark + revision upsert, SOURCE_NOTES | Contract raw, độ phủ 2019→nay, thấy sụt giảm Biển Đỏ |
| 2 | Bộ sinh vận hành | Day-step: inbound/diversion, tồn kho, cutoff 16:00, quy trình kho/hub, xuất kho chéo, công suất hãng, last-mile + mưa, thanh toán, vòng đời KH, phễu, defects, CDC, tất định | Contract generated (17 bảng), đỉnh 11.11, hiệu ứng Biển Đỏ, phễu khớp đơn, cutoff, biến thể quy trình, tất định & idempotent |
| 3 | Staging & làm sạch | `stg_*` cho 17 bảng + 4 nguồn; chuẩn hóa tỉnh/SKU/tz/tiền tệ; khử trùng CDC; quarantine; dq_issue_log | Recall ≥ 95%, precision ≥ 90% mỗi loại lỗi |
| 4 | Star schema | Marts theo contract (29 bảng) gồm chi phí/margin, phễu, cohort; ≥ 60 dbt tests; dq_report | PK/FK/accepted/range, đẳng thức chi phí, phễu = số đơn |
| 5 | EDA & KPI | 3 notebook, ≥ 8 biểu đồ, 16 KPI (all + theo năm) | KPI khớp SQL độc lập |
| 6 | Nhân quả & khách hàng | C1–C12 (`04_ANALYSIS_SPEC`): DiD, RDD, hồi quy, cohort, churn (KM/Cox/classifier), CLV, phễu, phân khúc | Ước lượng lại 7 tham số ẩn; sự kiện Biển Đỏ thật; placebo; kiểm định mật độ RDD |
| 7 | Dự báo, tối ưu, mô phỏng | P1–P8: dự báo phân cấp + xác suất, ABC-XYZ + safety stock + Monte Carlo tồn kho, LP phân bổ, Monte Carlo rủi ro, process mining, cost-to-serve, mô hình trễ + SHAP | Thắng baseline, coherence phân cấp, coverage P10–P90, LP optimal & không vượt công suất, ≥ 1.000 mô phỏng |
| 8 | Power BI | Export marts + analytics; PBIP ≥ 10 trang, ≥ 45 measure, what-if, calc group, field parameter, Pareto, SPC, Decomposition Tree, Key Influencers, drill-through, bookmark | Cấu trúc PBIP + **xác nhận thủ công** |
| 9 | Tự động hóa | `run.py pipeline` incremental, `daily_pipeline.yml`, `ci.yml`, AUTOMATION.md, ≥ 40 unit test | last_run success & incremental |
| 10 | Đóng gói | README portfolio (liệt kê kỹ thuật), ≥ 10 insight, DATA_DICTIONARY, dbt docs, ≥ 8 ADR | Tài liệu đủ; ≥ 40 commit tác vụ; có tag gate-0…gate-9 |

## 5. Bộ kỹ năng DA được thể hiện

| Nhóm kỹ năng | Bằng chứng trong dự án |
|---|---|
| Thu thập dữ liệu | API REST/ArcGIS phân trang, retry, incremental watermark, xử lý revision |
| Data modeling & SQL | dbt staging→marts, star schema, incremental merge, window function, as-of join |
| Data quality | Data contract, dbt tests, recall/precision phát hiện lỗi, quarantine, freshness |
| Thống kê & suy luận nhân quả | DiD + event study + placebo, (synthetic control), **regression discontinuity**, hồi quy fixed effects, NegBin GLM, bootstrap CI |
| Phân tích khách hàng | Cohort retention, churn (Kaplan-Meier, Cox PH, classifier), CLV (BG/NBD + Gamma-Gamma), phễu chuyển đổi, RFM + clustering |
| Vận trù & mô phỏng | **Quy hoạch tuyến tính** phân bổ tỉnh–kho–hãng, ABC-XYZ + safety stock, **Monte Carlo** chính sách tồn kho & rủi ro doanh thu |
| Process mining | Event log, variants, DFG, bottleneck, conformance, rework |
| Tài chính vận hành | **Cost-to-serve**, contribution margin, landed cost |
| Chuỗi thời gian | STL, changepoint, z-score, SARIMAX/LightGBM, rolling-origin backtest, **dự báo phân cấp + reconciliation**, dự báo xác suất |
| Machine learning | Phân loại rủi ro trễ, temporal split, SHAP, phân khúc RFM + K-means |
| BI | Power BI TMDL/PBIR, DAX time intelligence, calculation group, field parameter, what-if, Pareto, SPC, Decomposition Tree, Key Influencers, anomaly detection, drill-through, bookmark |
| Quy trình kỹ thuật | Git commit theo tác vụ (Conventional Commits), tag theo cổng kiểm thử, CI |
| Tự động hóa / DataOps | GitHub Actions cron, CI, state management, cảnh báo, backfill |
| Nghiệp vụ logistics & TMĐT | Lead time, OTD, dwell, TEU, diversion, safety stock (s,S), COD, ngày đôi, Tết, sáp nhập tỉnh |
| Giao tiếp | INSIGHTS.md có số liệu + khuyến nghị, README portfolio, ADR |

## 6. Ngoài phạm vi (ghi rõ để tránh scope creep)
- Không dùng dữ liệu cá nhân thật; không gọi API trả phí; không triển khai cloud warehouse.
- Không tối ưu tuyến xe giao hàng (VRP); LP chỉ ở mức phân bổ tỉnh–kho–hãng.
- Các kỹ thuật ở `04_ANALYSIS_SPEC` mục 5 là hướng mở rộng.
- Không sửa lịch sử vận hành đã sinh khi dữ liệu vĩ mô bị điều chỉnh.
