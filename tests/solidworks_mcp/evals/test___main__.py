"""``python -m solidworks_mcp.evals`` runs the command."""

from __future__ import annotations

import runpy

import pytest


def test_running_the_package_runs_the_command(monkeypatch) -> None:
    monkeypatch.setattr("sys.argv", ["evals", "--help"])

    with pytest.raises(SystemExit) as exit_:
        runpy.run_module("solidworks_mcp.evals", run_name="__main__")

    assert exit_.value.code == 0
