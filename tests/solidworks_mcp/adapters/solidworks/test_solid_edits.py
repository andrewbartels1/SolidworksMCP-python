"""Revolved and lofted cuts, domes and deleted faces (queue item 47).

Spec: tools/solid-edits.
"""

from __future__ import annotations

import math
from types import SimpleNamespace
from typing import Any

import pytest

from solidworks_mcp.adapters import sw_type_info
from solidworks_mcp.adapters.base import (
    AdapterResult,
    AdapterResultStatus,
    CutLoftParameters,
    CutRevolveParameters,
    DeleteFacesParameters,
    DomeParameters,
)
from solidworks_mcp.adapters.solidworks import solid_edits
from solidworks_mcp.adapters.solidworks.solid_edits import SolidWorksSolidEditsMixin


class Picker:
    """Records each selection: the face, appended or not, and its mark."""

    picks: list[tuple[Any, bool, int]] = []

    def __init__(self, adapter: Any) -> None:
        pass

    def select(self, face: Any, append: bool, mark: int) -> bool:
        self.picks.append((face, append, mark))
        return True


class Scene(SolidWorksSolidEditsMixin):
    """An adapter whose calls are recorded; ``_measured`` just runs the build."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple[Any, ...]]] = []
        self.directions: list[int] = []
        self.tree = [("Extrusion", "Boss1")]
        self.makes: Any = SimpleNamespace(Name="Cut1")
        #: The mark at which a face feature appears.
        self.works_at = 0
        self._last_sketch_name = "Sketch2"
        self.currentModel: Any = SimpleNamespace(
            FeatureManager=SimpleNamespace(
                FeatureRevolve2=self.record("revolve"),
                InsertCutBlend=self.record("loft"),
            ),
            Extension=SimpleNamespace(InsertDeleteFace=self.on_faces("delete")),
            InsertDome=self.on_faces("dome"),
        )

    def record(self, name: str) -> Any:
        def call(*args: Any) -> Any:
            self.calls.append((name, args))
            return self.makes

        return call

    def on_faces(self, name: str) -> Any:
        def call(*args: Any) -> None:
            self.calls.append((name, args))
            if Picker.picks[-1][2] == self.works_at:
                self.tree.append((name, f"{name}{len(self.tree)}"))

        return call

    def entity_by_id(self, entity_id: str, kind: str) -> str:
        return f"{kind} {entity_id}"

    def _attempt(self, operation: Any, default: Any = None) -> Any:
        return operation()

    async def _measured(
        self, operation: str, build: Any, direction: int = 0
    ) -> AdapterResult[dict[str, Any]]:
        self.directions.append(direction)
        try:
            return AdapterResult(status=AdapterResultStatus.SUCCESS, data=build())
        except RuntimeError as error:
            return AdapterResult(status=AdapterResultStatus.ERROR, error=str(error))


@pytest.fixture
def scene(monkeypatch: pytest.MonkeyPatch) -> Scene:
    """A part with one boss."""
    Picker.picks = []
    made = Scene()
    monkeypatch.setattr(sw_type_info, "flagged", lambda obj, *_: obj)
    monkeypatch.setattr(solid_edits, "_BodyEntityPicker", Picker)
    monkeypatch.setattr(solid_edits, "_tree_features", lambda adapter: list(made.tree))
    monkeypatch.setattr(solid_edits, "find_face", lambda adapter, pick: pick)
    monkeypatch.setattr(
        solid_edits, "_select_revolve_inputs", lambda adapter, p: p.sketch_name
    )
    monkeypatch.setattr(
        solid_edits,
        "_select_loft_inputs",
        lambda adapter, profiles, guides: made.calls.append(
            ("profiles", (profiles, guides))
        ),
    )
    return made


@pytest.mark.asyncio
async def test_a_revolved_cut_uses_the_sketch_closed_last(scene: Scene) -> None:
    result = await scene.create_cut_revolve(CutRevolveParameters(angle=90))

    assert result.data == {"name": "Cut1", "sketch": "Sketch2", "angle": 90}
    _, args = scene.calls[0]
    assert len(args) == 20 and args[3] is True
    assert args[8] == pytest.approx(math.pi / 2)
    assert scene.directions == [-1]


@pytest.mark.asyncio
async def test_a_lofted_cut(scene: Scene) -> None:
    result = await scene.create_cut_loft(CutLoftParameters(profiles=["A", "B"]))

    assert result.data == {"name": "Cut1", "profiles": ["A", "B"]}
    assert scene.calls[0] == ("profiles", (["A", "B"], []))
    assert len(scene.calls[1][1]) == 12


@pytest.mark.asyncio
async def test_cuts_solidworks_does_not_make(scene: Scene) -> None:
    scene.makes = None

    turned = await scene.create_cut_revolve(CutRevolveParameters())
    lofted = await scene.create_cut_loft(CutLoftParameters(profiles=["A", "B"]))

    assert "cut nothing by turning 'Sketch2'" in str(turned.error)
    assert "cut nothing between the profiles" in str(lofted.error)


@pytest.mark.asyncio
async def test_a_dome_out_and_in(scene: Scene) -> None:
    out = await scene.add_dome(DomeParameters(face_point="F3", height=4))
    await scene.add_dome(DomeParameters(face_point=[0, 1, 2], height=4, concave=True))

    assert out.data == {
        "name": "dome1",
        "face_id": "F3",
        "height_mm": 4,
        "concave": False,
    }
    assert scene.calls == [
        ("dome", (0.004, False, False)),
        ("dome", (0.004, True, False)),
    ]
    assert scene.directions == [1, -1]


@pytest.mark.asyncio
async def test_faces_are_selected_together_and_by_the_other_mark(scene: Scene) -> None:
    scene.works_at = 1

    result = await scene.delete_faces(
        DeleteFacesParameters(faces=["F1", "F2"], fill=True)
    )

    assert result.data == {"name": "delete1", "deleted": ["F1", "F2"], "filled": True}
    assert scene.calls == [("delete", (2,)), ("delete", (2,))]
    assert Picker.picks == [
        ("face F1", False, 0),
        ("face F2", True, 0),
        ("face F1", False, 1),
        ("face F2", True, 1),
    ]


@pytest.mark.asyncio
async def test_faces_solidworks_makes_nothing_from(scene: Scene) -> None:
    scene.works_at = 9

    result = await scene.delete_faces(DeleteFacesParameters(faces=["F1"]))

    assert "made no feature from the picked faces" in str(result.error)
    assert scene.calls == [("delete", (1,)), ("delete", (1,))]
