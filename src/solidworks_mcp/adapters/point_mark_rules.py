"""Which points are marked on the part, and in what colour (queue item 45). No COM."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from .body_rules import BodyState

#: What a mark shows: its colour's name and (red, green, blue).
COLOURS = {
    "face": ("blue", (0, 90, 255)),
    "end": ("yellow", (255, 220, 0)),
    "centre": ("green", (0, 190, 60)),
    "point": ("red", (255, 0, 0)),
}
#: A mark's side, as a share of the part's diagonal.
_SHARE = 0.02


@dataclass(frozen=True)
class Mark:
    """One mark.

    Attributes:
        shows: A key of :data:`COLOURS`.
        point_mm: Where it is.
        id: The face or edge it belongs to; None for a given point.
    """

    shows: str
    point_mm: list[float]
    id: str | None = None

    def entry(self) -> dict[str, Any]:
        """The mark as ``set_point_marks`` replies it."""
        entry: dict[str, Any] = {
            "shows": self.shows,
            "color": COLOURS[self.shows][0],
            "point_mm": [round(c, 4) + 0.0 for c in self.point_mm],
        }
        return entry if self.id is None else {"id": self.id, **entry}


def edge_marks(edge_id: str, edge: dict[str, Any], middle: list[float]) -> list[Mark]:
    """An edge's marks: its ends and its circle's centre, or else its middle.

    Args:
        edge_id: Its id.
        edge: Its ``list_edges`` entry.
        middle: A point on it, mm.

    Returns:
        list[Mark]: At least one mark.

    Example:
        >>> edge_marks("E1", {"center_mm": [0, 0, 0]}, [3, 0, 0])
        [Mark(shows='centre', point_mm=[0, 0, 0], id='E1')]
    """
    places = (("end", "start_mm"), ("end", "end_mm"), ("centre", "center_mm"))
    marks = [Mark(shows, edge[key], edge_id) for shows, key in places if key in edge]
    return marks or [Mark("end", middle, edge_id)]


def mark_size(bodies: Sequence[BodyState]) -> float:
    """A mark's side for a part of this size, mm."""
    low = [min(b.box_min[i] for b in bodies) for i in range(3)]
    high = [max(b.box_max[i] for b in bodies) for i in range(3)]
    return _SHARE * math.dist(low, high)


def reply(marks: Sequence[Mark]) -> dict[str, Any]:
    """``set_point_marks``'s reply data."""
    return {"marks": [mark.entry() for mark in marks], "count": len(marks)}
