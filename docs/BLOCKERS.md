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

## B-002 (2026-12-14): `config/reference/portwatch_id_map.csv` (bắt buộc ở Phase 1) bị tính vào fingerprint khóa

**Triệu chứng:** `python run.py gate 1` → `LOCK VIOLATION: fingerprint=3efeee55078a != expected=b9ec4f842766`.

**Nguyên nhân:** `gates/locked_files.txt` khóa `config/reference/*.csv`; `gate_runner._locked_files()` không có ngoại lệ,
nên file `portwatch_id_map.csv` do Phase 1 tạo (test `test_portwatch_id_map_exists_and_complete` **bắt buộc** file tồn tại
đúng đường dẫn này; CLAUDE.md mục 3 ghi rõ file này *không* khóa) làm đổi fingerprint.
Bỏ riêng file đó khỏi phép tính → `b9ec4f842766`; có file → `3efeee55078a`.

**Hệ quả:** với bộ kit hiện tại, không thể vừa qua test Phase 1 vừa giữ `lock=b9ec4f842766` → điều kiện `/goal` không thể đạt
nếu không sửa kit. Không có cách hợp lệ nào khác (mọi cách "giấu" file khỏi phép tính khóa đều là lách kiểm tra).

**Đề xuất (người dùng quyết định):** trong `gates/locked_files.txt` thay dòng `config/reference/*.csv` bằng danh sách
16 file tham chiếu gốc (không gồm `portwatch_id_map.csv`), rồi người dùng `python run.py gate relock`, commit,
`git tag -f kit-v1`, `git push -f origin kit-v1`, và cập nhật fingerprint mới trong lệnh `/goal`.

### Kiểm tra lại ngày 2026-12-14

```text
GATE 1 FAILED | LOCK VIOLATION: fingerprint=1e2dec0a6401 != expected=b9ec4f842766. File khóa đã bị sửa.
```

Cây làm việc đã có thay đổi tại `gates/locked_files.txt` liệt kê 16 CSV gốc và loại `portwatch_id_map.csv` khỏi danh sách khóa. Thay đổi này chưa được commit. `gates/LOCK` vẫn là `b9ec4f842766`. Tag `kit-v1` tại máy và trên `origin` cùng trỏ tới `8d307ac`, nơi danh sách khóa vẫn dùng `config/reference/*.csv`. Git đồng thời ghi nhận `CLAUDE.md` đã bị xóa và `AGENTS.md` là file mới chưa được theo dõi.

Chủ repo cần hoàn tất cập nhật bộ kit để fingerprint trong `gates/LOCK` và file khóa tại `kit-v1` khớp với cây làm việc. Gate 1 yêu cầu marker Phase 0 mang fingerprint mới. Gate 0 đếm tối thiểu ba commit tác vụ `(p0)` kể từ `kit-v1`. Các gate sau đếm tối thiểu ba commit `(pN)` kể từ `gate-(N-1)`, nên commit triển khai đã nằm trong lịch sử tag trước đó sẽ không được tính.

**Giải quyết (2026-12-14):** chủ repo giữ `CLAUDE.md`, giữ nguyên danh sách khóa gốc (`config/reference/*.csv`) và tự cập nhật fingerprint khóa sang `3efeee55078a` (commit `ab88521`). Tag `kit-v1` không cần di chuyển vì mọi file khóa đã khớp. `gate status` báo `lock: OK (3efeee55078a)`. Điều kiện `/goal` dùng fingerprint mới. Về số commit tác vụ, chủ repo chọn làm thêm tác vụ thật cho từng phase trước khi chạy gate, không chỉnh quy tắc đếm của bộ kit.
