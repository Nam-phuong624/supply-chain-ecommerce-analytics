"""Phase 0 - Khởi tạo môi trường & khung dự án. FILE KHÓA (LOCKED)."""
import importlib

import pytest

from acc_helpers import ROOT, run_cli

REQUIRED_PATHS = [
    "pyproject.toml", "run.py", ".gitignore", ".gitattributes", "CLAUDE.md",
    "src/logipulse/__init__.py", "dbt/dbt_project.yml", "dbt/profiles.yml",
    "docs/PROGRESS.md", "docs/DECISIONS.md", "tests/unit",
]
REQUIRED_MODULES = [
    "duckdb", "pandas", "pyarrow", "numpy", "scipy", "statsmodels", "sklearn", "lightgbm",
    "shap", "ruptures", "pandera", "papermill", "nbformat", "yaml", "requests", "tenacity",
    "matplotlib", "plotly", "openpyxl", "dbt.cli.main", "pulp", "lifelines", "pm4py", "logipulse",
]
SUBCOMMANDS = ["ingest", "generate", "build", "dq", "analyze", "export", "pipeline", "docs", "gate"]
EXPECTED_EMAIL = "tranphuongnam932004@gmail.com"
EXPECTED_REMOTE = "github.com/nam-phuong624/logipulse-vn"


@pytest.mark.parametrize("rel", REQUIRED_PATHS)
def test_required_paths_exist(rel):
    assert (ROOT / rel).exists(), f"Thiếu {rel}"


@pytest.mark.parametrize("mod", REQUIRED_MODULES)
def test_module_importable(mod):
    importlib.import_module(mod)


def test_cli_help_lists_subcommands():
    r = run_cli("--help", timeout=120)
    assert r.returncode == 0, r.stderr
    for sc in SUBCOMMANDS:
        assert sc in r.stdout, f"run.py --help thiếu subcommand '{sc}'"


def test_gitignore_excludes_data_and_secrets():
    gi = (ROOT / ".gitignore").read_text(encoding="utf-8")
    for pat in ["data/", ".venv", ".env"]:
        assert pat in gi, f".gitignore phải chứa '{pat}'"


def test_gitattributes_normalizes_eol():
    ga = (ROOT / ".gitattributes").read_text(encoding="utf-8")
    assert "eol=lf" in ga


def test_unit_tests_exist():
    tests = list((ROOT / "tests" / "unit").glob("test_*.py"))
    assert tests, "Cần ít nhất 1 file tests/unit/test_*.py"


def test_dbt_profile_uses_duckdb_warehouse():
    prof = (ROOT / "dbt" / "profiles.yml").read_text(encoding="utf-8")
    assert "duckdb" in prof and "logipulse.duckdb" in prof


def test_git_identity_and_remote():
    import subprocess
    email = subprocess.run(["git", "config", "user.email"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    assert email.lower() == EXPECTED_EMAIL, f"git user.email = {email!r}"
    url = subprocess.run(["git", "config", "--get", "remote.origin.url"], cwd=ROOT, capture_output=True, text=True).stdout.strip().lower()
    assert EXPECTED_REMOTE in url, f"origin = {url!r}"
