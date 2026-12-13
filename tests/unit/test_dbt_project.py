import yaml

from logipulse.config import DBT_DIR


def test_dbt_project_and_profile_consistent():
    proj = yaml.safe_load((DBT_DIR / "dbt_project.yml").read_text(encoding="utf-8"))
    prof = yaml.safe_load((DBT_DIR / "profiles.yml").read_text(encoding="utf-8"))
    assert proj["profile"] in prof
    out = prof[proj["profile"]]["outputs"]["dev"]
    assert out["type"] == "duckdb" and "logipulse.duckdb" in out["path"]


def test_dbt_layers_configured():
    proj = yaml.safe_load((DBT_DIR / "dbt_project.yml").read_text(encoding="utf-8"))
    layers = proj["models"]["logipulse"]
    assert {"staging", "intermediate", "marts"} <= set(layers)
