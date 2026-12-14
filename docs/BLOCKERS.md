# BLOCKERS

## B-001 (2026-12-14): LOCK VIOLATION ngay từ bộ kit — 4 file test cũ của kit v1 còn sót

**Triệu chứng:** `python run.py gate 0` → `GATE 0 FAILED | LOCK VIOLATION: fingerprint=507ab96c58eb != expected=b9ec4f842766`
dù `git status` sạch và không file khóa nào khác so với tag `kit-v1`.

**Bằng chứng:** tính lại fingerprint theo đúng thuật toán `gates/gate_runner.py::lock_fingerprint` trên các tập con
của `_locked_files()`: bỏ đúng 4 file dưới đây cho ra **`b9ec4f842766`** (khớp `gates/LOCK` và điều kiện `/goal`):

- `tests/acceptance/test_phase6_analysis.py`
- `tests/acceptance/test_phase7_powerbi.py`
- `tests/acceptance/test_phase8_automation.py`
- `tests/acceptance/test_phase9_docs.py`

Các file này không được tham chiếu trong `gates/gates.yaml` (phase 6–10 dùng `test_phase6_causal_customer.py`,
`test_phase7_advanced.py`, `test_phase8_powerbi.py`, `test_phase9_automation.py`, `test_phase10_docs.py`) — là phần sót lại
của kit v1 (đánh số phase cũ). HUONG_DAN.md cũng nói bộ kit có 11 bộ kiểm thử, nhưng thư mục có 15 file.

**Đề xuất:** người dùng xóa 4 file trên (commit `chore(kit): remove stale v1 acceptance tests`). Sau khi xóa,
fingerprint = `b9ec4f842766`, `verify_lock` đạt (so sánh `git diff kit-v1` chỉ áp cho file khóa còn tồn tại).
Không cần relock, không cần di chuyển tag `kit-v1`.

**Giải quyết (2026-12-14):** người dùng cho phép xóa 4 file trên (trả lời trong phiên /goal). Đã `git rm` đúng 4 file,
không relock, không đụng tag `kit-v1`.
