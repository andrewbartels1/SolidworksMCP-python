"""Fixtures for the real adapter's unit tests."""

from __future__ import annotations

import contextlib
from types import SimpleNamespace

import pytest

from solidworks_mcp.adapters.solidworks import (
    hole_library,
    part_features,
    simulation_support,
)


@pytest.fixture(autouse=True)
def sample_hole_library(monkeypatch: pytest.MonkeyPatch) -> hole_library.HoleLibrary:
    """Size holes from the built-in sample, never the machine's Toolbox file.

    ``test_hole_library.py`` tests the real lookup through the module itself.
    """
    library = hole_library.sample_library()
    monkeypatch.setattr(part_features, "find_library", lambda: library)
    return library


@pytest.fixture(autouse=True)
def no_refused_add_in(monkeypatch: pytest.MonkeyPatch) -> None:
    """Forget, per test, which SolidWorks refused an add-in, and watch no window.

    The real watch needs Windows; ``test_dialog_watch.py`` tests it.
    """
    monkeypatch.setattr(simulation_support, "_refused_in", set())
    monkeypatch.setattr(
        simulation_support,
        "DialogWatch",
        lambda *_: contextlib.nullcontext(SimpleNamespace(seen=[])),
    )
