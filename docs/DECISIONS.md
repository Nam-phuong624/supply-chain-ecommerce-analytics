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
