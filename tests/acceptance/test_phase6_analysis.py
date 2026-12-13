"""Phase 6 - Phân tích nâng cao. FILE KHÓA (LOCKED).

Ba loại bằng chứng:
  (1) Ước lượng lại được sự thật đã cài (config/generator.yaml > ground_truth)
  (2) Phát hiện đúng sự kiện THẬT trong dữ liệu vĩ mô (khủng hoảng Biển Đỏ cuối 2023)
  (3) Mô hình dự báo / phân loại thắng baseline với đánh giá đúng chuẩn (temporal split, backtest)
"""
import datetime as dt
import json

import pandas as pd
import pytest

from acc_helpers import REPORTS, load_yaml, read_json

GT = load_yaml("config/generator.yaml")["ground_truth"]


@pytest.fixture(scope="module")
def recovery():
    return read_json("reports/phase6/param_recovery.json")["params"]


@pytest.mark.parametrize("name", list(GT))
def test_param_recovered(recovery, name):
    assert name in recovery, f"param_recovery.json thiếu {name}"
    r, truth, tol = recovery[name], GT[name]["value"], GT[name]["tolerance_rel"]
    for k in ("estimate", "ci_low", "ci_high", "method", "notebook"):
        assert k in r, f"{name}: thiếu trường {k}"
    est, lo, hi = float(r["estimate"]), float(r["ci_low"]), float(r["ci_high"])
    assert lo <= est <= hi, f"{name}: CI không chứa estimate"
    close = abs(est - truth) / abs(truth) <= tol
    ci_ok = lo <= truth <= hi and (hi - lo) <= 2 * tol * abs(truth)
    assert close or ci_ok, f"{name}: estimate={est:.3f} CI=[{lo:.3f},{hi:.3f}] không khớp truth={truth} (tol {tol:.0%})"


def test_redsea_event_detected():
    p = REPORTS / "phase6" / "chokepoint_events.csv"
    assert p.exists(), "Thiếu reports/phase6/chokepoint_events.csv"
    ev = pd.read_csv(p, parse_dates=["start_date", "end_date"])
    assert {"chokepoint_code", "start_date", "end_date", "direction", "magnitude_pct", "method"} <= set(ev.columns)
    hit = ev[(ev.chokepoint_code == "BAB_EL_MANDEB") & (ev.direction == "drop")
             & (ev.start_date >= "2023-11-01") & (ev.start_date <= "2024-03-31")]
    assert len(hit) >= 1, "Không phát hiện sụt giảm Bab el-Mandeb giai đoạn 11/2023-03/2024"
    assert hit.magnitude_pct.min() <= -30, "Mức sụt giảm phát hiện quá nhỏ (phải <= -30%)"
    cape = ev[(ev.chokepoint_code == "CAPE_GOOD_HOPE") & (ev.direction == "surge")
              & (ev.start_date >= "2023-11-01") & (ev.start_date <= "2024-04-30")]
    assert len(cape) >= 1, "Không phát hiện tăng vọt Mũi Hảo Vọng tương ứng"


@pytest.mark.parametrize("series", ["port_calls", "demand"])
def test_forecast_beats_baseline(series):
    fb = read_json("reports/phase6/forecast_backtest.json")
    assert series in fb, f"forecast_backtest.json thiếu {series}"
    r = fb[series]
    for k in ("model", "metric", "model_score", "baseline_name", "baseline_score", "n_origins", "horizon"):
        assert k in r, f"{series}: thiếu {k}"
    assert r["n_origins"] >= 6, "Cần rolling-origin backtest >= 6 điểm gốc"
    assert "naive" in r["baseline_name"].lower()
    assert r["model_score"] < 0.95 * r["baseline_score"], f"{series}: mô hình không thắng baseline >= 5%"


def test_delay_model_valid():
    d = read_json("reports/phase6/delay_model.json")
    for k in ("target", "split", "train_end", "test_start", "auc_model", "auc_baseline", "features", "top_shap_features"):
        assert k in d
    assert d["split"] == "temporal"
    assert dt.date.fromisoformat(d["train_end"]) < dt.date.fromisoformat(d["test_start"])
    leaky = {"delivered_ts_local", "delivered_date", "last_mile_hours", "days_late", "is_on_time", "order_to_delivery_hours", "attempts", "parcel_status"}
    assert not (set(d["features"]) & leaky), f"Rò rỉ dữ liệu tương lai: {set(d['features']) & leaky}"
    assert d["auc_model"] >= d["auc_baseline"] + 0.02 and d["auc_model"] >= 0.65
    assert len(d["top_shap_features"]) >= 5


def test_did_assumptions_checked():
    d = read_json("reports/phase6/redsea_did.json")
    for k in ("treated_lanes", "control_lanes", "pre_period", "post_period", "estimate_days", "ci95", "parallel_trends_pvalue", "placebo_estimate_days"):
        assert k in d
    assert set(d["treated_lanes"]) == {"L08", "L09", "L10"}
    assert abs(d["placebo_estimate_days"]) < 3, "Placebo test cho hiệu ứng lớn -> thiết kế DiD có vấn đề"


def test_segmentation_output():
    s = read_json("reports/phase6/segmentation.json")
    assert 3 <= s["k"] <= 8 and s["silhouette"] > 0.15
    assert len(s["segments"]) == s["k"]


def test_notebooks_executed():
    nbs = sorted((REPORTS / "notebooks").glob("06_*.ipynb"))
    assert len(nbs) >= 4, "Cần >= 4 notebook phân tích nâng cao (06_*.ipynb) đã thực thi"
    for nb in nbs:
        data = json.loads(nb.read_text(encoding="utf-8"))
        errs = [o for c in data["cells"] if c["cell_type"] == "code" for o in c.get("outputs", []) if o.get("output_type") == "error"]
        assert not errs, f"{nb.name} có cell lỗi"


def test_analysis_does_not_read_ground_truth():
    """Code phân tích (analysis/, src/logipulse/analysis/) không được đọc đáp án từ generator.yaml."""
    from acc_helpers import ROOT
    roots = [ROOT / "analysis", ROOT / "src" / "logipulse" / "analysis", REPORTS / "notebooks"]
    offenders = []
    for r in roots:
        if not r.exists():
            continue
        for f in list(r.rglob("*.py")) + list(r.rglob("*.ipynb")):
            txt = f.read_text(encoding="utf-8", errors="ignore")
            if "ground_truth" in txt or "generator.yaml" in txt:
                offenders.append(f.relative_to(ROOT).as_posix())
    assert not offenders, f"Code phân tích tham chiếu ground truth/generator.yaml: {offenders}"
