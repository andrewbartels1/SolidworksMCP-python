"""Views, display states and sections on fake COM objects (queue item 52).

Spec: tools/model-views.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from solidworks_mcp.adapters import sw_type_info
from solidworks_mcp.adapters.base import ModelSectionParameters, ModelViewParameters
from solidworks_mcp.adapters.solidworks import model_views
from solidworks_mcp.adapters.solidworks.model_views import SolidWorksModelViewsMixin

from .appearance_fakes import Harness


@pytest.fixture(autouse=True)
def plain_com(monkeypatch: pytest.MonkeyPatch) -> None:
    """No flagging; planes keep their names; a selection is recorded."""
    monkeypatch.setattr(sw_type_info, "flagged", lambda obj, *_: obj)
    monkeypatch.setattr(model_views, "entity_name", lambda adapter, name: name)
    monkeypatch.setattr(
        model_views,
        "select_entity",
        lambda adapter, entity, append, mark, name: adapter.currentModel.log.append(
            (name, append)
        ),
    )


class Plane:
    """IFeature of a reference plane."""

    Name = "Front"

    def GetTypeName2(self) -> str:
        return "RefPlane"

    def GetSpecificFeature2(self) -> Any:
        return RefPlane()


class RefPlane:
    """IRefPlane of the Front plane: through the origin, facing +Z."""

    Transform = SimpleNamespace(
        ArrayData=[1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0]
    )


class Model:
    """IModelDoc2, its window, its views, its display states and its section."""

    def __init__(self) -> None:
        self.log: list[Any] = []
        self.kind = 1
        self.saved = ["*Front", "Hole"]
        self.keeps_names = True
        self.states = ["Default"]
        self.applies = True
        self.ActiveView = SimpleNamespace(DisplayMode=5)
        self.takes: Any = Plane
        self.solid_cut = True
        self.box: Any = (-0.02, 0, -0.02, 0.02, 0.01, 0.02)
        self.section: Any = None
        self.ModelViewManager = SimpleNamespace(
            RemoveSectionView=lambda: self.log.append("whole"),
            CreateSectionViewData=SimpleNamespace,
            CreateSectionView=self._cut,
        )

    def _cut(self, data: Any) -> bool:
        self.section = data
        assert data.Redraw is True  # without it SolidWorks says True and cuts nothing
        return isinstance(data.FirstPlane, self.takes) and (
            self.solid_cut or data.GraphicsOnlySection
        )

    def GetPartBox(self, _: bool) -> Any:
        return self.box

    def GetBox(self, _: int) -> Any:
        return self.box

    def GetType(self) -> int:
        return self.kind

    def GetModelViewNames(self) -> tuple[str, ...]:
        return tuple(self.saved)

    def ShowNamedView2(self, name: str, view: int) -> None:
        self.log.append((name, view))

    def NameView(self, name: str) -> None:
        if self.keeps_names:
            self.saved.append(name)

    def ViewZoomToSelection(self) -> None:
        self.log.append("zoom")

    def GetActiveConfiguration(self) -> Any:
        return self

    def GetDisplayStates(self) -> tuple[str, ...]:
        return tuple(self.states)

    def CreateDisplayState(self, name: str) -> None:
        self.states.append(name)

    def ApplyDisplayState(self, name: str) -> None:
        if self.applies:
            self.states.sort(key=lambda state: state != name)

    def FeatureByName(self, name: str) -> Any:
        return Plane() if name == "Front" else None


class Views(SolidWorksModelViewsMixin, Harness):
    """The mixin on the fake model."""

    def entity_by_id(self, entity_id: str) -> str:
        return entity_id

    def _zoom_to_fit(self, model: Any) -> None:
        model.log.append("fit")


@pytest.mark.asyncio
async def test_the_view_is_read() -> None:
    result = await Views(Model()).get_model_view()

    assert result.data == {
        "display_mode": "shaded_with_edges",
        "saved_views": ["Hole"],
        "display_state": "Default",
        "display_states": ["Default"],
    }


@pytest.mark.asyncio
async def test_a_mode_and_states_solidworks_does_not_give() -> None:
    model = Model()
    model.ActiveView, model.states = None, []

    shown = (await Views(model).get_model_view()).data or {}

    assert (shown["display_mode"], shown["display_state"]) == (None, None)


@pytest.mark.asyncio
async def test_a_view_turned_drawn_zoomed_and_saved() -> None:
    model = Model()

    result = await Views(model).set_model_view(
        ModelViewParameters(
            orientation="Dimetric",
            display_mode="wireframe",
            zoom_to=["F1", "E2"],
            save_as="Close",
        )
    )

    assert model.log == [("", 9), "fit", ("F1", False), ("E2", True), "zoom"]
    assert result.data is not None
    assert result.data["display_mode"] == "wireframe"
    assert result.data["saved_views"] == ["Hole", "Close"]


@pytest.mark.asyncio
async def test_a_saved_view_keeps_its_zoom() -> None:
    model = Model()

    await Views(model).set_model_view(ModelViewParameters(orientation="Hole"))

    assert model.log == [("Hole", -1)]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("asked", "words"),
    [
        ({"orientation": "hole"}, "Saved views: Hole."),
        ({"save_as": "Hole"}, "exists already"),
        ({"save_as": "Front"}, "exists already"),
        ({"save_as": "New"}, "did not keep the view"),
    ],
)
async def test_views_refused(asked: dict[str, str], words: str) -> None:
    model = Model()
    model.keeps_names = False

    result = await Views(model).set_model_view(ModelViewParameters(**asked))

    assert words in str(result.error)
    assert model.log == []


@pytest.mark.asyncio
async def test_a_display_mode_solidworks_ignores() -> None:
    class Fixed:
        DisplayMode = property(lambda self: 5, lambda self, value: None)

    model = Model()
    model.ActiveView = Fixed()

    result = await Views(model).set_model_view(
        ModelViewParameters(display_mode="shaded")
    )

    assert "did not keep the view" in str(result.error)


@pytest.mark.asyncio
async def test_a_display_state_added_and_left() -> None:
    views = Views(Model())

    missing = await views.set_display_state("Glass")
    added = await views.set_display_state("Glass", create=True)
    back = await views.set_display_state("Default")

    assert "There are: Default." in str(missing.error)
    assert added.data is not None and back.data is not None
    assert added.data["display_state"] == "Glass"
    assert back.data["display_states"] == ["Default", "Glass"]


@pytest.mark.asyncio
async def test_a_display_state_solidworks_does_not_apply() -> None:
    model = Model()
    model.applies = False

    result = await Views(model).set_display_state("Glass", create=True)

    assert "did not keep the view" in str(result.error)


@pytest.mark.asyncio
@pytest.mark.parametrize("takes", [Plane, RefPlane])
async def test_a_section_by_feature_or_plane(takes: type) -> None:
    model = Model()
    model.takes = takes

    result = await Views(model).set_model_section(
        ModelSectionParameters(offset=5, reverse_direction=True)
    )

    assert result.data == {
        "section": True,
        "plane": "Front",
        "offset_mm": 5,
        "reverse_direction": True,
        "graphics_only": False,
    }
    assert (model.section.FirstOffset, model.section.ShowSectionCap) == (0.005, True)


@pytest.mark.asyncio
async def test_a_section_solidworks_can_only_draw() -> None:
    """Tangent to a hole, SolidWorks refuses the solid cut and still cuts the picture."""
    model = Model()
    model.solid_cut = False

    result = await Views(model).set_model_section(ModelSectionParameters(offset=5))

    assert result.data is not None and result.data["graphics_only"] is True


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", [1, 2])
@pytest.mark.parametrize("offset", [20, -50])
async def test_a_plane_that_misses_the_model(kind: int, offset: float) -> None:
    model = Model()
    model.kind = kind

    result = await Views(model).set_model_section(ModelSectionParameters(offset=offset))

    assert "doesn't cross the model" in str(result.error)
    assert (model.log, model.section) == ([], None)  # a section already on stays


@pytest.mark.asyncio
async def test_a_model_whose_box_is_not_read() -> None:
    model = Model()
    model.box = None

    result = await Views(model).set_model_section(ModelSectionParameters(offset=50))

    assert result.data is not None and result.data["section"] is True


@pytest.mark.asyncio
async def test_a_section_removed() -> None:
    model = Model()

    result = await Views(model).set_model_section(ModelSectionParameters(remove=True))

    assert (result.data, model.log) == ({"section": False}, ["whole"])


@pytest.mark.asyncio
async def test_sections_refused() -> None:
    model = Model()
    model.takes = int

    missing = await Views(model).set_model_section(ModelSectionParameters(plane="Nope"))
    assert model.log == []  # a section already on stays
    missed = await Views(model).set_model_section(ModelSectionParameters())

    assert "No plane named 'Nope'" in str(missing.error)
    assert "showed no section at 'Front'" in str(missed.error)


@pytest.mark.asyncio
async def test_a_drawing_is_refused() -> None:
    model = Model()
    model.kind = 3

    result = await Views(model).get_model_view()

    assert "needs a part or assembly document" in str(result.error)
