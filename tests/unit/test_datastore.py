"""Khôi phục lake từ nhánh data-store, chạy với repo git cục bộ."""
import subprocess

import pytest

from logipulse.io import datastore


def _git(cwd, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "init.defaultBranch=main",
                    *args], cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def repos(tmp_path):
    origin, work = tmp_path / "origin.git", tmp_path / "work"
    _git(tmp_path, "init", "--bare", str(origin))
    _git(tmp_path, "init", str(work))
    _git(work, "remote", "add", "origin", str(origin))
    return origin, work


def _publish(tmp_path, origin, files: dict[str, bytes]):
    src = tmp_path / "publish"
    _git(tmp_path, "init", str(src))
    _git(src, "checkout", "--orphan", "data-store")
    for rel, data in files.items():
        (src / rel).parent.mkdir(parents=True, exist_ok=True)
        (src / rel).write_bytes(data)
    _git(src, "add", "-A")
    _git(src, "commit", "-m", "snapshot")
    _git(src, "push", str(origin), "data-store")


def test_missing_branch_means_cold_start(repos, tmp_path):
    _, work = repos
    assert datastore.restore_lake(work, tmp_path / "lake") is False
    assert not (tmp_path / "lake").exists()


def test_existing_snapshot_is_restored(repos, tmp_path):
    origin, work = repos
    blob = b"PAR1\x00\r\n\x00PAR1"
    _publish(tmp_path, origin, {"lake/raw/x/part-0.parquet": blob, "exports/a.txt": b"a"})
    assert datastore.restore_lake(work, tmp_path / "lake") is True
    assert (tmp_path / "lake" / "raw" / "x" / "part-0.parquet").read_bytes() == blob
    assert not (tmp_path / "lake" / "exports").exists()


def test_unreachable_remote_is_an_error_not_a_cold_start(repos, tmp_path):
    _, work = repos
    _git(work, "remote", "set-url", "origin", str(tmp_path / "gone.git"))
    with pytest.raises(datastore.DataStoreError):
        datastore.restore_lake(work, tmp_path / "lake")


def test_snapshot_without_lake_is_an_error(repos, tmp_path):
    origin, work = repos
    _publish(tmp_path, origin, {"exports/a.txt": b"a"})
    with pytest.raises(datastore.DataStoreError, match="lake"):
        datastore.restore_lake(work, tmp_path / "lake")


def test_daily_workflow_restores_through_this_module():
    wf = (datastore.ROOT / ".github" / "workflows" / "daily_pipeline.yml").read_text(encoding="utf-8")
    assert "python -m logipulse.io.datastore" in wf
    assert "git fetch --depth=1 origin data-store" not in wf
