import os
import subprocess
import sys

from logipulse import commands
from logipulse.config import ROOT

SUBCOMMANDS = ["ingest", "generate", "build", "dq", "analyze", "export", "pipeline", "docs"]


def test_every_subcommand_has_function():
    for name in SUBCOMMANDS:
        assert callable(getattr(commands, name))
        assert name in commands._IMPL


def test_run_py_help_lists_subcommands():
    r = subprocess.run([sys.executable, "run.py", "--help"], cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", timeout=120,
                       env={**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"})
    assert r.returncode == 0
    for name in SUBCOMMANDS + ["gate"]:
        assert name in r.stdout


def test_gate_works_when_run_py_is_imported_from_another_directory(tmp_path):
    code = (
        "import importlib.util, sys\n"
        "spec = importlib.util.spec_from_file_location('lp_run', sys.argv[1])\n"
        "mod = importlib.util.module_from_spec(spec)\n"
        "spec.loader.exec_module(mod)\n"
        "sys.exit(mod.main(['gate', 'lock']))\n"
    )
    r = subprocess.run([sys.executable, "-c", code, str(ROOT / "run.py")], cwd=tmp_path, capture_output=True,
                       text=True, encoding="utf-8", timeout=120,
                       env={**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"})
    assert r.returncode == 0, r.stderr
