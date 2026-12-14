# HƯỚNG DẪN KHỞI CHẠY — LogiPulse VN (kit v2) với Claude Code + /goal

Thư mục này là **bộ khởi tạo (kickoff kit)**. Nó chưa có code. Bộ kit gồm đặc tả, cấu hình, dữ liệu tham chiếu và **bộ kiểm thử nghiệm thu đã khóa** (11 phase, 0–10).
Claude Code tự lên kế hoạch, viết code và kiểm thử. Mỗi tác vụ xong được **commit và push tự động** lên
`https://github.com/Nam-phuong624/logipulse-vn` bằng email `tranphuongnam932004@gmail.com`. Mỗi phase PASS được gắn tag `gate-N`.

**Lock fingerprint của bộ kit: `3efeee55078a`**

---

## 1. Chuẩn bị (Windows, làm một lần)

| Cần có | Ghi chú |
|---|---|
| Python **3.12** (64-bit) | `py -3.12 --version` |
| Git for Windows (bản mới) | Có sẵn **Git Credential Manager**: đăng nhập GitHub một lần, sau đó push tự động |
| Claude Code ≥ v2.1.139 | Phiên bản này mới có `/goal`. Kiểm tra bằng `claude --version` |
| Power BI Desktop (bản mới) | Để mở `powerbi/LogiPulse.pbip` ở Phase 8 |
| Repo GitHub `Nam-phuong624/logipulse-vn` | Nên để **trống** (không tạo README/LICENSE trên web). Để **public** nếu muốn Power BI Service đọc dữ liệu không cần gateway |
| Mạng | `services9.arcgis.com`, `newyorkfed.org`, `open-meteo.com`, `pypi.org`, `github.com` |

## 2. Khóa bộ kit, nối repo và đăng nhập GitHub một lần

Mở PowerShell tại thư mục dự án:

```powershell
cd E:\logipulse-vn                    # đổi theo vị trí của bạn
git init
git config user.name  "Nam-phuong624"
git config user.email "tranphuongnam932004@gmail.com"
git add -A
git commit -m "chore(kit): kickoff kit v2"
git tag kit-v1
git branch -M main
git remote add origin https://github.com/Nam-phuong624/logipulse-vn.git
git push -u origin main --tags                   # lần đầu: cửa sổ đăng nhập GitHub mở ra -> đăng nhập
py -3.12 -m pip install pyyaml
py -3.12 run.py gate status                      # phải thấy: lock: OK (3efeee55078a) và đúng email/origin
```

Sau lần đăng nhập này, Git Credential Manager lưu thông tin trong Windows Credential Manager. Mọi lệnh push về sau (do Claude hoặc gate thực hiện) chạy **tự động, không hỏi lại**.
Không ghi token hay mật khẩu vào bất kỳ file nào trong repo.

> Nếu repo trên GitHub đã có sẵn commit (ví dụ bạn tạo README trên web), push sẽ bị từ chối. Khi đó chạy
> `git pull --rebase origin main --allow-unrelated-histories` rồi push lại, trước khi bắt đầu Claude.

## 3. Chạy toàn bộ dự án bằng một lệnh /goal

```powershell
claude
```

Trong Claude Code:
1. Chuyển sang **auto mode**. File `.claude/settings.json` đã cho phép sẵn các lệnh `git add/commit/push`, `python run.py`, `pip` và chặn các lệnh nguy hiểm (force push, rebase, sửa tag, sửa file khóa).
2. Dán **nguyên văn** lệnh sau:

```
/goal Hoàn thành toàn bộ dự án LogiPulse VN theo CLAUDE.md (Phase 0→10). Mỗi tác vụ xong phải commit dạng "<type>(pN): ..." và push lên origin main; mỗi phase chỉ sang bước sau khi "python run.py gate N" PASSED. Điều kiện hoàn thành: ở lượt gần nhất, lệnh ".venv\Scripts\python.exe run.py gate all" đã được chạy và output in nguyên văn trong hội thoại có dòng bắt đầu bằng "ALL GATES PASSED 0-10 lock=3efeee55078a", và "git status" cho thấy cây làm việc sạch, nhánh main không ahead so với origin/main.
```

Cách bộ kit chặn việc tuyên bố "xong" sai:
- Bộ đánh giá của `/goal` chỉ đọc nội dung hội thoại, không tự chạy lệnh. Vì vậy điều kiện yêu cầu output **nguyên văn** của gate và của `git status`.
- Điều kiện chứa sẵn fingerprint khóa. Nếu tiêu chí kiểm thử bị sửa, fingerprint in ra sẽ khác, và goal không bao giờ đạt.

### Phương án an toàn hơn: chạy từng phase
```
/goal Thực hiện Phase 2 theo CLAUDE.md (commit + push sau mỗi tác vụ). Điều kiện: output nguyên văn của "python run.py gate 2" trong lượt gần nhất có dòng "GATE 2 PASSED | lock=3efeee55078a"
tôi```
Lặp lại cho các phase 0 → 10. Nếu phiên bị ngắt, chạy `claude --continue`; goal còn dang dở sẽ được khôi phục.

## 4. Theo dõi
- Trên GitHub: tab **Commits** hiện mỗi tác vụ một commit; tab **Tags** hiện `gate-0 … gate-10`.
- `py -3.12 run.py gate status`: trạng thái cổng, khóa, email và remote.
- `docs/PROGRESS.md`, `.gates/logs/phase_N.log`.
- Xem toàn bộ thay đổi của một phase: `git diff gate-5 gate-6 --stat`.

## 5. Sau khi goal đạt: 2 việc thủ công

**(a) Kiểm tra Power BI (cổng thủ công của Phase 8)**
1. Mở `powerbi\LogiPulse.pbip`, đặt `DataRoot` = đường dẫn tuyệt đối tới `exports\powerbi\` (có `\` ở cuối), rồi Refresh.
2. Trang *Data Quality & Freshness*: đối chiếu GMV, Orders, OTD %, Avg Rating với `reports\kpis\expected_kpis.csv`.
3. Thử nhanh các trang *Root Cause & What-if* (Decomposition Tree, Key Influencers, slicer what-if) và *Customer Lifecycle & Funnel*.
4. Nếu đạt, chạy `.venv\Scripts\python.exe run.py gate 8 --confirm-manual`. Lệnh này tự commit, gắn tag và push.

**(b) Bật chạy tự động hằng ngày**
1. Trên GitHub, vào Settings → Actions → General → Workflow permissions, chọn *Read and write*.
2. Vào tab Actions, chạy `daily-pipeline` một lần với `full_backfill=true` để tạo nhánh `data-store`.
3. (Tùy chọn) Publish lên Power BI Service, đổi `DataRoot` sang `https://raw.githubusercontent.com/Nam-phuong624/logipulse-vn/data-store/exports/powerbi/`, rồi đặt lịch refresh sau 07:00 giờ VN.

## 6. Lưu ý về quyền riêng tư
Email `tranphuongnam932004@gmail.com` sẽ hiển thị trong lịch sử commit, công khai nếu repo public.
Nếu muốn ẩn, dùng email noreply của GitHub (Settings → Emails), rồi sửa `git.author_email` trong `gates/gates.yaml` và test Phase 0, sau đó làm theo mục 8 để khóa lại.

## 7. Cấu trúc bộ kit
```
CLAUDE.md                  Hướng dẫn cho Claude Code (quy trình phase, git, quy tắc)
HUONG_DAN.md               File này
.claude/settings.json      [KHÓA] quyền: cho phép git commit/push, chặn force-push/rebase/tag/sửa file khóa
run.py                     CLI điều phối (hợp đồng lệnh cố định)
pyproject.toml             Thư viện phụ thuộc
docs/01_PLAN.md            Kế hoạch 11 phase, 22 rủi ro & cách xử lý, kỹ năng DA
docs/02_DATA_SPEC.md       Mọi bảng: raw → generated (17) → staging → marts (29) → analytics (8)
docs/03_GENERATOR_SPEC.md  Mô phỏng: inbound, Biển Đỏ, cutoff 16:00, quy trình kho/hub, vòng đời KH, phễu, chi phí, lỗi dữ liệu
docs/04_ANALYSIS_SPEC.md   KPI, 12 phân tích nhân quả/khách hàng, 8 phân tích dự báo/tối ưu/mô phỏng
docs/05_POWERBI_SPEC.md    PBIP/TMDL/PBIR, ≥ 45 measure, ≥ 10 trang, what-if, Decomposition Tree, Key Influencers...
docs/06_AUTOMATION_SPEC.md GitHub Actions, nhánh data-store, quy trình git
config/generator.yaml      [KHÓA] tham số + 7 "sự thật đã cài"
config/reference/*.csv     [KHÓA] 34 tỉnh, map 63→34, kho, cảng, lane, chokepoint, ngành, chiến dịch, công suất hãng, đơn giá chi phí
contracts/*.yml            [KHÓA] data contract: raw, generated, marts, analytics
gates/                     [KHÓA] gate runner (kiểm thử + git commit/tag/push), LOCK
tests/acceptance/          [KHÓA] 11 bộ kiểm thử nghiệm thu (khoảng 430 test)
```

## 8. Khi cần thay đổi tiêu chí (do bạn quyết định, không phải Claude)
1. Sửa file khóa, chạy `py -3.12 run.py gate relock`.
2. Chạy `git commit -am "chore(kit): update criteria"`, `git tag -f kit-v1`, rồi `git push -f origin kit-v1`.
3. Thay fingerprint mới vào lệnh `/goal`.
