"""The mock adapter's sketch listing, full definition and curves (queue item 46).

The mock draws nothing, so a listing is the ids the sketch tools gave out, and a
sketch always counts as fully defined.
"""

from __future__ import annotations

from typing import Any

from ..exceptions import InputRefused
from .base import (
    AdapterResult,
    AdapterResultStatus,
    EquationCurveParameters,
    ParabolaParameters,
)
from .sketch_rules import curve_ends


def _refused(reason: str) -> AdapterResult[Any]:
    """A refusal of bad input, as the real adapter gives it."""
    return AdapterResult(
        status=AdapterResultStatus.ERROR,
        error=reason,
        refused=True,
    )


class MockSketchExtrasMixin:
    """What ``solidworks.sketch_inspection`` and ``sketch_curves`` do, in memory."""

    _current_sketch: str | None
    _sketches: dict[str, Any]
    _sketch_entity_ids: set[str]
    _sketch_fixed: dict[str, list[str]]

    def _drawn(self, prefix: str, ends: list[list[float]]) -> AdapterResult[Any]:
        """A new curve, or the "No active sketch" error."""
        if not self._current_sketch:
            return AdapterResult(
                status=AdapterResultStatus.ERROR, error="No active sketch"
            )
        curve_id = f"{prefix}_{len(self._sketch_entity_ids) + 1}"
        self._sketch_entity_ids.add(curve_id)
        return AdapterResult(
            status=AdapterResultStatus.SUCCESS,
            data={"id": curve_id, "start": ends[0], "end": ends[1]},
        )

    async def list_sketch_entities(
        self, sketch_name: str | None = None
    ) -> AdapterResult[dict[str, Any]]:
        """The ids drawn so far, for the open sketch or a known one.

        Args:
            sketch_name: A sketch; None for the open one.

        Returns:
            AdapterResult[dict[str, Any]]: As the real adapter gives.
        """
        name = sketch_name or self._current_sketch
        if not name:
            return _refused("No sketch is open; give sketch_name to read a closed one.")
        if name not in self._sketches:
            return _refused(f"No sketch is called '{name}'.")
        return AdapterResult(
            status=AdapterResultStatus.SUCCESS,
            data={
                "sketch": name,
                "definition": "fully_defined",
                "entities": [{"id": i} for i in sorted(self._sketch_entity_ids)],
                "relations": [
                    {"type": "fix", "entities": [held]}
                    for held in self._sketch_fixed.get(name, [])
                ],
            },
        )

    async def sketch_fully_define(
        self, relations: bool = True, dimensions: bool = True
    ) -> AdapterResult[dict[str, Any]]:
        """Nothing to add: the open sketch is already defined.

        Args:
            relations: Ignored.
            dimensions: Ignored.

        Returns:
            AdapterResult[dict[str, Any]]: As the real adapter gives.
        """
        if not self._current_sketch:
            return AdapterResult(
                status=AdapterResultStatus.ERROR, error="No active sketch"
            )
        state = "fully_defined"
        fixed = list(self._sketch_fixed.get(str(self._current_sketch), []))
        return AdapterResult(
            status=AdapterResultStatus.SUCCESS,
            data={"before": state, "after": state, "added": [], "fixed": fixed},
        )

    async def add_parabola(
        self, params: ParabolaParameters
    ) -> AdapterResult[dict[str, Any]]:
        """A new id, with the ends asked for.

        Args:
            params: The parabola.

        Returns:
            AdapterResult[dict[str, Any]]: ``id``, ``start`` and ``end``.
        """
        return self._drawn("Parabola", [params.start, params.end])

    async def add_equation_curve(
        self, params: EquationCurveParameters
    ) -> AdapterResult[dict[str, Any]]:
        """A new id, with the ends the equation gives.

        Args:
            params: The curve.

        Returns:
            AdapterResult[dict[str, Any]]: ``id``, ``start`` and ``end``.
        """
        try:
            ends = curve_ends(params.x, params.y, params.t_start, params.t_end)
        except InputRefused as reason:
            return _refused(str(reason))
        return self._drawn("Curve", list(ends))
