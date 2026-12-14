# PROGRESS — LogiPulse VN

Claude Code cập nhật file này sau mỗi phase. Trạng thái: `TODO` / `IN PROGRESS` / `PASSED YYYY-MM-DD`.

| Phase | Trạng thái | Ghi chú |
|---|---|---|
| Phase 0 — Môi trường & khung | PASSED 2026-12-14 | venv py3.12, DuckDB 2.0.1, dbt 1.12; 4 commit tác vụ; xóa 4 test v1 sót (B-001) |
| Phase 1 — Ingest dữ liệu thật | TODO |  |
| Phase 2 — Bộ sinh vận hành | TODO |  |
| Phase 3 — Staging & làm sạch | TODO |  |
| Phase 4 — Star schema | TODO |  |
| Phase 5 — EDA & KPI | TODO |  |
| Phase 6 — Nhân quả & vòng đời khách hàng | TODO |  |
| Phase 7 — Dự báo, tối ưu, mô phỏng, process mining | TODO |  |
| Phase 8 — Power BI | TODO | Cần xác nhận thủ công |
| Phase 9 — Tự động hóa | TODO |  |
| Phase 10 — Đóng gói | TODO |  |

## Nhật ký

### Phase 0 — kế hoạch
- [x] venv Python 3.12 + `pip install -e ".[dev]"` (DuckDB 2.0.1, dbt-core 1.12, dbt-duckdb 1.11)
- [x] `src/logipulse/config.py` (đường dẫn, YAML/CSV, logging) + unit test
- [x] `src/logipulse/commands.py` điều phối subcommand (import lười) + unit test CLI
- [x] Khung dbt (`dbt/dbt_project.yml`, `dbt/profiles.yml`, macro schema)
- [x] Git: repo-local identity + credential helper `gh auth git-credential` (không lưu token)
