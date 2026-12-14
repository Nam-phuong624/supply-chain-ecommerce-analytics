"""run.py build: tham số truyền cho dbt (không chạy dbt thật)."""
import argparse
import json
import os
from types import SimpleNamespace

import dbt.cli.main
import pytest

from logipulse import build


@pytest.fixture
def calls(monkeypatch, tmp_path):
    seen = []

    class FakeRunner:
        ok = True

        def invoke(self, args):
            seen.append(args)
            return SimpleNamespace(success=FakeRunner.ok, exception=None)

    monkeypatch.setattr(dbt.cli.main, "dbtRunner", FakeRunner)
    monkeypatch.setattr(build, "_release_duckdb", lambda: None)
    monkeypatch.setenv("LOGIPULSE_DB_PATH_OVERRIDE", str(tmp_path / "wh" / "x.duckdb"))
    monkeypatch.setenv("LOGIPULSE_LAKE_ROOT", str(tmp_path / "lake"))
    monkeypatch.setenv("LOGIPULSE_DB_PATH", "")
    return SimpleNamespace(args=seen, runner=FakeRunner, tmp=tmp_path)


def _build(stage, full_refresh=False):
    return build.run_build(argparse.Namespace(stage=stage, full_refresh=full_refresh))


def test_staging_selects_staging_and_dq_log(calls):
    assert _build("staging") == 0
    args = calls.args[0]
    assert args[0] == "build" and args[args.index("--select") + 1:] == ["staging", "dq_issue_log"]
    assert "--full-refresh" not in args


def test_all_with_full_refresh_and_overridden_paths(calls):
    assert _build("all", full_refresh=True) == 0
    args = calls.args[0]
    assert "--select" not in args and "--full-refresh" in args
    variables = json.loads(args[args.index("--vars") + 1])
    assert variables["lake_root"] == (calls.tmp / "lake").resolve().as_posix()
    assert variables["has_runlog"] is False
    assert os.environ["LOGIPULSE_DB_PATH"] == (calls.tmp / "wh" / "x.duckdb").resolve().as_posix()
    assert (calls.tmp / "wh").is_dir()


def test_failed_dbt_run_returns_1(calls):
    calls.runner.ok = False
    assert _build("all") == 1
