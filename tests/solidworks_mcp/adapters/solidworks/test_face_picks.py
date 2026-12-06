"""The face a point lies on, whatever the view (#290).

Specs: tools/hole-wizard, tools/appearance, tools/reference-extras.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from solidworks_mcp.adapters import sw_type_info
from solidworks_mcp.adapters.solidworks.face_picks import (
    find_face,
    find_flat_face,
    select_face,
)
from solidworks_mcp.exceptions import InputRefused

from .topology_fakes import Face, Feature, Part, Round, TopologyHarness, block


@pytest.fixture(autouse=True)
def plain_com(monkeypatch: pytest.MonkeyPatch) -> None:
    """No flagging."""
    monkeypatch.setattr(sw_type_info, "flagged", lambda obj, *_: obj)


class Scene:
    """The 40 x 10 x 40 mm block, its top face named F3."""

    def __init__(self) -> None:
        self.body = block(Feature("Boss-Extrude1", 10))
        self.part = Part(self.body)
        self.part.entities()
        self.adapter: Any = TopologyHarness(self.part)
        self.top = self.facing([0, 1, 0])
        self.adapter.entity_by_id = lambda entity_id, kind: self.top

    def facing(self, normal: list[float]) -> Face:
        """The block's face facing a way."""
        return next(f for f in self.body.faces if f.surface.normal == normal)


@pytest.fixture
def scene() -> Scene:
    """The block."""
    return Scene()


@pytest.mark.parametrize(
    ("point", "normal"),
    [([5, 10, 5], [0, 1, 0]), ([5, 0, 5], [0, -1, 0]), ([20, 5, 0], [1, 0, 0])],
)
def test_the_face_the_point_is_on(
    scene: Scene, point: list[float], normal: list[float]
) -> None:
    """Top, bottom and side alike: nothing depends on the view."""
    assert find_face(scene.adapter, point) is scene.facing(normal)
    assert find_flat_face(scene.adapter, point) == (scene.facing(normal), normal)


def test_a_point_on_no_face(scene: Scene) -> None:
    with pytest.raises(
        InputRefused, match=r"No face at \[0, 12, 0\] mm \(nearest: 2.0"
    ):
        find_face(scene.adapter, [0, 12, 0])


def test_a_part_with_no_body() -> None:
    adapter: Any = TopologyHarness(Part())

    with pytest.raises(InputRefused, match=r"No face at \[0, 0, 0\] mm; give"):
        find_face(adapter, [0, 0, 0])


def test_an_id_settles_a_point_on_an_edge(scene: Scene) -> None:
    face, _ = find_flat_face(scene.adapter, [20, 10, 0], "F3")

    assert face is scene.top


def test_a_point_off_the_named_face(scene: Scene) -> None:
    with pytest.raises(InputRefused, match=r"\[20, 5, 0\] mm is not on F3"):
        find_flat_face(scene.adapter, [20, 5, 0], "F3")


def test_a_named_face_whose_distance_cant_be_read(scene: Scene) -> None:
    scene.top.GetClosestPointOn = lambda *_: None  # type: ignore[method-assign,assignment,return-value]

    with pytest.raises(InputRefused, match="is not on F3"):
        find_flat_face(scene.adapter, [0, 10, 0], "F3")


def test_a_curved_face_is_refused(scene: Scene) -> None:
    wall = Round([0, 0, 0], 0.003)
    scene.body.faces.append(
        Face(b"wall", wall, [-0.003, 0, -0.003, 0.003, 0.01, 0.003], scene.top.feature)
    )

    with pytest.raises(InputRefused, match="is not flat"):
        find_flat_face(scene.adapter, [3, 5, 0])


def test_a_face_is_selected_at_the_point(scene: Scene) -> None:
    """The selection carries the point: the Hole Wizard starts its hole there."""
    data = SimpleNamespace(Mark=0)
    again: list[Any] = []
    manager = scene.part.SelectionManager
    manager.CreateSelectData = lambda: data
    manager.SetSelectionPoint2 = lambda *args: again.append(args)

    select_face(scene.adapter, scene.top, [5, 10, -5])

    assert scene.part.selected == [(2, scene.top)]
    assert (data.X, data.Y, data.Z) == (0.005, 0.01, -0.005)
    assert again == [(1, -1, 0.005, 0.01, -0.005)]


def test_a_face_that_wont_select(scene: Scene) -> None:
    scene.part.selectable = False

    with pytest.raises(LookupError, match="would not select"):
        select_face(scene.adapter, scene.top)
