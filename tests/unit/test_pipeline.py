"""Unit test điều phối pipeline (không chạy bước thật)."""
import argparse
import json

import pytest

from logipulse import pipeline as P


def test_run_steps_success_records_info():
    ctx = {}
    status, res = P.run_steps(ctx, [("a", lambda c: {"rows": 3}), ("b", lambda c: c.setdefault("x", 1) and {})])
    assert status == "success"
    assert [r["name"] for r in res] == ["a", "b"] and res[0]["rows"] == 3 and ctx["x"] == 1


def test_run_steps_failure_skips_rest():
    def boom(c):
        raise P.StepFailed("nguồn lỗi")
    status, res = P.run_steps({}, [("a", lambda c: {}), ("b", boom), ("c", lambda c: {})])
    assert status == "failed"
    assert [r["status"] for r in res] == ["success", "failed", "skipped"]
    assert "nguồn lỗi" in res[1]["error"]


@pytest.mark.parametrize("fail", [False, True])
def test_run_pipeline_writes_last_run_and_runlog(tmp_path, monkeypatch, fail):
    monkeypatch.setattr(P, "REPORTS_DIR", tmp_path / "reports")
    calls = []
    monkeypatch.setattr("logipulse.build.run_dbt", lambda *a, **k: calls.append(a) or 0)

    def gen(c):
        c.update(incremental=True, ops_cutoff_date="2024-01-31", rows_generated=10)
        return {"days_generated": 1}

    def bad(c):
        raise P.StepFailed("x")
    monkeypatch.setattr(P, "STEPS", [("generate", gen), ("dq", bad if fail else (lambda c: {}))])
    rc = P.run_pipeline(argparse.Namespace(trigger="local", skip_analyze=False, lake=str(tmp_path / "lake")))
    rec = json.loads((tmp_path / "reports" / "pipeline" / "last_run.json").read_text(encoding="utf-8"))
    assert rc == (1 if fail else 0) and rec["status"] == ("failed" if fail else "success")
    assert rec["incremental"] is True and rec["ops_cutoff_date"] == "2024-01-31"
    assert list((tmp_path / "lake" / "_meta" / "pipeline_run_log").glob("*.parquet"))
    assert bool(calls) is (not fail)  # chỉ build lại pipeline_run_log khi thành công


def test_run_pipeline_fails_when_run_log_mart_cannot_be_rebuilt(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "REPORTS_DIR", tmp_path / "reports")
    monkeypatch.setattr("logipulse.build.run_dbt", lambda *a, **k: 1)
    monkeypatch.setattr(P, "STEPS", [("generate", lambda c: {})])
    args = argparse.Namespace(trigger="local", skip_analyze=False, lake=str(tmp_path / "lake"))
    assert P.run_pipeline(args) == 1
