"""One call of each sketch-extras method (queue item 46), shared by the layer tests."""

from __future__ import annotations

from typing import Any

from solidworks_mcp.adapters.base import EquationCurveParameters, ParabolaParameters

from .body_calls import recorder_for

PARABOLA = ParabolaParameters(focus=[0, 5], vertex=[0, 0], start=[-10, 5], end=[10, 5])
WAVE = EquationCurveParameters(x="t", y="5*sin(t/5)", t_start=0, t_end=40)
CALLS: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = [
    ("list_sketch_entities", ("Sketch1",), {}),
    ("sketch_fully_define", (True, False), {}),
    ("add_parabola", (PARABOLA,), {}),
    ("add_equation_curve", (WAVE,), {}),
]

IDS = [call[0] for call in CALLS]


def recorder() -> Any:
    """A mock adapter whose sketch-extras methods record their arguments."""
    return recorder_for(IDS)
