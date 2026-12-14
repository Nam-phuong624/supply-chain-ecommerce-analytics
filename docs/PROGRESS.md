# PROGRESS — LogiPulse VN

Cập nhật file này sau mỗi phase. `DONE` ghi nhận hạng mục đã triển khai. `PASSED YYYY-MM-DD` ghi nhận nghiệm thu chính thức qua gate.

| Phase | Trạng thái | Ghi chú |
|---|---|---|
| Phase 0 — Môi trường & khung | PASSED 2026-12-14 | venv py3.12, DuckDB 2.0.1, dbt 1.12; PASS lại với lock `3efeee55078a`; 85 unit test |
| Phase 1 — Ingest dữ liệu thật | PASSED 2026-12-14 | 4 nguồn thật, incremental watermark + revision lookback, vintage GSCPI |
| Phase 2 — Bộ sinh vận hành | PASSED 2026-12-14 | 2022-01-01→2026-12-04: 539k đơn, 501k kiện, 32k lô nhập; incremental = backfill |
| Phase 3 — Staging & làm sạch | PASSED 2026-12-14 | 10 loại lỗi cài sẵn được phát hiện, ghi `dq_issue_log` |
| Phase 4 — Star schema | PASSED 2026-12-14 | dbt build 299 node PASS (~30 giây) |
| Phase 5 — EDA & KPI | PASSED 2026-12-14 | nghiệm thu chạy tay 20/20 |
| Phase 6 — Nhân quả & vòng đời khách hàng | PASSED 2026-12-14 | 7/7 tham số khôi phục trong dung sai; DiD +12,1 ngày; RR 0,769 |
| Phase 7 — Dự báo, tối ưu, mô phỏng, process mining | PASSED 2026-12-14 | WAPE 16,8% so với 30,8%; LP −15,5% chi phí; delay AUC 0,832 |
| Phase 8 — Power BI | PASSED 2026-12-14 | PBIP 12 trang, 86 visual, 76 measure; export 36 bảng |
| Phase 9 — Tự động hóa | PASSED 2026-12-14 | pipeline incremental 43 giây; daily_pipeline.yml + ci.yml; 61 unit test |
| Phase 10 — Đóng gói | PASSED 2026-12-14 | README, 12 insight, DATA_DICTIONARY, 14 ADR, dbt docs |

## Nhật ký

### Phase 0 — kế hoạch
- [x] venv Python 3.12 + `pip install -e ".[dev]"` (DuckDB 2.0.1, dbt-core 1.12, dbt-duckdb 1.11)
- [x] `src/logipulse/config.py` (đường dẫn, YAML/CSV, logging) + unit test
- [x] `src/logipulse/commands.py` điều phối subcommand (import lười) + unit test CLI
- [x] Khung dbt (`dbt/dbt_project.yml`, `dbt/profiles.yml`, macro schema)
- [x] Git: repo-local identity + credential helper `gh auth git-credential` (không lưu token)

### Trạng thái gate (2026-12-14)
- B-002 đã gỡ: lock mới `3efeee55078a`. Gate 0–10 PASSED (tag `gate-0`…`gate-10`).
- Trước mỗi gate làm thêm ≥ 3 tác vụ `(pN)`. Các lỗi đã sửa đáng chú ý: cold start xóa lịch sử (ADR-014), ghi dở làm hỏng state,
  daily-pipeline cold start khi fetch `data-store` lỗi, LP vô nghiệm trả phân bổ 0, kết quả phân tích không tái lập (ADR-015).
- Sự cố khi sửa: commit `f6c84c0` chứa `generator/writer.py` rỗng do script sửa file lỗi; `b138311` khôi phục ngay sau đó.
- Còn lại: xác nhận thủ công Power BI (`gate 8 --confirm-manual`) do chủ repo làm.

## Kiểm tra Power BI trên Desktop 2.144 (2026-12-14)
Mở, Refresh và xem 11/12 trang; sửa các lỗi ở ADR-016. GATE 8 PASSED (phần tự động), 170 unit test. Còn chờ người dùng: xem bản đồ, rồi `gate 8 --confirm-manual`.
