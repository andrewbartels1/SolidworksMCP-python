"""Reading a SolidWorks sketch back, and fully defining it (queue item 46).

A dispatch SolidWorks hands back is never the one it handed out before, so a
segment is matched to its id by its type and ``GetID()``. Points have numbers of
their own.

Every call runs inside ``_handle_com_operation``, on the connect thread.
"""

from __future__ import annotations

import math
from typing import Any, cast

from ...exceptions import InputRefused
from .. import sketch_rules as rules
from .. import sw_type_info
from ..base import AdapterResult, AdapterResultStatus
from .com_utils import as_list, flag
from .default_entities import entity_name
from .features import _null_callout
from .sketch import (
    _CONSTRAINED_STATES,
    _active_sketch,
    _constrained_status,
    _select_data,
    _sketch_origin_point,
)

_SEGMENT = ("GetType", "GetID", "GetLength", "GetName")
#: Where each type of segment has a point: what we call it, and its getter.
_ENDS = {"start": "GetStartPoint2", "end": "GetEndPoint2"}
_PLACES: dict[int, dict[str, str]] = {
    rules.LINE: _ENDS,
    rules.ARC: {**_ENDS, "center": "GetCenterPoint2"},
    rules.ELLIPSE: {
        **_ENDS,
        "center": "GetCenterPoint2",
        "major": "GetMajorPoint2",
        "minor": "GetMinorPoint2",
    },
    rules.PARABOLA: {**_ENDS, "focus": "GetFocalPoint2", "vertex": "GetApexPoint2"},
}
#: ``swSketchPointType_e``: a point drawn on its own, the origin, and one outside
#: the sketch.
_DRAWN, _ORIGIN, _EXTERNAL = 1, 8, 10
#: ``swSketchRelationEntityTypes_e``: a point, and the types that are segments.
_POINT_ENTITY = 2
_SEGMENT_ENTITIES = range(3, 8)
#: ``swSketchRelationFilterType_e.swAll``.
_ALL_RELATIONS = 0
_OUTSIDE = "something outside the sketch"

#: ``FullyDefineSketch``: every ``swSketchFullyDefineRelationType_e``, baseline
#: dimensions (``swAutodimScheme_e``), placed below (-1) and left (-1).
_EVERY_RELATION = 1023
_BASELINE = 1
_BELOW = _LEFT = -1
#: ``swAutodimMark_e``: the horizontal and the vertical datum.
_DATUM_MARK = 2 | 4

Key = tuple[int, ...]


def point_mm(point: Any) -> list[float]:
    """A sketch point in sketch mm."""
    return [round(float(c) * 1000, 4) + 0.0 for c in (point.X, point.Y)]


class SketchReader:
    """One sketch's entities, relations and state.

    Args:
        adapter: The connected adapter.
        sketch: The ``ISketch``.
        ids: The ids the open sketch's entities have; new ones are added. None for
            a closed sketch, whose entities go by SolidWorks's names.
    """

    def __init__(self, adapter: Any, sketch: Any, ids: dict[str, Any] | None) -> None:
        self._adapter = adapter
        self._sketch = sw_type_info.flagged(sketch, "ISketch")
        self._open = ids is not None
        self._own: dict[Key, str] = {}
        self._groups: dict[Key, str] = {}
        for entity_id, known in (ids or {}).items():
            # A rectangle or polygon is one id for several segments.
            names = self._groups if isinstance(known, (list, tuple)) else self._own
            for member in as_list(known):
                # Relations and dimensions have ids too, but no GetID.
                key = adapter._attempt(lambda m=member: self._key(m), default=None)
                if key is not None:
                    names[key] = entity_id
        self._labels: dict[Key, str] = {}

    def _key(self, entity: Any) -> Key:
        """What a segment or point is known by in this sketch."""
        flag(self._adapter, entity, *_SEGMENT)
        kind = self._adapter._attempt(lambda: int(entity.GetType()), default=-1)
        return (kind, *(int(part) for part in as_list(entity.GetID())))

    @property
    def state(self) -> str:
        """``fully_defined``, ``under_defined``, ``over_defined``, ..."""
        status = _constrained_status(self._adapter, self._sketch)
        return str(status["definition_state"]) if status else "unknown"

    def entities(self) -> list[dict[str, Any]]:
        """Every segment, then every point drawn on its own."""
        segments = [self._segment(s) for s in as_list(self._sketch.GetSketchSegments())]
        points = [
            self._loose(point)
            for point in as_list(self._sketch.GetSketchPoints2())
            if int(point.Type) == _DRAWN and self._key(point) not in self._labels
        ]
        return segments + points

    def relations(self) -> list[dict[str, Any]]:
        """Every relation and dimension; call :meth:`entities` first for names."""
        manager = sw_type_info.flagged(
            self._sketch.RelationManager, "ISketchRelationManager"
        )
        return [
            self._relation(r) for r in as_list(manager.GetRelations(_ALL_RELATIONS))
        ]

    def _name(self, entity: Any, prefix: str) -> dict[str, Any]:
        """An entity's ``id`` in the open sketch, given one if it has none."""
        key = self._key(entity)
        if self._open and key not in self._own:
            self._own[key] = self._adapter._register_sketch_entity(prefix, entity)
        own = self._own.get(key)
        label = own or str(entity.GetName())
        self._labels[key] = label
        name = {"id" if own else "name": label}
        if key in self._groups:
            name["part_of"] = self._groups[key]
        return name

    def _segment(self, segment: Any) -> dict[str, Any]:
        """One line, arc or curve."""
        flag(self._adapter, segment, *_SEGMENT)
        kind = int(segment.GetType())
        word = rules.SEGMENT_TYPES.get(kind, f"type {kind}")
        row = {**self._name(segment, word.capitalize()), "type": word}
        label = self._labels[self._key(segment)]
        places = {}
        for place, point in self._points(kind, segment).items():
            # Lines that share an end share its point: the first one names it.
            self._labels.setdefault(self._key(point), f"{label}.{place}")
            places[place] = point_mm(point)
        if places and places["start"] == places["end"]:
            places = {k: v for k, v in places.items() if k not in _ENDS}
            row["closed"] = True
        row.update(places)
        if kind == rules.ARC:
            flag(self._adapter, segment, "GetRadius")
            row["radius_mm"] = round(segment.GetRadius() * 1000, 4)
        if kind != rules.TEXT:
            row["length_mm"] = round(segment.GetLength() * 1000, 4)
        row["construction"] = bool(segment.ConstructionGeometry)
        return {**row, "definition": self._definition(segment)}

    def _points(self, kind: int, segment: Any) -> dict[str, Any]:
        """A segment's own points, by what they are."""
        if kind == rules.SPLINE:
            flag(self._adapter, segment, "GetPoints2")
            through = as_list(segment.GetPoints2())
            return {"start": through[0], "end": through[-1]}
        getters = _PLACES.get(kind, {})
        flag(self._adapter, segment, *getters.values())
        return {place: getattr(segment, getter)() for place, getter in getters.items()}

    def _loose(self, point: Any) -> dict[str, Any]:
        """A point drawn on its own."""
        # A closed sketch's points have no name to go by.
        name = self._name(point, "Point") if self._open else {}
        return {
            **name,
            "type": "point",
            "at": point_mm(point),
            "definition": self._definition(point),
        }

    def _definition(self, entity: Any) -> str:
        """Whether one entity is defined, from its ``swConstrainedStatus_e``."""
        return _CONSTRAINED_STATES.get(int(entity.Status), ("unknown", None))[0]

    def _relation(self, relation: Any) -> dict[str, Any]:
        """One relation: its type, what it ties together, and its dimension."""
        sw_type_info.flagged(relation, "ISketchRelation")
        kind = int(relation.GetRelationType())
        entities = zip(
            as_list(relation.GetEntities()),
            as_list(relation.GetEntitiesType()),
            strict=False,
        )
        row: dict[str, Any] = {
            "type": rules.relation_name(kind),
            "entities": [self._label(entity, int(what)) for entity, what in entities],
        }
        shown = relation.GetDisplayDimension()
        if shown is not None:
            flag(self._adapter, shown, "GetDimension2")
            dimension = shown.GetDimension2(0)
            value = float(dimension.SystemValue)
            row["dimension"] = str(dimension.FullName)
            if kind == rules.ANGLE:
                row["value_deg"] = round(math.degrees(value), 4)
            else:
                row["value_mm"] = round(value * 1000, 4)
        return row

    def _label(self, entity: Any, what: int) -> str:
        """What a relation's entity is called in the listing."""
        if what == _POINT_ENTITY:
            kind = int(entity.Type)
            if kind in (_ORIGIN, _EXTERNAL):
                return "origin" if kind == _ORIGIN else _OUTSIDE
            return self._labels.get(self._key(entity), f"point at {point_mm(entity)}")
        if what in _SEGMENT_ENTITIES:
            return self._labels.get(self._key(entity), _OUTSIDE)
        return _OUTSIDE


def _sketch_to_read(adapter: Any, name: str | None) -> tuple[SketchReader, str]:
    """The open sketch, or the one named, and its name.

    Raises:
        InputRefused: No sketch is open, or none has that name.
    """
    last = adapter._last_sketch_name
    if adapter.currentSketchManager and name in (None, last):
        sketch = _active_sketch(adapter)
        return SketchReader(adapter, sketch, adapter._sketch_entities), str(last)
    if not name:
        raise InputRefused("No sketch is open; give sketch_name to read a closed one.")
    feature = adapter._attempt(
        lambda: adapter.currentModel.FeatureByName(name), default=None
    )
    if feature is None:
        raise InputRefused(f"No sketch is called '{name}'.")
    flag(adapter, feature, "GetTypeName2", "GetSpecificFeature2")
    if "ProfileFeature" not in str(feature.GetTypeName2()):
        raise InputRefused(f"'{name}' is not a sketch.")
    return SketchReader(adapter, feature.GetSpecificFeature2(), None), name


def _mark_origin(adapter: Any) -> None:
    """Select the origin as the horizontal and the vertical datum.

    Raises:
        RuntimeError: SolidWorks did not select it.
    """
    extension = sw_type_info.flagged(
        adapter.currentModel.Extension, "IModelDocExtension"
    )
    name = f"Point1@{entity_name(adapter, 'Origin')}"
    place = (0.0, 0.0, 0.0, False, _DATUM_MARK, _null_callout(), 0)
    if extension.SelectByID2(name, "EXTSKETCHPOINT", *place):
        return
    # "Point1" is translated on other languages; the point itself isn't.
    origin = _sketch_origin_point(adapter)
    flag(adapter, origin, "Select4")
    if not origin.Select4(False, _select_data(adapter, _DATUM_MARK)):
        raise RuntimeError("SolidWorks did not select the origin to measure from.")


def _define(adapter: Any, relations: bool, dimensions: bool) -> int:
    """Run ``FullyDefineSketch`` from the origin; its ``swAutodimStatus_e``.

    The datums are the marked selection. Given the origin point as an object,
    SolidWorks 2026 reports success but measures from a corner of the sketch.
    """
    model, manager = adapter.currentModel, adapter.currentSketchManager
    flag(adapter, model, "ClearSelection2", "GraphicsRedraw2")
    flag(adapter, manager, "FullyDefineSketch")
    model.ClearSelection2(True)
    _mark_origin(adapter)
    marked = _null_callout()
    places = (_BASELINE, marked, _BASELINE, marked, _BELOW, _LEFT)
    status = int(
        manager.FullyDefineSketch(True, relations, _EVERY_RELATION, dimensions, *places)
    )
    model.ClearSelection2(True)
    # Or the lines can stay blue on screen.
    adapter._attempt(lambda: model.GraphicsRedraw2())
    return status


class SolidWorksSketchInspectionMixin:
    """``list_sketch_entities`` and ``sketch_fully_define``."""

    async def list_sketch_entities(
        self, sketch_name: str | None = None
    ) -> AdapterResult[dict[str, Any]]:
        """The open sketch's entities and relations, or a named sketch's.

        Args:
            sketch_name: A closed sketch; None for the open one.

        Returns:
            AdapterResult[dict[str, Any]]: ``sketch``, ``definition``,
            ``entities`` and ``relations``.
        """
        adapter: Any = self
        if not adapter.currentModel:
            return AdapterResult(
                status=AdapterResultStatus.ERROR, error="No active model"
            )

        def read() -> dict[str, Any]:
            reader, name = _sketch_to_read(adapter, sketch_name)
            return {
                "sketch": name,
                "definition": reader.state,
                "entities": reader.entities(),
                "relations": reader.relations(),
            }

        return cast(
            AdapterResult[dict[str, Any]],
            adapter._handle_com_operation("list_sketch_entities", read),
        )

    async def sketch_fully_define(
        self, relations: bool = True, dimensions: bool = True
    ) -> AdapterResult[dict[str, Any]]:
        """Add what the open sketch lacks to be fully defined.

        Args:
            relations: Add relations.
            dimensions: Add dimensions, measured from the origin.

        Returns:
            AdapterResult[dict[str, Any]]: The state ``before`` and ``after``,
            the relations and dimensions ``added``, and what a Fix holds, ``fixed``.
        """
        adapter: Any = self
        if not adapter.currentSketchManager:
            return AdapterResult(
                status=AdapterResultStatus.ERROR, error="No active sketch"
            )

        def look() -> tuple[str, list[dict[str, Any]]]:
            reader, _ = _sketch_to_read(adapter, None)
            reader.entities()
            return reader.state, reader.relations()

        def run() -> dict[str, Any]:
            before, had = look()
            if before == "fully_defined":
                fixed = rules.fixed_entities(had)
                return {"before": before, "after": before, "added": [], "fixed": fixed}
            status = _define(adapter, relations, dimensions)
            if status:
                why = rules.FULLY_DEFINE_FAILURES.get(status, f"status {status}")
                raise RuntimeError(f"SolidWorks did not define the sketch: {why}.")
            after, has = look()
            added = [row for row in has if row not in had]
            fixed = rules.fixed_entities(has)
            return {"before": before, "after": after, "added": added, "fixed": fixed}

        return cast(
            AdapterResult[dict[str, Any]],
            adapter._handle_com_operation("sketch_fully_define", run),
        )
