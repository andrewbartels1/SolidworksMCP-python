"""The MCP dependencies are capped at a major version the tests ran on (#314).

Spec: release/package-publishing, "Published dependency ranges are ranges the
tests ran on". Without a cap, pip installs whatever major version comes out
next, which the suite has never run on.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest
from packaging.requirements import Requirement

_PYPROJECT = Path(__file__).resolve().parents[2] / "pyproject.toml"
_CAPPED = ("fastmcp", "mcp")


def _dependencies() -> dict[str, Requirement]:
    project = tomllib.loads(_PYPROJECT.read_text(encoding="utf-8"))["project"]
    parsed = (Requirement(line) for line in project["dependencies"])
    return {req.name: req for req in parsed}


@pytest.mark.parametrize("name", _CAPPED)
def test_the_dependency_has_an_upper_bound(name: str) -> None:
    requirement = _dependencies()[name]

    assert any(spec.operator in ("<", "<=") for spec in requirement.specifier), (
        f"{requirement} has no upper bound"
    )
