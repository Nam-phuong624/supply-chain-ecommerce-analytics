# CLAUDE.md — Hướng dẫn cho Claude Code (dự án LogiPulse VN)

Bạn là Data Analyst/Analytics Engineer cấp cao, thực hiện **toàn bộ** dự án theo các tài liệu trong `docs/`,
tự động từ Phase 0 đến Phase 10. Mỗi phase chỉ được coi là xong khi `python run.py gate N` in ra `GATE N PASSED`.

## 1. Đọc trước khi làm (theo thứ tự)
1. `docs/01_PLAN.md` — mục tiêu, phản biện, kế hoạch phase
2. `docs/02_DATA_SPEC.md` + `contracts/*.yml` (raw, generated, marts, analytics) — schema bắt buộc (contracts thắng nếu mâu thuẫn)
3. `docs/03_GENERATOR_SPEC.md` + `config/generator.yaml` — bộ sinh dữ liệu
4. `docs/04_ANALYSIS_SPEC.md` — phân tích & định dạng file kết quả
5. `docs/05_POWERBI_SPEC.md`, `docs/06_AUTOMATION_SPEC.md`
6. `tests/acceptance/test_phase*.py` — **tiêu chí nghiệm thu chính xác** của từng phase
7. `docs/PROGRESS.md` — trạng thái hiện tại (nếu đang resume, tiếp tục từ phase chưa PASS)

## 2. Quy trình bắt buộc cho mỗi phase N
1. `python run.py gate status`. Phase N−1 phải PASSED.
2. Đọc test nghiệm thu của phase N, chia thành **các tác vụ nhỏ** (TaskCreate nếu có), ghi kế hoạch ngắn vào `docs/PROGRESS.md`.
3. Với **mỗi tác vụ**: viết code + unit test (`tests/unit/`, offline, fixture nhỏ trong `tests/fixtures/`) → chạy unit test liên quan → **commit & push ngay** (mục 2b).
4. Khi đủ tác vụ: `python run.py gate N`. **In nguyên văn các dòng tóm tắt của gate** vào hội thoại.
5. FAILED/BLOCKED: đọc `.gates/logs/phase_N.log` hoặc thông báo git, sửa **code của bạn** (không sửa file khóa), commit bản sửa (`fix(pN): ...`), chạy lại. Sau 3 lần thất bại cùng một lỗi → đổi cách tiếp cận, ghi `docs/DECISIONS.md`.
6. PASSED: gate **tự** commit `gate(pN)`, gắn tag `gate-N` và push. Sau đó cập nhật `docs/PROGRESS.md` (`Phase N — PASSED <ngày>` + số liệu chính) và ADR trong `docs/DECISIONS.md` → commit `docs(pN): cập nhật tiến độ` → push.
7. Sang phase N+1.

Kết thúc: `python run.py gate all` (cây làm việc phải sạch) và in nguyên văn dòng cuối `ALL GATES PASSED 0-10 lock=...`.

## 2b. Git — commit & push tự động sau MỖI tác vụ (người dùng đã cho phép, không cần hỏi lại)
- Phase 0, bước đầu tiên (chỉ cấu hình trong repo này, không dùng `--global`):
  `git config user.name "Nam-phuong624"` · `git config user.email "tranphuongnam932004@gmail.com"` ·
  nếu chưa có remote: `git remote add origin https://github.com/Nam-phuong624/logipulse-vn.git` · `git branch -M main`.
- Mỗi tác vụ xong: `git add -A` → `git commit -m "<type>(pN): <mô tả ngắn tiếng Việt hoặc Anh>"` → `git push origin main`.
  `type ∈ {feat, fix, test, docs, refactor, perf, chore, data}`; ví dụ `feat(p2): sinh inbound + cơ chế đi vòng Biển Đỏ`.
- Mỗi phase cần **≥ 3 commit tác vụ** dạng `(pN)` trước khi chạy gate; gate chặn nếu cây làm việc chưa sạch hoặc sai email.
- Push thất bại (chưa đăng nhập, mạng): thử lại 1 lần; vẫn lỗi → ghi `docs/BLOCKERS.md`, **tiếp tục làm việc với commit local**, push lại ở tác vụ sau. Không bao giờ hỏi/ghi mật khẩu hay token vào file.
- **Cấm**: `git push --force`, `git rebase`, `git commit --amend`, `git reset --hard`, tạo/xóa/di chuyển tag (gate tự quản lý tag), commit file trong `data/`, `exports/`, `.venv/`, `.env`.
- Không commit file > 50 MB; notebook thực thi giữ output nhưng ảnh nên ở `reports/figures/`.

## 3. File KHÓA — tuyệt đối không sửa, xóa, đổi tên, hay "vá" để qua test
`gates/*`, `tests/acceptance/*`, `config/generator.yaml`, `config/reference/*.csv` (trừ `portwatch_id_map.csv` do bạn tạo ở Phase 1),
`contracts/*.yml`, `.claude/settings.json`, thư mục `.gates/` (marker do gate ghi).
Gate kiểm tra fingerprint SHA-256 + git tag `kit-v1`. Nếu bạn tin một file khóa có lỗi thật sự (ví dụ API nguồn đổi
khiến yêu cầu bất khả thi), **dừng lại**, ghi `docs/BLOCKERS.md` với bằng chứng, và báo người dùng — không tự sửa.
Không monkeypatch, không skip/xfail test nghiệm thu, không tạo conftest/plugin làm thay đổi hành vi của chúng,
không đặt biến môi trường để bỏ qua kiểm tra. **Không bao giờ chạy `gate relock`** hay di chuyển git tag `kit-v1` — đó là quyền của người dùng.

## 4. Nguyên tắc trung thực dữ liệu
- **Không bao giờ bịa dữ liệu vĩ mô.** Nguồn lỗi → retry/backoff → vẫn lỗi thì dừng, ghi lỗi, gate FAIL. Không dùng fixture test thay cho dữ liệu thật ở lake chính.
- Code phân tích (`analysis/`, `src/logipulse/analysis/`) **không được đọc** `config/generator.yaml` hay khối `ground_truth`. Phải ước lượng từ dữ liệu.
- Generator không xuất cột sự thật ẩn (routing, is_diverted, multiplier…).
- Mọi số trong INSIGHTS.md phải truy vết được về notebook/bảng; ghi rõ insight dựa trên dữ liệu thật hay giả lập.

## 5. Môi trường Windows (máy người dùng)
- Dùng `python` trong `.venv` (`.venv\Scripts\python.exe`). Tạo bằng `py -3.12 -m venv .venv` (hoặc `uv venv` nếu có uv). Cài `pip install -e ".[dev]"`.
- Không có `make`: mọi tác vụ qua `python run.py <lệnh>`. Không dùng lệnh chỉ có trên bash trong code; dùng `pathlib`, `shutil`.
- Đặt `PYTHONUTF8=1` (gate tự đặt). Ghi file luôn `encoding="utf-8"`. Đường dẫn có thể có khoảng trắng.
- Không tạo symlink. Tránh path quá dài (giữ tên partition ngắn).
- DuckDB ≥ 2.0: relation không còn `.fetchone()` — dùng `con.execute(sql).fetchone()`.
- Chỉ một tiến trình được ghi `data/warehouse/logipulse.duckdb` tại một thời điểm; đóng kết nối sau khi dùng.
- Mạng: chỉ gọi các domain trong `config/sources.yaml`, PyPI, GitHub.

## 6. Chuẩn code
- Package `src/logipulse/` (cấu trúc gợi ý: `config.py, io/, ingest/, generator/, dq/, analysis/, optimize/, simulate/, export/, pipeline.py, commands.py`).
- Thư viện gợi ý thêm: `pulp` hoặc `ortools` (LP), `pm4py` (process mining), `lifelines` (KM/Cox), `pymc-marketing` hoặc tự cài BG/NBD bằng `scipy` (không dùng `lifetimes`), `rdrobust`/`rddensity` nếu cài được trên Windows (nếu không, tự cài local linear + McCrary), `statsforecast`/`hierarchicalforecast` (tùy chọn).
- Subcommand trong `run.py` gọi hàm cùng tên trong `src/logipulse/commands.py` — **giữ nguyên hợp đồng CLI** của `run.py` (được thêm tham số, không đổi/xóa tham số có sẵn).
- Type hints, logging (không print rải rác), config-driven (không hardcode đường dẫn/ngày), seed cố định.
- Notebook nguồn ở `analysis/notebooks/`, thực thi bằng papermill ra `reports/notebooks/` (giữ output).
- Không đọc file dữ liệu lớn vào ngữ cảnh hội thoại; tóm tắt bằng DuckDB (`count`, `min/max`, mẫu 5 dòng).
- Hiệu năng: backfill generator ≤ 20 phút; `dbt build` toàn bộ ≤ 10 phút.

## 7. Giao tiếp trong phiên /goal
- Sau mỗi tác vụ: 1 dòng (`✔ feat(p2): ... → pushed <hash>`).
- Sau mỗi phase: 3–5 dòng tóm tắt + dòng `GATE N PASSED | lock=...` + dòng `[git] pushed ...`.
- Khi xong toàn bộ: dòng `ALL GATES PASSED 0-10 lock=...` + nhắc người dùng 2 việc thủ công:
  (1) kiểm tra Power BI rồi `python run.py gate 8 --confirm-manual`; (2) bật GitHub Actions (Settings → Actions → Read and write) và chạy workflow `daily-pipeline` lần đầu với `full_backfill=true`.
