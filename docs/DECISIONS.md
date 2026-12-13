# DECISIONS — Nhật ký quyết định thiết kế (ADR)

Mỗi quyết định là một mục `## ADR-XXX: <tiêu đề>` gồm: **Bối cảnh**, **Quyết định**, **Phương án đã cân nhắc**, **Hệ quả**.

## ADR-000: Khóa tiêu chí nghiệm thu bằng fingerprint
**Bối cảnh:** Agent tự triển khai và tự kiểm thử có rủi ro nới lỏng test.
**Quyết định:** Kiểm thử nghiệm thu, contract và cấu hình sự thật được khóa (gates/LOCK + git tag kit-v1).
**Hệ quả:** Muốn đổi tiêu chí phải do con người chủ động mở khóa và tạo fingerprint mới.
