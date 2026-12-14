# PROGRESS — LogiPulse VN

Cập nhật file này sau mỗi phase. `DONE` ghi nhận hạng mục đã triển khai. `PASSED YYYY-MM-DD` ghi nhận nghiệm thu chính thức qua gate.

| Phase | Trạng thái | Ghi chú |
|---|---|---|
| Phase 0 — Môi trường & khung | PASSED 2026-12-14 | venv py3.12, DuckDB 2.0.1, dbt 1.12; 4 commit tác vụ; xóa 4 test v1 sót (B-001) |
| Phase 1 — Ingest dữ liệu thật | DONE 2026-12-14 — gate FAILED (B-002) | 4 nguồn thật, incremental watermark + revision lookback, vintage GSCPI |
| Phase 2 — Bộ sinh vận hành | DONE 2026-12-14 — chờ gate | 2022-01-01→2026-12-04: 539k đơn, 501k kiện, 32k lô nhập; incremental = backfill |
| Phase 3 — Staging & làm sạch | DONE 2026-12-14 — chờ gate | 10 loại lỗi cài sẵn được phát hiện, ghi `dq_issue_log` |
| Phase 4 — Star schema | DONE 2026-12-14 — chờ gate | dbt build 299 node PASS (~30 giây) |
| Phase 5 — EDA & KPI | DONE 2026-12-14 — chờ gate | nghiệm thu chạy tay 20/20 |
| Phase 6 — Nhân quả & vòng đời khách hàng | DONE 2026-12-14 — chờ gate | 7/7 tham số khôi phục trong dung sai; DiD +12,1 ngày; RR 0,769 |
| Phase 7 — Dự báo, tối ưu, mô phỏng, process mining | DONE 2026-12-14 — chờ gate | WAPE 16,8% so với 30,8%; LP −15,5% chi phí; delay AUC 0,832 |
| Phase 8 — Power BI | DONE 2026-12-14 — chờ gate + xác nhận thủ công | PBIP 12 trang, 86 visual, 76 measure; export 36 bảng |
| Phase 9 — Tự động hóa | DONE 2026-12-14 — chờ gate | pipeline incremental 43 giây; daily_pipeline.yml + ci.yml; 61 unit test |
| Phase 10 — Đóng gói | DONE 2026-12-14 — chờ gate | README, 12 insight, DATA_DICTIONARY, 14 ADR, dbt docs |

## Nhật ký

### Phase 0 — kế hoạch
- [x] venv Python 3.12 + `pip install -e ".[dev]"` (DuckDB 2.0.1, dbt-core 1.12, dbt-duckdb 1.11)
- [x] `src/logipulse/config.py` (đường dẫn, YAML/CSV, logging) + unit test
- [x] `src/logipulse/commands.py` điều phối subcommand (import lười) + unit test CLI
- [x] Khung dbt (`dbt/dbt_project.yml`, `dbt/profiles.yml`, macro schema)
- [x] Git: repo-local identity + credential helper `gh auth git-credential` (không lưu token)

### Trạng thái gate (2026-12-14)
- Phase 1–10 đã có bản triển khai. Nhật ký phiên trước ghi nhận các lần chạy pytest trực tiếp: P5 20/20, P6 19/19, P7 16/16, P8 80/80, P9 7/7.
- Kiểm tra lại bằng `gate status`: chỉ Phase 0 có marker PASS với lock cũ `b9ec4f842766`. `gate 1` dừng trước khi chạy pytest vì fingerprint hiện tại là `1e2dec0a6401` (B-002). Gate 2–10 và xác nhận Power BI còn chờ.
- Sau khi chủ repo hoàn tất cập nhật bộ kit và cây làm việc sạch, kiểm tra lại `gate status`. Với fingerprint mới, gate 0 cần PASS lại trước gate 1. Kiểm tra số commit tác vụ từ mốc Git tương ứng trước mỗi gate, thực hiện các tác vụ có nội dung nếu còn thiếu và chỉ cập nhật `PASSED <ngày>` khi gate xác nhận.
