"""Phase 6 - Suy luận nhân quả & vòng đời khách hàng. FILE KHÓA (LOCKED).

Bằng chứng:
  (1) Ước lượng lại 7 tham số ẩn (config/generator.yaml > ground_truth)
  (2) Phát hiện sự kiện THẬT (Biển Đỏ cuối 2023) trong dữ liệu PortWatch
  (3) DiD có placebo, RDD tại mốc 16:00 có kiểm định mật độ & placebo cutoff
  (4) Cohort, churn (survival + phân loại), CLV (BG/NBD), phễu, phân khúc
"""
import datetime as dt

import pandas as pd
import pytest

from acc_helpers import REPORTS, ROOT, check_contract_table, executed_notebooks, load_yaml, read_json

GT = load_yaml("config/generator.yaml")["ground_truth"]
AC = load_yaml("contracts/analytics_contract.yml")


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
    assert close or ci_ok, f"{name}: estimate={est:.3f} CI=[{lo:.3f},{hi:.3f}] lệch truth={truth} (tol {tol:.0%})"


@pytest.mark.parametrize("t", [t for t, s in AC["tables"].items() if s["phase"] == 6])
def test_analytics_tables(wh, t):
    check_contract_table(wh, AC, t)


def test_redsea_event_detected(wh):
    ev = wh.execute("select * from analytics.chokepoint_events").df()
    ev["start_date"] = pd.to_datetime(ev["start_date"])
    hit = ev[(ev.chokepoint_code == "BAB_EL_MANDEB") & (ev.direction == "drop")
             & (ev.start_date >= "2023-11-01") & (ev.start_date <= "2024-03-31")]
    assert len(hit) >= 1 and hit.magnitude_pct.min() <= -30, "Không phát hiện sụt giảm Bab el-Mandeb 11/2023-03/2024"
    cape = ev[(ev.chokepoint_code == "CAPE_GOOD_HOPE") & (ev.direction == "surge")
              & (ev.start_date >= "2023-11-01") & (ev.start_date <= "2024-04-30")]
    assert len(cape) >= 1, "Không phát hiện tăng vọt Mũi Hảo Vọng"


def test_did_design():
    d = read_json("reports/phase6/redsea_did.json")
    for k in ("treated_lanes", "control_lanes", "pre_period", "post_period", "estimate_days", "ci95",
              "parallel_trends_pvalue", "placebo_estimate_days", "event_study"):
        assert k in d
    assert set(d["treated_lanes"]) == {"L08", "L09", "L10"}
    assert abs(d["placebo_estimate_days"]) < 3
    assert len(d["event_study"]) >= 6, "Cần hệ số event-study cho >= 6 kỳ"


def test_rdd_cutoff_1600():
    r = read_json("reports/phase6/rdd_cutoff.json")
    for k in ("running_variable", "cutoff", "outcomes", "bandwidth_minutes", "kernel", "density_test_pvalue", "placebo_cutoffs"):
        assert k in r
    assert r["cutoff"] in ("16:00", 0, 0.0)
    assert r["density_test_pvalue"] > 0.05, "Mật độ bị thao túng quanh cutoff (McCrary/rddensity)"
    outs = r["outcomes"]
    assert "is_on_time" in outs and "promised_days" in outs
    pd_jump = outs["promised_days"]
    assert 0.7 <= pd_jump["estimate"] <= 1.3, "Bước nhảy promised_days tại 16:00 phải ~ +1 ngày"
    for pc in r["placebo_cutoffs"]:
        assert abs(pc["estimate"]) < abs(pd_jump["estimate"]) / 3 or pc["ci95"][0] <= 0 <= pc["ci95"][1], \
            f"Placebo cutoff {pc['cutoff']} có hiệu ứng lớn"
    assert len(r["placebo_cutoffs"]) >= 2


def test_cohort_outputs(wh):
    n = wh.execute("select count(distinct cohort_month) from marts.agg_cohort_retention where cohort_group='all'").fetchone()[0]
    assert n >= 24
    c = read_json("reports/phase6/cohort.json")
    for k in ("retention_m1", "retention_m3", "retention_m6", "late_vs_ontime_m3_gap_pp", "notes"):
        assert k in c
    assert c["late_vs_ontime_m3_gap_pp"] < 0, "Cohort đơn đầu trễ phải có retention M3 thấp hơn"


def test_churn_survival_and_model():
    s = read_json("reports/phase6/churn.json")
    for k in ("churn_definition_days", "definition_rationale", "km_median_days_to_second_order",
              "cox", "classifier"):
        assert k in s
    assert 60 <= s["churn_definition_days"] <= 365
    cox = s["cox"]
    for k in ("covariates", "hr_first_order_late", "hr_ci95", "concordance", "ph_assumption_pvalue"):
        assert k in cox
    assert cox["hr_first_order_late"] < 1 and cox["hr_ci95"][1] < 1
    clf = s["classifier"]
    assert clf["split"] == "temporal"
    assert dt.date.fromisoformat(clf["train_end"]) < dt.date.fromisoformat(clf["test_start"])
    assert clf["auc_model"] >= clf["auc_baseline"] + 0.02
    assert not (set(clf["features"]) & {"is_churned_180d", "days_since_last_order_at_label"})


def test_clv_bgnbd():
    c = read_json("reports/phase6/clv.json")
    for k in ("model", "calibration_end", "holdout_days", "mae_model", "mae_baseline", "corr_pred_actual"):
        assert k in c
    assert c["mae_model"] < c["mae_baseline"], "BG/NBD phải tốt hơn baseline (trung bình lịch sử) trên holdout"
    assert c["corr_pred_actual"] > 0.3


def test_funnel():
    f = read_json("reports/phase6/funnel.json")
    for k in ("overall", "by_channel", "by_device", "stockout_effect", "fee_effect", "post_purchase_funnel"):
        assert k in f
    o = f["overall"]
    for step in ("view_rate", "cart_rate", "checkout_rate", "purchase_rate", "session_conversion"):
        assert 0 < o[step] < 1
    assert len(f["by_channel"]) == 5
    assert f["post_purchase_funnel"]["steps"][0] == "placed"


def test_segmentation():
    s = read_json("reports/phase6/segmentation.json")
    assert 3 <= s["k"] <= 8 and s["silhouette"] > 0.15 and len(s["segments"]) == s["k"]
    assert any("late" in f or "otd" in f for f in s["features"]), "Phân khúc phải có đặc trưng trải nghiệm logistics"


def test_notebooks_executed():
    nbs = executed_notebooks("06")
    assert len(nbs) >= 5, "Cần >= 5 notebook 06_*.ipynb đã thực thi"
    for name, n_code, has_err, ran in nbs:
        assert ran and not has_err, f"{name} lỗi hoặc chưa chạy"


def test_analysis_does_not_read_ground_truth():
    roots = [ROOT / "analysis", ROOT / "src" / "logipulse" / "analysis", REPORTS / "notebooks"]
    offenders = []
    for r in roots:
        if r.exists():
            for f in list(r.rglob("*.py")) + list(r.rglob("*.ipynb")):
                txt = f.read_text(encoding="utf-8", errors="ignore")
                if "ground_truth" in txt or "generator.yaml" in txt:
                    offenders.append(f.relative_to(ROOT).as_posix())
    assert not offenders, f"Code phân tích tham chiếu ground truth: {offenders}"
