# 06 — Đặc tả tự động hóa (GitHub Actions + incremental pipeline)

## 1. Vấn đề cốt lõi: runner GitHub Actions không giữ trạng thái

Runner bị xóa sau mỗi lần chạy, nên phải lưu trạng thái (lake raw + generated + _state + exports) ở đâu đó bền vững.

| Phương án | Ưu | Nhược | Chọn |
|---|---|---|---|
| actions/cache | Đơn giản | Bị xóa sau 7 ngày không dùng, giới hạn 10 GB/repo, không đảm bảo | ✗ |
| Artifact | Dễ tải | Hết hạn (mặc định 90 ngày), khó đọc từ Power BI | ✗ |
| Git LFS | Chuẩn cho file lớn | Hạn mức băng thông/dung lượng miễn phí thấp | ✗ |
| **Nhánh mồ côi `data-store`** (force-push 1 commit snapshot) | Bền vững, Power BI đọc trực tiếp qua URL raw, không tăng lịch sử | Ghi đè snapshot → cần bảo vệ bằng cổng DQ trước khi push + backup định kỳ | ✓ |
| Cloud storage (S3/Azure Blob) | Chuẩn doanh nghiệp | Cần tài khoản & secret | Ghi là hướng nâng cấp |

Nhánh `data-store` chứa: `lake/raw/`, `lake/generated/`, `lake/_state/`, `exports/powerbi/`, `reports/pipeline/last_run.json`, `reports/kpis/expected_kpis.csv`.
Mỗi file < 50 MB (GitHub cảnh báo > 50 MB, chặn > 100 MB) → phân vùng theo tháng.

## 2. Workflow `.github/workflows/daily_pipeline.yml`

```yaml
name: daily-pipeline
on:
  schedule:
    - cron: "17 23 * * *"        # 06:17 giờ VN (UTC+7) mỗi ngày; phút lẻ tránh giờ cao điểm :00
  workflow_dispatch:
    inputs: {full_backfill: {type: boolean, default: false}}
permissions:
  contents: write                # push nhánh data-store
  issues: write                  # tạo issue khi lỗi
concurrency: {group: daily-pipeline, cancel-in-progress: false}
jobs:
  run:
    runs-on: ubuntu-latest
    timeout-minutes: 90
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: {python-version: "3.12", cache: "pip"}
      - run: pip install -e .
      - name: Restore lake from data-store
        run: |
          git fetch origin data-store --depth=1 || echo "first run"
          # nếu có: git worktree / checkout nhánh vào ./_store rồi copy vào data/lake, exports/
      - run: python run.py pipeline --trigger github_actions
      - run: python -m pytest -q tests/acceptance/test_phase3_cleaning.py tests/acceptance/test_phase4_marts.py
      - name: Publish snapshot to data-store
        run: |  # tạo orphan commit chứa snapshot mới, force-push lên data-store
          ...
      - uses: actions/upload-artifact@v4
        with: {name: reports, path: reports/, retention-days: 14}
      - name: Alert on failure
        if: ${{ failure() }}
        run: gh issue create --title "Pipeline failed $(date -u +%F)" --body "Run ${{ github.run_id }}" --label pipeline-failure
        env: {GH_TOKEN: "${{ secrets.GITHUB_TOKEN }}"}
```
Workflow `ci.yml`: trên push/PR → `ruff check`, `pytest tests/unit`, sinh 30 ngày dữ liệu nhỏ + `dbt build` trên mẫu (không cần mạng: dùng fixture raw nhỏ trong `tests/fixtures/`).

## 3. Pipeline `python run.py pipeline`

| Bước | Hành vi incremental | Ghi chú |
|---|---|---|
| ingest | Watermark = max(date) từng nguồn; kéo từ `watermark − revision_lookback_days` → upsert theo (entity_id, date), giữ vintage mới nhất | PortWatch phân trang 1000 bản ghi; retry + backoff; không bịa dữ liệu khi nguồn lỗi |
| generate | Từ state_date + 1 tới ops_cutoff_date; compaction tháng đã đóng | Lịch sử vận hành đã sinh **không** sinh lại khi dữ liệu vĩ mô bị điều chỉnh (đóng băng như đời thực) |
| build | `dbt build` (model incremental cho fact lớn: unique_key + merge) | `--full-refresh` khi đổi logic |
| dq | dq_report.json + freshness (cảnh báo nếu nguồn trễ hơn ngưỡng contract) | Freshness lỗi → exit 1 |
| analyze (light) | Chạy lại notebook KPI/forecast nhẹ | `--skip-analyze` khi cần nhanh |
| export | Parquet cho Power BI + `_manifest.json` + `expected_kpis.csv` | |
| log | `reports/pipeline/last_run.json` + bảng `marts.pipeline_run_log` | Ghi cả khi thất bại |

`last_run.json`: `run_id, started_at, finished_at, status, trigger, incremental, ops_cutoff_date, steps[{name, status, seconds, rows, days_generated?}], freshness{source: max_date}`.

## 4. Backfill & khôi phục
- `python run.py ingest --full` + `python run.py generate --start 2022-01-01 --lake data/lake` (cold start) = dựng lại toàn bộ.
- Workflow `workflow_dispatch` với `full_backfill=true`.
- Backup: tuần 1 lần upload snapshot `data-store` thành Release asset (`snapshot-YYYY-WW`), giữ 8 bản.

## 5. Bảo mật
- Không cần secret ngoài `GITHUB_TOKEN` (mọi nguồn đều không cần key).
- `.env` (nếu có) nằm trong `.gitignore`. Không in token ra log.
- Repo public để Power BI Service đọc URL raw không cần xác thực — dữ liệu chỉ gồm số liệu công khai + dữ liệu hư cấu.

## 6. Git: commit theo tác vụ, tag theo cổng, push tự động

| Thiết lập | Giá trị |
|---|---|
| Danh tính commit (repo-local) | `git config user.name "Nam-phuong624"` · `git config user.email "tranphuongnam932004@gmail.com"` |
| Remote | `origin` = `https://github.com/Nam-phuong624/logipulse-vn.git`, nhánh `main` |
| Xác thực | Git Credential Manager (đi kèm Git for Windows) hoặc `gh auth login` — đăng nhập **một lần** khi người dùng push bộ kit; sau đó mọi push tự động. **Không** ghi token vào file trong repo |

**Quy trình trong mỗi phase N**
1. Mỗi tác vụ hoàn thành + unit test liên quan pass → `git add -A` → `git commit -m "<type>(pN): <mô tả>"` với `type ∈ {feat, fix, test, docs, refactor, perf, chore, data}` → `git push origin main`.
2. Gate N chỉ chạy khi: cây làm việc sạch, `user.email` đúng, `origin` đúng, có ≥ 3 commit `(pN)` kể từ tag `gate-(N−1)`, mọi commit trong khoảng đó đúng email.
3. Gate PASS → tự commit `gate(pN): PASSED lock=<fp>` (gồm marker + báo cáo sinh ra) → `git tag -f gate-N` → push nhánh + tag. Lỗi push chỉ là cảnh báo (không chặn phân tích), Claude phải xử lý và push lại.
4. Không force-push `main`, không sửa lịch sử (`rebase`, `--amend`, `reset --hard`), không tạo/xóa tag bằng tay — đã chặn bằng `.claude/settings.json`.

**Truy vết:** `git log --oneline --decorate` cho thấy `gate-0 … gate-10`; `git diff gate-5 gate-6` = toàn bộ thay đổi của Phase 6; `git checkout gate-4` = trạng thái đã qua Phase 4.

GitHub Actions commit vào nhánh `data-store` bằng danh tính bot (`github-actions[bot]`), tách biệt lịch sử code trên `main`.
