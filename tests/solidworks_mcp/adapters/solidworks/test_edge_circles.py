"""Circular edges, however SolidWorks stores them."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from solidworks_mcp.adapters.solidworks import edge_circles
from solidworks_mcp.adapters.solidworks.face_selection import describe_edge
from solidworks_mcp.adapters.solidworks.threads import SolidWorksThreadsMixin
from solidworks_mcp.exceptions import InputRefused

from .topology_fakes import Edge, Face, Feature, Plane, Round, rim

BOSS = Feature("Boss-Extrude1", 1)
WALL = Face(b"wall", Round([0, 0, 0], 0.003), [-0.003, 0, -0.003, 0.003, 0.01, 0.003], BOSS)  # fmt: skip
FLOOR = Face(b"floor", Plane([0, 0, 0], [0, -1, 0]), [-0.02, 0, -0.02, 0.02, 0, 0.02], BOSS)  # fmt: skip
CIRCLE = [0, 0, 0, 0, 1, 0, 0.003]


def _adapter() -> Any:
    def attempt(operation: Any, default: Any = None) -> Any:
        try:
            return operation()
        except Exception:
            return default

    return SimpleNamespace(_attempt=attempt)


def _stored_as_curve(faces: list[Any]) -> Edge:
    """A hole's rim as SolidWorks 2026 can keep it: not a circle."""
    edge = rim(b"rim", [0, 0, 0], 0.003, faces)
    edge.CircleParams = None
    return edge


def test_a_circle_a_line_and_a_rim_kept_as_a_curve() -> None:
    stored = rim(b"rim", [0, 0, 0], 0.003, [FLOOR, WALL])
    straight = Edge(b"line", lambda u: [u, 0, 0], [FLOOR, None])

    assert edge_circles.circle_params(_adapter(), stored) == CIRCLE
    assert edge_circles.circle_params(_adapter(), straight) == []
    curve = _stored_as_curve([None, FLOOR, WALL])
    assert edge_circles.circle_params(_adapter(), curve) == []
    assert edge_circles.rim_params(_adapter(), curve) == pytest.approx(CIRCLE)


def test_a_curve_off_any_cylinder_or_slanting_is_no_circle() -> None:
    slant = Edge(b"slant", lambda u: [0.003, 0.005 * u, 0], [WALL], line=False)

    assert edge_circles.rim_params(_adapter(), _stored_as_curve([FLOOR])) == []
    assert edge_circles.rim_params(_adapter(), slant) == []


def test_a_rim_kept_as_a_curve_is_selected_but_not_threaded() -> None:
    edge = _stored_as_curve([FLOOR, WALL])

    found = describe_edge(_adapter(), edge)
    assert found["curve"] == "circular"
    assert found["radius_mm"] == pytest.approx(3)

    threads: Any = SolidWorksThreadsMixin()
    threads._attempt = _adapter()._attempt
    threads.entity_by_id = lambda entity_id, kind: edge
    with pytest.raises(InputRefused, match="at E20: it stores that rim .* other rim"):
        threads._circular_edge_at("E20")

    edge = rim(b"other", [0, 0, 0], 0.003, [FLOOR, WALL])
    assert threads._circular_edge_at("E21") == (edge, 6)
