import argparse
import json

from logipulse.ingest import runner


def test_unexpected_error_is_recorded_and_other_sources_still_run(monkeypatch, tmp_path):
    seen = []

    def fake(source, lake, full, ingested_at):
        seen.append(source)
        if source == "gscpi":
            raise KeyError("GSCPI")
        return {"source": source, "status": "success", "rows": 0}

    monkeypatch.setattr(runner, "ingest_source", fake)
    monkeypatch.setattr(runner, "REPORTS_DIR", tmp_path)
    rc = runner.run_ingest(argparse.Namespace(lake=str(tmp_path / "lake"), source="all", full=False))

    assert rc == 1
    assert seen == runner.SOURCES
    status = json.loads((tmp_path / "pipeline" / "ingest_status.json").read_text(encoding="utf-8"))
    bad = [r for r in status["results"] if r["status"] == "failed"]
    assert [r["source"] for r in bad] == ["gscpi"] and "KeyError" in bad[0]["error"]
