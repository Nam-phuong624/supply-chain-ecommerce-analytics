# SOURCE_NOTES — Nguồn dữ liệu vĩ mô thật (đã xác minh 2026-12-14)

Tất cả nguồn **không cần API key**. Lake: `data/lake/raw/<source>/year=YYYY/part-0.parquet` (zstd).
Mỗi dòng có `_ingested_at` (vintage UTC) và `_source` (endpoint). Khóa duy nhất `(entity_id, date)` sau upsert,
giữ vintage mới nhất. Lệnh: `python run.py ingest [--source ...] [--full]`.

| Nguồn | Endpoint thực tế | Tần suất | Độ trễ công bố (lag) | Revision | Độ phủ khi ingest lần đầu |
|---|---|---|---|---|---|
| portwatch_ports | ArcGIS `Daily_Ports_Data/FeatureServer/0/query` | ngày (UTC) | ~10 ngày (max 2026-12-04 khi chạy 2026-12-14) | số liệu sơ bộ bị điều chỉnh → kéo lại cửa sổ **30 ngày** mỗi lần | 2019-01-01 → 2026-12-04, 12 cảng, 34.740 dòng |
| portwatch_chokepoints | ArcGIS `Daily_Chokepoints_Data/FeatureServer/0/query` | ngày (UTC) | ~8 ngày | cửa sổ **30 ngày** | 2019-01-01 → 2026-12-06, 9 chokepoint, 26.073 dòng |
| gscpi | NY Fed `.../gscpi/downloads/gscpi_data.xlsx` | tháng | công bố ngày làm việc thứ 4 của tháng sau (lag ~35–45 ngày) | **toàn chuỗi** có thể bị điều chỉnh → tải lại toàn bộ; lưu bản sao vintage ở `data/lake/_vintages/gscpi/` | 1998-01 → 2026-11, 347 tháng |
| weather | Open-Meteo archive `archive-api.open-meteo.com/v1/archive` + forecast `api.open-meteo.com/v1/forecast` (`past_days`) | ngày (giờ địa phương, `timezone=Asia/Bangkok`) | archive ~1–5 ngày; lấy tới **hôm qua** | cửa sổ **7 ngày** (ERA5T → ERA5 chốt) | 2022-01-01 → 2026-12-13, 34 tỉnh, 61.472 dòng |

## PortWatch (IMF)

- **Thay đổi endpoint:** `config/sources.yaml` ban đầu trỏ `Daily_Trade_Data` — dịch vụ này **không còn tồn tại**
  (ArcGIS trả `code 499 Item does not exist`). Danh mục dịch vụ của org `weJ1QsnbMYJlCHdG` hiện có `Daily_Ports_Data`
  với cùng schema (date, portid, portname, ISO3, portcalls*, import*, export*). Đã đổi endpoint (ADR-003).
- Trường `date` kiểu `DateOnly` trả về chuỗi `YYYY-MM-DD`. `maxRecordCount` = 1000 (cảng), 10000 (chokepoint);
  code phân trang `resultOffset` + `resultRecordCount=1000`, `orderByFields=ObjectId`, dừng khi `exceededTransferLimit=false`.
- Mapping trường → contract: `entity_id` = mã nội bộ qua `config/reference/portwatch_id_map.csv`; `portwatch_id` = `portid`;
  `portcalls` (cảng) và `n_total` (chokepoint) giữ nguyên; mọi cột số chuyển float64; giữ toàn bộ cột gốc.
- `portwatch_id_map.csv` sinh tự động từ `portwatch_name_hint` (ưu tiên theo thứ tự hint, trùng tên chính xác trước,
  rồi tên ngắn nhất chứa hint): Cát Lái → `port2085` *Cat Lai (Saigon New Port)*, Cái Mép → `port903`, Hải Phòng → `port434`,
  Đà Nẵng → `port269`, Shenzhen → `port1414` *Yantian* (cảng container lớn nhất cụm Thâm Quyến)…;
  chokepoint: Bab el-Mandeb `chokepoint4`, Suez `chokepoint1`, Cape of Good Hope `chokepoint7`, Malacca `chokepoint5`,
  Taiwan Strait `chokepoint11`, Gibraltar `chokepoint8`, Dover `chokepoint9`, Luzon `chokepoint14`, Korea Strait `chokepoint12`.
- **Kiểm tra tính thật:** lượt tàu TB/ngày qua Bab el-Mandeb: 74,6 (01–10/2023) → 32,6 (02–06/2024) → 27,1 (từ 09/2026);
  Mũi Hảo Vọng: 48,9 → 89,3; Suez: 73,6 → 40,3. Khớp sự kiện Houthi tấn công tàu từ 11/2023.

## GSCPI (NY Fed)

- Landing page `https://www.newyorkfed.org/research/policy/gscpi`; link tải trực tiếp
  `https://www.newyorkfed.org/medialibrary/research/interactives/gscpi/downloads/gscpi_data.xlsx`.
  Dù đuôi `.xlsx`, file thực chất là **Excel 97-2003 (.xls, OLE2)** → cần `xlrd` (đã thêm vào `pyproject.toml`).
- Sheet `GSCPI Monthly Data`, cột `Date` (cuối tháng, ví dụ `31-Jan-1998`) và `GSCPI`. Chuẩn hóa `date` = ngày đầu tháng,
  giữ ngày gốc ở `source_date`. `entity_id = 'GSCPI'`.
- Dùng trong mô phỏng theo quy tắc as-of: giá trị tháng M dùng được từ ngày 6 của tháng M+1 (mô phỏng lag công bố).

## Open-Meteo

- Biến ngày: `precipitation_sum, rain_sum, temperature_2m_max, temperature_2m_min, wind_speed_10m_max, weather_code`;
  `timezone=Asia/Bangkok` (UTC+7 = giờ VN) nên `date` là ngày địa phương.
- Tọa độ = tỉnh lỵ (xấp xỉ) của 34 tỉnh/thành trong `provinces.csv` (sau sáp nhập 01/07/2025). Open-Meteo trả về ô lưới
  gần nhất (lat/lon thực tế lưu ở cột `latitude`, `longitude`).
- Archive (ERA5/ERA5T) có thể chưa có vài ngày gần nhất → lấp bằng forecast API `past_days` (đánh dấu ở `_source`);
  lần chạy sau kéo lại cửa sổ 7 ngày để thay bằng giá trị archive.

## Chính sách lỗi nguồn

Retry 5 lần, backoff mũ (2s → 60s), timeout 60s, User-Agent `LogiPulseVN-portfolio/1.0`. Hết lần thử → nguồn bị đánh dấu
`failed` trong `reports/pipeline/ingest_status.json`, `run.py ingest` trả exit 1. **Không bao giờ** sinh dữ liệu thay thế.
`ops_cutoff_date` = min(max date cảng VN, max date chokepoint bắt buộc, max date thời tiết 34 tỉnh) — với lần ingest đầu
là **2026-12-04** (giới hạn bởi PortWatch cảng).
