"""Modelled threads on fake COM objects shaped like SolidWorks 2026's (queue item 43).

Spec: tools/threads. The calls are the ones the probe of 2026-11-28 measured
(design.md of the modelled-threads change).
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from solidworks_mcp.adapters import sw_type_info
from solidworks_mcp.adapters.base import (
    AdapterResult,
    AdapterResultStatus,
    ThreadParameters,
)
from solidworks_mcp.adapters.solidworks import threads

METRIC = ["M6x1.0", "M8x1.25", "M8x1.0"]


class _Curve:
    def __init__(self, radius_m: float | None) -> None:
        self.radius = radius_m

    def IsCircle(self) -> bool:
        return self.radius is not None

    @property
    def CircleParams(self) -> Any:
        return (0, 0, 0, 0, 1, 0, self.radius) if self.radius else None


class _Model:
    def __init__(self, radius_m: float | None = 0.003, made: bool = True) -> None:
        self.edge = SimpleNamespace(
            GetCurve=lambda: _Curve(radius_m),
            GetClosestPointOn=lambda *point: (0.003, 0.025, 0, 0, 0),
        )
        self.edges = [self.edge]
        self.data = SimpleNamespace(InitializeThreadData=lambda: None)
        self.made = made
        self.FeatureManager = SimpleNamespace(
            CreateDefinition=lambda kind: self.data,
            CreateFeature=lambda data: (
                SimpleNamespace(Name="Thread1") if self.made else None
            ),
        )

    def GetBodies2(self, kind: int, visible_only: bool) -> list[Any]:
        return [SimpleNamespace(GetEdges=lambda: self.edges)]

    def ForceRebuild3(self, top_only: bool) -> bool:
        return True


class _Harness(threads.SolidWorksThreadsMixin):
    def __init__(self, model: Any, folder: str, names: Any = METRIC) -> None:
        self.currentModel = model
        self.swApp = SimpleNamespace(
            GetUserPreferenceStringValue=lambda pref: folder,
            GetConfigurationNames=lambda path: names,
        )

    def _attempt(self, operation: Any, default: Any = None) -> Any:
        try:
            return operation()
        except Exception:
            return default

    def _handle_com_operation(self, name: str, operation: Any) -> AdapterResult[Any]:
        try:
            data = operation()
        except Exception as e:  # mirrors PyWin32Adapter._handle_com_operation
            return AdapterResult(
                status=AdapterResultStatus.ERROR, error=f"Error in {name}: {e}"
            )
        return AdapterResult(status=AdapterResultStatus.SUCCESS, data=data)

    async def _measured(self, operation: str, build: Any, direction: int = 0) -> Any:
        assert direction == -1
        return self._handle_com_operation(operation, build)


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """A profile folder holding the four profiles; no flagging; an ISO library."""
    for name in ("Metric Die", "Metric Tap", "Inch Die", "Inch Tap"):
        (tmp_path / f"{name}.SLDLFP").write_text("")
    monkeypatch.setattr(sw_type_info, "flagged", lambda obj, *_: obj)
    library = SimpleNamespace(
        size_rows=lambda standard, table: [
            {"size": "M6", "dimensions": {"pitch": 1.0}},
            {"size": "M8", "dimensions": {"pitch": 1.25}},
        ]
    )
    monkeypatch.setattr(threads.hole_library, "find_library", lambda: library)
    return f";{tmp_path}"


def _params(**change: Any) -> ThreadParameters:
    values: dict[str, Any] = {"size": "M6x1.0", "edge_point": [3, 25, 0], "length": 12}
    values.update(change)
    return ThreadParameters(**values)


@pytest.mark.asyncio
async def test_metric_sizes_take_the_library_coarse_pitches(folder: str) -> None:
    result = await _Harness(_Model(), folder).list_thread_sizes("metric")

    assert result.data["profile"] == "Metric Die"
    assert [e["pitch_class"] for e in result.data["sizes"]] == [
        "coarse",
        "coarse",
        "fine",
    ]


@pytest.mark.asyncio
async def test_inch_sizes_go_by_the_list(folder: str) -> None:
    result = await _Harness(_Model(), folder, ["0.2500-20"]).list_thread_sizes("inch")

    assert result.data["sizes"][0]["pitch_class"] == "only"
    assert "25.4/TPI" in result.data["runout_basis"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("standard", "setting", "names", "words"),
    [
        ("din", None, METRIC, "standard must be"),
        ("metric", "", METRIC, "names no thread profile 'Metric Die'"),
        ("metric", None, None, "read no sizes"),
    ],
)
async def test_size_failures(
    folder: str, standard: str, setting: str | None, names: Any, words: str
) -> None:
    harness = _Harness(_Model(), folder if setting is None else setting, names)

    result = await harness.list_thread_sizes(standard)

    assert words in str(result.error)


@pytest.mark.asyncio
async def test_an_external_thread(folder: str) -> None:
    model = _Model()

    result = await _Harness(model, folder).create_thread(_params(hand="left"))

    assert result.data["name"] == "Thread1"
    assert result.data["edge_diameter_mm"] == 6.0
    assert result.data["turns"] == 12
    data = model.data
    assert (data.Type, data.Size, data.ThreadMethod, data.EndCondition) == (
        "Metric Die",
        "M6x1.0",
        0,
        0,
    )
    assert data.BlindDepth == pytest.approx(0.012)
    assert data.RightHanded is False
    # Two pitches outside the rod's end, the length still from the edge.
    assert (data.Offset, data.ReverseOffset, data.MaintainThreadLength) == (
        True,
        True,
        True,
    )
    assert data.OffsetDistance == pytest.approx(0.002)
    assert data.Edge is model.edge
    # A size the profile holds is built without overrides.
    assert result.data["override"] is None
    assert not hasattr(data, "DiameterOverride") and not hasattr(data, "PitchOverride")


@pytest.mark.asyncio
async def test_an_internal_thread_uses_the_tap(folder: str) -> None:
    model = _Model(radius_m=0.0025)
    far_rim = SimpleNamespace(GetClosestPointOn=lambda *point: (0.003, 0.015, 0, 0, 0))
    model.edges = [far_rim, model.edge]

    result = await _Harness(model, folder).create_thread(_params(kind="internal"))

    assert result.data["profile"] == "Metric Tap"
    assert model.data.Type == "Metric Tap"
    assert model.data.Edge is model.edge  # the rim at the point, not the far one


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("model", "params", "words"),
    [
        (_Model(), {"size": "M7"}, "No thread size"),
        (_Model(), {"size": "M6x3"}, "too coarse"),
        (_Model(), {"edge_point": [9, 9, 9]}, "No edge at"),
        (_Model(radius_m=None), {}, "is not a circle"),
        (_Model(radius_m=0.005), {}, "wants a rod of about 6 mm"),
        (_Model(made=False), {}, "SolidWorks made no thread"),
        (_Model(), {"length": -1}, "length must be greater than 0"),
    ],
)
async def test_thread_failures(
    folder: str, model: Any, params: dict[str, Any], words: str
) -> None:
    result = await _Harness(model, folder).create_thread(_params(**params))

    assert words in str(result.error)


@pytest.mark.asyncio
async def test_no_document(folder: str) -> None:
    result = await _Harness(None, folder).create_thread(_params())

    assert result.error == "No active model"


class _RunoutHarness(_Harness):
    """``create_thread`` with the runout's COM steps stubbed and recorded."""

    def __init__(self, model: Any, folder: str, made: bool = True) -> None:
        super().__init__(model, folder)
        self.made = made
        self.lead_made = True
        self.volumes: list[float | None] = [100.0, 98.5, 98.5, 98.0]
        self.calls: list[tuple[Any, ...]] = []
        self.deleted: list[str] = []

    def _volume_now(self) -> float | None:
        return self.volumes.pop(0)

    def _fade(self, *args: Any) -> dict[str, Any]:
        self.calls.append(("fade", *args[1:]))
        if not self.made:
            return {"error": "SolidWorks made no fade: x.", "features": ["3DSketch1"]}
        return {"style": "fade", "features": ["3DSketch1", "Cut-Sweep1"]}

    def _undercut(self, *args: Any) -> dict[str, Any]:
        self.calls.append(("undercut", *args[1:]))
        return {"style": "undercut_a", "features": ["Sketch2", "Cut-Revolve1"]}

    def _end_face(self, thread: Any, centre: Any, axis: Any) -> tuple[Any, Any]:
        return None, [0, -1, 0]

    def _lead_in(self, *args: Any) -> dict[str, Any]:
        self.calls.append(("lead_in", *args))
        if not self.lead_made:
            return {"error": "SolidWorks made no lead-in: x.", "features": ["Sketch3"]}
        return {"end_diameter_mm": 4.7, "features": ["Sketch3", "Cut-Revolve2"]}

    async def delete_feature(self, name: str) -> None:
        self.deleted.append(name)


@pytest.mark.asyncio
async def test_a_faded_thread_reports_its_runout(folder: str) -> None:
    harness = _RunoutHarness(_Model(), folder)

    result = await harness.create_thread(_params(runout="fade"))

    assert result.data["runout"]["volume_change"] == pytest.approx(-1.5)
    kind, start_axis, pitch, *_ = harness.calls[0]
    assert (kind, start_axis, pitch) == ("fade", ([0, 0, 0], [0, 1, 0]), 1.0)


@pytest.mark.asyncio
async def test_an_undercut_thread_gets_din_76_1_dimensions(folder: str) -> None:
    harness = _RunoutHarness(_Model(), folder)
    harness.volumes = [None, None]

    result = await harness.create_thread(_params(runout="undercut_a"))

    assert "volume_change" not in result.data["runout"]
    cut = harness.calls[0][2]
    assert (cut.diameter_mm, cut.width_mm, cut.radius_mm) == (4.4, 3.5, 0.5)


@pytest.mark.asyncio
async def test_a_runout_solidworks_does_not_build_removes_the_thread(
    folder: str,
) -> None:
    harness = _RunoutHarness(_Model(), folder, made=False)

    result = await harness.create_thread(_params(runout="fade"))

    assert harness.deleted == ["3DSketch1", "Thread1"]
    assert result.error == "SolidWorks made no fade: x. The thread was removed again."


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("params", "axis", "words"),
    [
        ({"runout": "undercut_a", "length": 3}, None, "3.5 mm wide"),
        (
            {"runout": "undercut_b"},
            ([0.01, 0.01, 0.01], [0, 1, 0]),
            "none of them holds",
        ),
        ({"runout": "undercut_a", "kind": "internal"}, None, "external metric"),
        ({"runout": "taper"}, None, "runout must be one of"),
    ],
)
async def test_an_undercut_that_cannot_be_built_builds_nothing(
    folder: str, params: dict[str, Any], axis: Any, words: str
) -> None:
    model = _Model()
    harness = _RunoutHarness(model, folder)
    if axis is not None:
        harness._thread_axis = lambda edge: axis  # type: ignore[method-assign]

    result = await harness.create_thread(_params(**params))

    assert words in str(result.error)
    assert not hasattr(model.data, "Edge")


@pytest.mark.asyncio
async def test_a_lead_in_is_made_last_pointing_into_the_thread(folder: str) -> None:
    harness = _RunoutHarness(_Model(), folder)

    result = await harness.create_thread(_params(runout="undercut_a", lead_in=True))

    assert [call[0] for call in harness.calls] == ["undercut", "lead_in"]
    _, inward, lead, diameter = harness.calls[1]
    assert inward == ([0, 0, 0], [0, -1, 0])
    assert (lead.end_diameter_mm, diameter) == (4.7, 6.0)
    assert result.data["lead_in"]["volume_change"] == pytest.approx(-0.5)


@pytest.mark.asyncio
async def test_a_lead_in_solidworks_does_not_build_removes_everything(
    folder: str,
) -> None:
    harness = _RunoutHarness(_Model(), folder)
    harness.lead_made = False

    result = await harness.create_thread(_params(runout="undercut_a", lead_in=True))

    assert harness.deleted == ["Sketch3", "Cut-Revolve1", "Sketch2", "Thread1"]
    assert result.error == (
        "SolidWorks made no lead-in: x. The thread was removed again."
    )


@pytest.mark.asyncio
async def test_no_lead_in_after_a_failed_runout(folder: str) -> None:
    harness = _RunoutHarness(_Model(), folder, made=False)

    await harness.create_thread(_params(runout="fade", lead_in=True))

    assert [call[0] for call in harness.calls] == ["fade"]
    assert harness.deleted == ["3DSketch1", "Thread1"]


@pytest.mark.asyncio
async def test_a_lead_in_alone_needs_a_main_plane(folder: str) -> None:
    model = _Model()
    harness = _RunoutHarness(model, folder)
    harness._thread_axis = lambda edge: ([0.01, 0.01, 0.01], [0, 1, 0])  # type: ignore[method-assign]

    result = await harness.create_thread(_params(lead_in=True))

    assert "none of them holds" in str(result.error)
    assert not hasattr(model.data, "Edge")


@pytest.mark.asyncio
async def test_a_size_the_profile_lacks_overrides_its_nearest(folder: str) -> None:
    model = _Model()

    result = await _Harness(model, folder).create_thread(_params(size="M6x0.75"))

    data = model.data
    assert data.Size == "M6x1.0"
    assert (data.DiameterOverride, data.PitchOverride) == (True, True)
    assert data.Diameter == pytest.approx(0.006)
    assert data.Pitch == pytest.approx(0.00075)
    assert result.data["size"] == "M6x0.75"
    assert result.data["override"] == {
        "base_size": "M6x1.0",
        "diameter_mm": 6.0,
        "pitch_mm": 0.75,
    }
    assert result.data["turns"] == 16
