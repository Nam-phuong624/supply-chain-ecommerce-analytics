# LogiPulse VN — Từ eo biển tới giỏ hàng

Dự án phân tích dữ liệu end-to-end cho chuỗi cung ứng thương mại điện tử Việt Nam. Dự án nối **dữ liệu vĩ mô thật**
(lượt tàu qua eo biển và cảng từ IMF PortWatch, chỉ số GSCPI của NY Fed, mưa từ Open-Meteo) với **dữ liệu vận hành giả lập**
của *LP Commerce*. LP Commerce là một công ty TMĐT **hư cấu** có 3 kho fulfillment, 34 tỉnh giao hàng và nhập khẩu từ châu Á, Mỹ, châu Âu.

> ⚠️ Mọi số liệu về đơn hàng, khách hàng, tồn kho, chi phí đều là **giả lập** (bộ sinh dữ liệu có seed cố định, kèm lỗi dữ liệu cài sẵn).
> Mọi số liệu về eo biển, cảng, GSCPI, thời tiết là **thật**. Mỗi insight đều ghi rõ nó dựa trên dữ liệu thật hay giả lập.

## 1. Bài toán
Từ cuối năm 2023, khủng hoảng Biển Đỏ khiến tàu đi vòng Mũi Hảo Vọng. Câu hỏi đặt ra:
- Một nhà bán lẻ online tại Việt Nam chịu ảnh hưởng ở đâu, bao nhiêu?
- Hàng nhập châu Âu về chậm bao nhiêu ngày, cước tăng bao nhiêu?
- Hết hàng làm mất bao nhiêu chuyển đổi?
- Giao trễ (do mưa, do vượt cutoff 16:00, do quá tải hãng) làm khách mới bỏ đi ra sao?
- Nên phân bổ tỉnh → kho → hãng, đặt safety stock và chuẩn bị kịch bản thế nào?

Dự án trả lời bằng **suy luận nhân quả** chứ không chỉ dừng ở tương quan:
- Difference-in-differences cho cú sốc Biển Đỏ.
- Regression discontinuity tại mốc cutoff 16:00.
- Ước lượng lại 7 tham số ẩn của bộ sinh dữ liệu. Code phân tích không được đọc cấu hình sinh, nên phải tự ước lượng từ dữ liệu.

## 2. Kiến trúc
```
IMF PortWatch / NY Fed GSCPI / Open-Meteo ──ingest (watermark + revision)──► data/lake/raw (Parquet, theo năm)
Bộ sinh vận hành (day-step, seed cố định, CDC, lỗi cài sẵn) ──────────────► data/lake/generated (Parquet, theo tháng)
                                    │
                         dbt + DuckDB (staging → làm sạch + dq_issue_log → marts sao → tests từ contract)
                                    │
     notebooks (papermill) Phase 5 EDA · Phase 6 nhân quả & khách hàng · Phase 7 dự báo/tối ưu/mô phỏng ► schema analytics + reports/
                                    │
              export Parquet ► Power BI (PBIP: TMDL + PBIR, 12 trang)   ·   GitHub Actions daily-pipeline ► nhánh data-store
```
- **Ngôn ngữ & thư viện:**
  - Python 3.12, DuckDB 2.0, dbt-core 1.12 + dbt-duckdb.
  - pandas, statsmodels, scikit-learn, LightGBM, SHAP, lifelines, ruptures, pm4py.
  - SciPy (HiGHS LP, BG/NBD tự cài), papermill.
- **Cấu trúc thư mục:**
  - `src/logipulse/`: `ingest/`, `generator/`, `dq/`, `analysis/`, `export/`, `pipeline.py`.
  - `dbt/`: models staging / intermediate / marts.
  - `analysis/notebooks/`: notebook nguồn, được sinh từ `analysis/make_notebooks_0N.py`.
  - `reports/`: notebook đã thực thi, hình, JSON kết quả.
- **Hợp đồng dữ liệu:** `contracts/*.yml` là nguồn sự thật về schema. dbt tests và `docs/DATA_DICTIONARY.md` đều được sinh từ đây.
- **Cổng chất lượng:** `python run.py gate N` cho từng phase 0–10. Tiêu chí nghiệm thu bị khóa bằng fingerprint.

## 3. Dữ liệu
| Nguồn | Loại | Nội dung |
|---|---|---|
| IMF PortWatch (ArcGIS) | **thật** | Lượt tàu/ngày qua 9 eo biển (Bab el-Mandeb, Suez, Mũi Hảo Vọng, Malacca…) và 4 cảng Việt Nam, từ 2019 |
| NY Fed GSCPI | **thật** | Chỉ số áp lực chuỗi cung ứng toàn cầu, theo tháng |
| Open-Meteo | **thật** | Mưa/nhiệt độ theo ngày cho 34 tỉnh |
| Bộ sinh LP Commerce | **giả lập** | 2022-01-01 → `ops_cutoff_date` (2026-12-04): 539 nghìn đơn, 501 nghìn kiện, 211 nghìn khách (195 nghìn đã mua), 420 SKU, 32 nghìn lô nhập khẩu (21 nghìn đường biển), phễu phiên truy cập, đánh giá, trả hàng, tồn kho ngày |

Bộ sinh **phản ứng với dữ liệu thật**:
- Chế độ đi vòng được kích hoạt theo lượt tàu Bab el-Mandeb.
- Cước biển phụ thuộc GSCPI.
- Mưa thật làm chậm giao hàng.

Bộ sinh cài sẵn 10 loại lỗi dữ liệu, gồm trùng bản ghi, sai múi giờ, sự kiện sai thứ tự, tên tỉnh cũ (trước sáp nhập 2025), lẫn đơn vị tiền tệ… Tầng staging phát hiện các lỗi này với precision/recall ≈ 1.0 và ghi vào `marts.dq_issue_log`.
Chi tiết schema: `docs/DATA_DICTIONARY.md`.

## 4. Cách chạy (Windows, PowerShell)
```powershell
py -3.12 -m venv .venv; .venv\Scripts\pip install -e ".[dev]"
.venv\Scripts\python.exe run.py ingest --source all          # dữ liệu thật (incremental)
.venv\Scripts\python.exe run.py generate --start 2022-01-01  # backfill giả lập (~9 phút)
.venv\Scripts\python.exe run.py build --stage all            # dbt build (~30 giây, 299 node)
.venv\Scripts\python.exe run.py dq
.venv\Scripts\python.exe run.py analyze --phase 5            # rồi 6, 7
.venv\Scripts\python.exe run.py export                       # Parquet cho Power BI
.venv\Scripts\python.exe run.py pipeline                     # tất cả các bước, incremental (~45 giây khi không có ngày mới)
.venv\Scripts\python.exe run.py docs                         # dbt docs + DATA_DICTIONARY
.venv\Scripts\python.exe run.py gate status                  # trạng thái cổng nghiệm thu
```
- **Power BI:** xem `powerbi/README_POWERBI.md`. Mở `powerbi/LogiPulse.pbip`, đặt parameter `DataRoot`, rồi Refresh.
- **Tự động hóa:** xem `docs/AUTOMATION.md`, gồm GitHub Actions chạy hằng ngày, trạng thái lưu ở nhánh `data-store`.

## 5. Kết quả chính
Kỹ thuật đã dùng:
- **Nhân quả:**
  - Phát hiện điểm gãy (PELT + STL).
  - **Difference-in-differences** + event study + placebo.
  - **Regression discontinuity** (local linear, kiểm định mật độ McCrary, placebo cutoff).
  - Negative Binomial GLM cho chiến dịch.
  - Modified Poisson / Cox PH.
- **Khách hàng:**
  - **Cohort** retention.
  - **Churn** (Kaplan-Meier, Cox, LightGBM với chia dữ liệu theo thời gian).
  - CLV BG/NBD + Gamma-Gamma.
  - **Funnel** (Mantel-Haenszel cho tác động hết hàng, logit phí ship).
  - Phân khúc K-means.
- **Vận hành:**
  - Dự báo **hierarchical** (Poisson GLM + hòa hợp OLS, khoảng P10–P90).
  - ABC-XYZ + safety stock + **Monte Carlo** chính sách tồn kho.
  - **Linear programming** phân bổ tỉnh → kho → hãng.
  - Monte Carlo 2.000 lần cho 4 kịch bản gián đoạn.
  - **Process mining** (pm4py, variants, nút thắt).
  - **Cost-to-serve** + driver tree.
  - Mô hình rủi ro trễ LightGBM + SHAP.

Một số con số (chi tiết và khuyến nghị ở `docs/INSIGHTS.md`):

| Phát hiện | Số liệu | Dữ liệu |
|---|---|---|
| Lượt tàu qua Bab el-Mandeb từ 01/2024 | −55% so với trung vị 52 tuần trước; Mũi Hảo Vọng +81% | thật |
| Transit lane châu Âu khi Biển Đỏ gián đoạn (DiD) | +12,1 ngày (CI95 11,8–12,5) | giả lập + thật |
| Độ nhạy cước biển theo GSCPI | +17,9% cước/TEU mỗi +1 điểm GSCPI | giả lập + thật |
| Mưa ngày giao | +4,95 giờ last-mile mỗi 10 mm | giả lập + thật |
| Đơn đầu giao trễ → mua lại trong 180 ngày | ×0,769 (CI95 0,755–0,783) | giả lập |
| Xem SKU hết hàng → thêm giỏ | −55,5% | giả lập |
| Vượt cutoff 16:00 (RDD) | ngày cam kết giao +1,03 ngày; mật độ liên tục (p=0,22) | giả lập |
| Dự báo đơn 28 ngày | WAPE 16,8% so với 30,8% của seasonal naive; coverage P10–P90 79% | giả lập |
| LP phân bổ | −15,5% chi phí kỳ vọng/ngày, OTD không giảm | giả lập |

7/7 tham số ẩn của bộ sinh được ước lượng lại nằm trong dung sai (`reports/phase6/param_recovery.json`).

## 6. Kiểm thử
- **Unit test:** `pytest tests/unit` gồm 171 test, chạy offline trên fixture tổng hợp nhỏ. Các test kiểm tra:
  - Generator tất định, incremental = backfill, chạy lại idempotent.
  - Bảo toàn tồn kho.
  - Manifest lỗi khớp dữ liệu.
  - Các bộ ước lượng (RDD, DiD, BG/NBD, LP…) khôi phục được tham số biết trước.
  - Bộ sinh PBIP tham chiếu đúng cột/measure.
- **dbt tests:** 279 test cho staging và marts (phần marts sinh từ `contracts/marts_contract.yml`: unique, not_null, relationships, accepted_values, range), thêm đẳng thức chi phí và đối soát GMV.
- **Nghiệm thu:** `tests/acceptance/test_phase*.py` (khóa), chạy qua `python run.py gate N`. Mỗi cổng PASS sẽ commit `gate(pN)` và gắn tag `gate-N`.
- **CI:** `.github/workflows/ci.yml` chạy ruff + unit test trên mỗi lần push.

## 7. Giới hạn & hướng mở rộng
- **Dữ liệu vận hành là giả lập.** Các hiệu ứng nhân quả "khôi phục" được là tham số do bộ sinh đặt ra. Kết quả chứng minh **phương pháp** đúng, không chứng minh hành vi thị trường thật.
- **Dữ liệu vĩ mô có độ trễ:**
  - PortWatch trễ khoảng 1–2 tuần.
  - GSCPI ra theo tháng (dùng giá trị as-of từ ngày 6 tháng sau).
  - Vì vậy `ops_cutoff_date` chậm hơn hôm nay vài ngày.
- **LP phân bổ** giả định kho được chọn luôn có hàng, nên phần tiết kiệm từ việc bỏ xuất kho chéo là cận trên.
- **Kịch bản Monte Carlo** dùng độ không chắc của tham số ước lượng ở Phase 6. Kịch bản đóng tuyến 3/6 tháng giả định safety stock hiện tại hấp thụ một phần trễ.
- **Mô hình churn:** chỉ hơn baseline recency khoảng 0,035 AUC. Lý do là tần suất mua trong dữ liệu không phụ thuộc thuộc tính khách, nên recency gần như là thống kê đủ.
- **Power BI:** PBIP được sinh bằng code. Visual AI (Key Influencers, Decomposition Tree) có thể cần kéo lại field trong Desktop (xem README_POWERBI).
- **Hướng mở rộng (ngoài phạm vi):**
  - Interrupted time series, mediation analysis, Bayes phân cấp cho hãng × tỉnh.
  - Croston/TSB, VAR.
  - Độ co giãn giá & ngưỡng freeship, market basket (FP-growth).
  - Bài toán vị trí kho p-median, AHP/TOPSIS nhà cung cấp, queueing kho ngày chiến dịch.
  - Lưu trữ trên cloud (S3/Azure Blob) thay cho nhánh data-store.
