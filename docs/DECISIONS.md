# DECISIONS — Nhật ký quyết định thiết kế (ADR)

Mỗi quyết định là một mục `## ADR-XXX: <tiêu đề>` gồm: **Bối cảnh**, **Quyết định**, **Phương án đã cân nhắc**, **Hệ quả**.

## ADR-000: Khóa tiêu chí nghiệm thu bằng fingerprint
**Bối cảnh:** Agent tự triển khai và tự kiểm thử có rủi ro nới lỏng test.
**Quyết định:** Kiểm thử nghiệm thu, contract và cấu hình sự thật được khóa (gates/LOCK + git tag kit-v1).
**Hệ quả:** Muốn đổi tiêu chí phải do con người chủ động mở khóa và tạo fingerprint mới.

## ADR-001: Điều phối bằng `run.py` + `commands.py` import lười
**Bối cảnh:** Windows không có `make`; `run.py --help` phải nhanh và hợp đồng CLI cố định.
**Quyết định:** mỗi subcommand ánh xạ tới `module:function` trong `commands._IMPL`, import khi gọi; module chưa có → exit 3.
**Phương án đã cân nhắc:** Typer/Click (đổi hợp đồng CLI), Makefile (không chạy trên Windows).
**Hệ quả:** thêm subcommand mới chỉ cần thêm module; test unit kiểm tra mọi subcommand có hàm.

## ADR-002: Xác thực push qua credential helper `gh auth git-credential` (repo-local)
**Bối cảnh:** Git Credential Manager không có thông tin đăng nhập và bị tắt tương tác; `gh` CLI đã đăng nhập.
**Quyết định:** `git config --local credential.https://github.com.helper '!gh auth git-credential'` (reset helper hệ thống cho github.com).
**Phương án đã cân nhắc:** `gh auth setup-git` (sửa cấu hình global — tránh), lưu token vào remote URL (cấm).
**Hệ quả:** push tự động, không token nào nằm trong repo; người dùng có thể gỡ bằng `git config --local --unset-all credential.https://github.com.helper`.

## ADR-003: Đổi endpoint PortWatch cảng sang `Daily_Ports_Data`; GSCPI đọc bằng xlrd
**Bối cảnh:** `Daily_Trade_Data` trong `config/sources.yaml` trả lỗi ArcGIS 499 (không tồn tại). File GSCPI `.xlsx` thực chất là `.xls`.
**Quyết định:** dùng `Daily_Ports_Data` (cùng schema: portcalls*, import*, export*); thêm `xlrd>=2.0.1`.
**Phương án đã cân nhắc:** `Daily_Trade_Data_WLD/REG` (dữ liệu tổng hợp theo quốc gia/vùng, không theo cảng) — loại.
**Hệ quả:** contract raw giữ nguyên; endpoint và mapping ghi ở `docs/SOURCE_NOTES.md`.

## ADR-004: Lake raw phân vùng theo năm, upsert ghi lại phân vùng bị ảnh hưởng
**Bối cảnh:** nguồn bị điều chỉnh (revision) và cần incremental rẻ.
**Quyết định:** `raw/<source>/year=YYYY/part-0.parquet`; mỗi lần ingest kéo `watermark − lookback` rồi upsert theo `(entity_id, date)` giữ `_ingested_at` mới nhất; GSCPI tải lại toàn bộ + lưu vintage.
**Phương án đã cân nhắc:** append file mới mỗi lần (phải dedupe khi đọc, dễ trùng khóa); Delta/Iceberg (quá nặng).
**Hệ quả:** khóa luôn duy nhất trên đĩa; lần chạy hằng ngày chỉ viết lại phân vùng năm hiện tại.
