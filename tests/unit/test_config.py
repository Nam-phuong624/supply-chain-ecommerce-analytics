import logging

import pytest

from logipulse import config


def test_root_contains_run_py():
    assert (config.ROOT / "run.py").exists()


def test_load_reference_provinces_has_34_rows():
    df = config.load_reference("provinces")
    assert len(df) == 34
    assert {"province_code", "region", "serving_warehouse_id"} <= set(df.columns)


def test_sources_config_lists_all_raw_sources():
    cfg = config.sources_config()
    for s in config.RAW_SOURCES:
        assert s in cfg


def test_contract_loader_reads_marts():
    c = config.contract("marts")
    assert c["schema"] == "marts" and "fct_order" in c["tables"]


def test_load_yaml_resolves_relative_paths_from_root(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    assert config.load_yaml("config/sources.yaml") == config.load_yaml(config.CONFIG_DIR / "sources.yaml")


def test_load_reference_accepts_name_with_or_without_suffix():
    assert config.load_reference("carriers").equals(config.load_reference("carriers.csv"))


@pytest.mark.parametrize(("name", "key"), [
    ("raw", "sources"), ("generated", "tables"), ("marts", "tables"), ("analytics", "tables"),
])
def test_every_contract_loads(name, key):
    assert config.contract(name)[key]


@pytest.mark.parametrize(("level", "env", "expected"), [
    ("debug", None, logging.DEBUG),
    (None, "warning", logging.WARNING),
    (None, None, logging.INFO),
    ("khong-co-muc-nay", None, logging.INFO),
])
def test_setup_logging_level(monkeypatch, level, env, expected):
    root = logging.getLogger()
    monkeypatch.setattr(root, "level", root.level)
    monkeypatch.setattr(root, "handlers", [logging.NullHandler()])
    if env:
        monkeypatch.setenv("LOGIPULSE_LOG_LEVEL", env)
    else:
        monkeypatch.delenv("LOGIPULSE_LOG_LEVEL", raising=False)
    assert config.setup_logging(level).name == "logipulse"
    assert root.level == expected
