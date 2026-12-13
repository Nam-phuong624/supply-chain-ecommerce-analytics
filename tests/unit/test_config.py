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
