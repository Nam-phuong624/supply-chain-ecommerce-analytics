import argparse
import importlib

import pytest

from logipulse import commands


@pytest.mark.parametrize("name", sorted(commands._IMPL))
def test_every_dispatch_target_resolves(name):
    mod_name, fn_name = commands._IMPL[name]
    assert callable(getattr(importlib.import_module(mod_name), fn_name))


def test_missing_logipulse_module_returns_3(monkeypatch):
    monkeypatch.setitem(commands._IMPL, "dq", ("logipulse.not_there", "run"))
    assert commands.dq(argparse.Namespace()) == 3


def test_missing_third_party_module_is_not_swallowed(monkeypatch):
    monkeypatch.setitem(commands._IMPL, "dq", ("not_an_installed_pkg_xyz", "run"))
    with pytest.raises(ModuleNotFoundError):
        commands.dq(argparse.Namespace())


@pytest.mark.parametrize(("returned", "expected"), [(None, 0), (0, 0), (2, 2)])
def test_exit_code_is_normalised(monkeypatch, returned, expected):
    mod = importlib.import_module("logipulse.dq.report")
    monkeypatch.setattr(mod, "run_dq", lambda args: returned)
    assert commands.dq(argparse.Namespace()) == expected
