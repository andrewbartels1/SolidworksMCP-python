"""Parabolas and equation curves (queue item 46). Spec: tools/sketch-curves."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from solidworks_mcp.adapters.solidworks import sketch_curves
from solidworks_mcp.adapters.solidworks.sketch_curves import SolidWorksSketchCurvesMixin

from ..sketch_extras_calls import PARABOLA, WAVE
from .appearance_fakes import Harness


def at(x: float, y: float) -> Any:
    """A sketch point, in mm."""
    return SimpleNamespace(X=x / 1000, Y=y / 1000)


class Scene(SolidWorksSketchCurvesMixin, Harness):
    """An open sketch whose curves come from ``draws``, one per call."""

    def __init__(self, *draws: Any) -> None:
        self.calls: list[tuple[Any, ...]] = []
        self.deleted = 0
        waiting = list(draws)

        def draw(*args: Any) -> Any:
            self.calls.append(args)
            return waiting.pop(0)

        def delete() -> None:
            self.deleted += 1

        super().__init__(
            SimpleNamespace(ClearSelection2=lambda every: None, EditDelete=delete)
        )
        self.currentSketchManager: Any = SimpleNamespace(
            CreateParabola=draw, CreateEquationSpline2=draw
        )

    def _register_sketch_entity(self, prefix: str, entity: Any) -> str:
        return f"{prefix}_1"


def curve(start: Any, end: Any) -> Any:
    """What SolidWorks drew, 25 mm long."""
    return SimpleNamespace(
        GetStartPoint2=lambda: start,
        GetEndPoint2=lambda: end,
        GetPoints2=lambda: (start, at(1, 1), end),
        GetLength=lambda: 0.025,
        Select4=lambda append, data: True,
    )


@pytest.fixture(autouse=True)
def plain_selection(monkeypatch: pytest.MonkeyPatch) -> None:
    """No selection manager."""
    monkeypatch.setattr(sketch_curves, "_select_data", lambda adapter: None)


@pytest.mark.asyncio
async def test_a_parabola() -> None:
    scene = Scene(curve(at(-10, 5), at(10, 5)), None)

    drawn = await scene.add_parabola(PARABOLA)
    refused = await scene.add_parabola(PARABOLA)

    assert drawn.data == {
        "id": "Parabola_1",
        "start": [-10, 5],
        "end": [10, 5],
        "length_mm": 25,
    }
    assert scene.calls[0] == (0, 0.005, 0, 0, 0, 0, -0.01, 0.005, 0, 0.01, 0.005, 0)
    assert "did not draw the parabola" in str(refused.error)


@pytest.mark.asyncio
async def test_a_wave_in_mm() -> None:
    scene = Scene(curve(at(0, 0), at(40, 4.9468)))

    result = await scene.add_equation_curve(WAVE)

    assert (result.data or {})["end"] == [40, 4.9468]
    assert scene.calls[0][:5] == ("t", "5*sin(t/5)", "", "0", "40")
    assert scene.deleted == 0


@pytest.mark.asyncio
async def test_a_wave_drawn_in_another_unit_is_drawn_again() -> None:
    """SolidWorks took the numbers as inches."""
    scene = Scene(
        curve(at(0, 0), at(40 * 25.4, 4.9468 * 25.4)), curve(at(0, 0), at(40, 4.9468))
    )

    result = await scene.add_equation_curve(WAVE)

    assert result.is_success and scene.deleted == 1
    assert scene.calls[1][0].startswith("(t)*0.03937")


@pytest.mark.asyncio
async def test_a_curve_that_is_still_wrong_is_removed() -> None:
    scene = Scene(curve(at(0, 0), at(0, 0)), curve(at(0, 0), at(1, 1)), None)

    wrong = await scene.add_equation_curve(WAVE)
    nothing = await scene.add_equation_curve(WAVE)
    scene.currentSketchManager = None
    none_open = await scene.add_equation_curve(WAVE)

    assert "from [0.0, 0.0] to [1.0, 1.0] mm, not from" in str(wrong.error)
    assert scene.deleted == 2
    assert "did not draw the curve" in str(nothing.error)
    assert none_open.error == "No active sketch"
