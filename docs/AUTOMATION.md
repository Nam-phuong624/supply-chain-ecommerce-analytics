# Tự động hóa LogiPulse VN

## 1. Tổng quan
`python run.py pipeline` chạy lần lượt các bước:
1. `ingest`
2. `generate`
3. `build`
4. `dq`
5. `analyze` (bản nhẹ)
6. `export`
7. ghi nhật ký

Mã nguồn ở `src/logipulse/pipeline.py`.

- **Bước lỗi:** pipeline dừng, các bước sau được đánh dấu `skipped`, exit code 1.
- **Nhật ký luôn được ghi, kể cả khi thất bại:**
  - `reports/pipeline/last_run.json`, gồm `run_id, started_at, finished_at, status, trigger, incremental, ops_cutoff_date, steps[{name, status, seconds, rows, days_generated}], freshness`.
  - Một dòng parquet trong `data/lake/_meta/pipeline_run_log/`. Dbt đọc dòng này vào bảng `marts.pipeline_run_log`, và bảng được build lại ngay khi pipeline thành công.

| Bước | Hành vi incremental |
|---|---|
| ingest | **Watermark** = `max(date)` của từng nguồn trong `data/lake/raw/<nguồn>`. Pipeline kéo lại từ `watermark − revision_lookback_days` (`config/sources.yaml`) để nhận các bản **revision** của PortWatch/Open-Meteo, rồi upsert theo `(entity_id, date)` và giữ vintage mới nhất. GSCPI tải lại toàn chuỗi, mỗi lần lưu một vintage. Nguồn lỗi thì retry + backoff; vẫn lỗi thì bước thất bại. **Không bịa dữ liệu thay thế.** |
| generate | Sinh tiếp từ `state.last_date + 1` tới `ops_cutoff_date` (min ngày dữ liệu vĩ mô đầy đủ). Lịch sử vận hành đã sinh **được đóng băng**: vĩ mô có revision cũng không sinh lại quá khứ. Tháng đã đóng được compaction thành `part-compacted.parquet`. |
| build | `dbt build` toàn bộ staging + marts + test (~30 giây trên máy dev). `--full-refresh` khi đổi logic. |
| dq | `reports/dq/dq_report.json`: lỗi theo loại/hành động, số dòng cách ly, **freshness** theo ngưỡng contract. Nguồn quá hạn thì bước thất bại. |
| analyze (light) | Tính lại KPI chuẩn `reports/kpis/expected_kpis.csv`. Notebook nặng (Phase 5–7) chạy riêng bằng `run.py analyze --phase N`. |
| export | `exports/powerbi/*.parquet` + `_manifest.json` (36 bảng) cho Power BI. |

## 2. Idempotency & khôi phục
- **Idempotent:**
  - Chạy lại pipeline khi không có ngày mới thì `days_generated = 0`.
  - Ingest upsert theo khóa nên không nhân bản dòng.
  - Generator sinh lại một khoảng ngày sẽ xóa các dòng có `_batch_date ≥ start` và khôi phục snapshot state ngày `start − 1`. Unit test `test_incremental_equals_backfill_and_rerun_idempotent` chứng minh chạy incremental = backfill một lần.
- **Tất định:** RNG theo (ngày, luồng) với seed cố định, chọn lỗi cài sẵn bằng hash blake2b của khóa bản ghi.
- **Backfill toàn bộ:**
  - Local: `python run.py ingest --full` rồi `python run.py generate --start 2022-01-01` (cold start, ≈ 9 phút cho 1.799 ngày).
  - Trên GitHub: chạy workflow `daily-pipeline` bằng `workflow_dispatch` với `full_backfill=true`.

## 3. GitHub Actions
- `.github/workflows/ci.yml`: khi push/PR thì chạy `ruff check` và `pytest tests/unit`. Test hoàn toàn offline, dùng fixture nhỏ tổng hợp.
- `.github/workflows/daily_pipeline.yml`:
  - **Lịch cron:** `17 23 * * *` (06:17 giờ Việt Nam).
  - **Thiết lập:** `workflow_dispatch` (tùy chọn `full_backfill`), `concurrency` chống chạy chồng, `permissions: contents: write, issues: write`, cache pip của `setup-python`.
  - **Các bước chạy:**
    1. Khôi phục lake từ nhánh **data-store** (`python -m logipulse.io.datastore`). Chỉ cold start khi remote xác nhận chưa có nhánh; lỗi mạng hoặc snapshot thiếu `lake/` làm job thất bại để không publish đè lên snapshot đang có.
    2. `python run.py pipeline --trigger github_actions`.
    3. Cổng DQ (acceptance Phase 3–4) trước khi publish.
    4. Đẩy snapshot mới lên data-store.
    5. Upload artifact `reports/`.
  - **Khi thất bại:** bước `if: failure()` tạo issue nhãn `pipeline-failure`.

### Vì sao lưu trạng thái ở nhánh `data-store`
Runner GitHub bị xóa sau mỗi lần chạy, nên trạng thái phải lưu ở nơi bền vững. Các lựa chọn khác đều có nhược điểm:
- `actions/cache` bị xóa sau 7 ngày không dùng.
- Artifact hết hạn.
- Git LFS có hạn mức thấp.

Vì vậy dự án dùng **nhánh mồ côi `data-store`**. Mỗi lần chạy, bot force-push đúng một commit snapshot, nên lịch sử không phình ra. Snapshot gồm:
- `lake/` (raw + generated + `_state` + `_meta`)
- `exports/powerbi/`
- `reports/pipeline/last_run.json`
- `reports/kpis/expected_kpis.csv`

Workflow chặn file > 50 MB; dữ liệu đã được phân vùng theo tháng. Thứ Hai hằng tuần, snapshot được backup thành Release asset `snapshot-YYYY-WW`, giữ 8 bản. Nhánh `main` chỉ chứa code, và chỉ do người/Claude commit.

## 4. Secret & bảo mật
- Không cần **secret** nào ngoài `GITHUB_TOKEN` mặc định, vì mọi nguồn (PortWatch ArcGIS, NY Fed GSCPI, Open-Meteo) đều công khai và không cần key.
- Không ghi token vào file và không in token ra log.
- `.env` (nếu có) nằm trong `.gitignore`.
- Mạng chỉ gọi các domain trong `config/sources.yaml`.
- Repo public để **Power BI** Service đọc URL raw mà không cần xác thực. Dữ liệu chỉ gồm số liệu công khai và dữ liệu vận hành hư cấu.

## 5. Power BI
Đặt parameter `DataRoot` = `https://raw.githubusercontent.com/<user>/logipulse-vn/data-store/exports/powerbi/`, rồi bật scheduled refresh sau 06:17 + thời gian chạy (khoảng 07:30 giờ Việt Nam). Chi tiết ở `powerbi/README_POWERBI.md`.

## 6. Việc người dùng cần làm một lần
1. Vào GitHub: *Settings → Actions → General → Workflow permissions*, chọn **Read and write permissions**.
2. Vào *Actions → daily-pipeline → Run workflow*, đặt `full_backfill = true` để tạo nhánh data-store lần đầu.
3. Từ đó cron tự chạy incremental mỗi ngày. Khi lỗi, GitHub tạo issue tự động.
