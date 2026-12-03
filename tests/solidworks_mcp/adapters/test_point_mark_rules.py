"""What is marked, where and how big (queue item 45)."""

from __future__ import annotations

import pytest

from solidworks_mcp.adapters import point_mark_rules as rules
from solidworks_mcp.adapters.body_rules import BodyState


@pytest.mark.parametrize(
    ("edge", "marks"),
    [
        (
            {"start_mm": [0, 0, 0], "end_mm": [9, 0, 0]},
            [("end", [0, 0, 0]), ("end", [9, 0, 0])],
        ),
        ({"center_mm": [1, 0, 0]}, [("centre", [1, 0, 0])]),
        ({}, [("end", [5, 5, 5])]),
    ],
    ids=["line", "full circle", "closed spline"],
)
def test_an_edges_marks(edge: dict, marks: list) -> None:
    found = rules.edge_marks("E1", edge, [5, 5, 5])

    assert [(m.shows, m.point_mm) for m in found] == marks


def test_a_marks_size_spans_every_body() -> None:
    bodies = [
        BodyState("a", 1, (0, 0, 0), (10, 0, 0)),
        BodyState("b", 1, (20, 0, 0), (30, 40, 0)),
    ]

    assert rules.mark_size(bodies) == pytest.approx(1.0)
