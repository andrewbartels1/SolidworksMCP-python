"""A modelled thread runout on SolidWorks: a fade or a DIN 76-1 undercut.

Measured on SolidWorks 2026 (design.md of the ``modelled-threads`` change,
decisions 8 to 12):

- the Thread feature has two planar faces, one at each end of its groove;
  the one farther along the axis from the start edge is the thread's end;
- the fade: a 3D sketch arc from that face's centre, tangent to the helix
  and leaving the material, swept as a cut with the face as the profile
  (mark 1) and the sketch as the path (mark 4) by ``InsertCutSwept5``;
- the undercut: its outline sketched on the main plane that holds the
  thread's axis, with a centreline on the axis, revolved as a cut by
  ``FeatureRevolve2``.

Every step runs inside ``create_thread``'s build, on the COM thread.
"""

from __future__ import annotations

import math
from typing import Any

from ...exceptions import InputRefused
from .. import runout_rules, sw_type_info
from .com_utils import as_list, double_array
from .default_entities import entity_name
from .features import _null_callout

#: Selection marks ``InsertCutSwept5`` reads: the profile, then the path.
_MARK_PROFILE = 1
_MARK_PATH = 4
#: Tolerance for an axis lying in a main plane, metres.
_IN_PLANE = 1e-7

Vector = list[float]


def _unit(v: Vector) -> Vector:
    length = math.sqrt(sum(c * c for c in v))
    return [c / length for c in v]


def _dot(a: Vector, b: Vector) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def _along(p: Vector, a: Vector, k: float) -> Vector:
    return [pc + ac * k for pc, ac in zip(p, a, strict=True)]


def main_plane(centre: Vector, axis: Vector) -> tuple[str, Vector]:
    """The main plane holding an axis line, and the radial direction in it.

    Args:
        centre: A point on the axis, metres.
        axis: The axis direction, a unit vector.

    Returns:
        tuple: ``Front``, ``Top`` or ``Right``, and a unit vector in that
        plane square to the axis.

    Raises:
        InputRefused: No main plane holds the axis.
    """
    x, y, z = axis
    planes = (
        ("Front", 2, [-y, x, 0.0]),
        ("Top", 1, [-z, 0.0, x]),
        ("Right", 0, [0.0, -z, y]),
    )
    for name, index, radial in planes:
        if abs(axis[index]) < _IN_PLANE and abs(centre[index]) < _IN_PLANE:
            return name, _unit(radial)
    raise InputRefused(
        "The undercut is sketched on the Front, Top or Right Plane, and none of "
        "them holds this thread's axis; use runout 'fade', or model the part "
        "with the thread's axis on a main plane."
    )


class SolidWorksThreadRunoutMixin:
    """The fade and the undercut that end a ``create_thread`` thread."""

    def _thread_axis(self, edge: Any) -> tuple[Vector, Vector]:
        """The start edge's centre (m) and its circle's axis (unit)."""
        adapter: Any = self
        curve = sw_type_info.flagged(
            adapter._attempt(lambda: edge.GetCurve()), "ICurve"
        )
        circle = [float(v) for v in adapter._attempt(lambda: curve.CircleParams)]
        return circle[:3], _unit(circle[3:6])

    def _volume_now(self) -> float | None:
        """The part's volume in mm³ now, or None unread."""
        adapter: Any = self
        extension = sw_type_info.flagged(
            adapter.currentModel.Extension, "IModelDocExtension"
        )
        mass = adapter._attempt(lambda: extension.CreateMassProperty(), default=None)
        volume = adapter._attempt(lambda: mass.Volume, default=None)
        return float(volume) * 1e9 if volume is not None else None

    def _end_face(
        self, thread: Any, centre: Vector, axis: Vector
    ) -> tuple[Any, Vector]:
        """The thread's end face, and the axis turned to point at it.

        Raises:
            RuntimeError: The thread has no planar end face.
        """
        adapter: Any = self
        feature = sw_type_info.flagged(thread, "IFeature")
        best: tuple[float, Any] | None = None
        for raw in as_list(adapter._attempt(lambda: feature.GetFaces(), default=[])):
            face = sw_type_info.flagged(raw, "IFace2")
            surface = sw_type_info.flagged(face.GetSurface(), "ISurface")
            if not surface.IsPlane():
                continue
            box = [float(v) for v in face.GetBox()]
            middle = [(box[i] + box[i + 3]) / 2 for i in range(3)]
            reach = _dot([m - c for m, c in zip(middle, centre, strict=True)], axis)
            if best is None or abs(reach) > abs(best[0]):
                best = (reach, face)
        if best is None:
            raise RuntimeError("The thread has no planar end face to run out from.")
        return best[1], axis if best[0] > 0 else [-c for c in axis]

    def _last_feature_name(self) -> str:
        adapter: Any = self
        last = adapter.currentModel.FeatureByPositionReverse(0)
        return str(sw_type_info.flagged(last, "IFeature").Name)

    def _fade(
        self,
        thread: Any,
        start_axis: tuple[Vector, Vector],
        pitch_mm: float,
        kind: str,
        diameter_mm: float,
    ) -> dict[str, Any]:
        """Sweep the thread's end face out of the material over x1.

        Args:
            thread: The Thread feature.
            start_axis: Its start edge's centre (m) and axis, read before the
                thread replaced the edge.
            pitch_mm: The pitch.
            kind: ``external`` or ``internal``.
            diameter_mm: The start edge's diameter.

        Returns:
            dict[str, Any]: The fade's style, arc and the features it made.

        On failure the dict has ``error`` and the sketch it made, for the
        caller to remove with the thread.
        """
        adapter: Any = self
        model = adapter.currentModel
        centre, axis = start_axis
        face, axis = self._end_face(thread, centre, axis)
        box = [float(v) for v in face.GetBox()]
        start = [(box[i] + box[i + 3]) / 2 for i in range(3)]
        normal = [float(v) for v in face.Normal]
        lead = math.atan(pitch_mm / (math.pi * diameter_mm))
        tangent = _unit(
            [
                -n * math.cos(lead) + a * math.sin(lead)
                for n, a in zip(normal, axis, strict=True)
            ]
        )
        offset = [s - c for s, c in zip(start, centre, strict=True)]
        radial = _unit(_along(offset, axis, -_dot(offset, axis)))
        out = radial if kind == "external" else [-c for c in radial]
        arc = runout_rules.fade_arc(pitch_mm)
        radius = arc["radius_mm"] / 1000.0

        def at(turn: float) -> Vector:
            ahead = radius * math.sin(turn)
            up = radius * (1 - math.cos(turn))
            return [
                s + ahead * t + up * o
                for s, t, o in zip(start, tangent, out, strict=True)
            ]

        turn = math.radians(arc["turn_deg"])
        sketches = model.SketchManager
        sketches.Insert3DSketch(True)
        sketches.AddToDB = True
        sketches.Create3PointArc(*start, *at(turn), *at(turn / 2))
        sketches.AddToDB = False
        sketches.Insert3DSketch(True)
        path = self._last_feature_name()

        adapter._attempt(lambda: model.ClearSelection2(True), default=None)
        selection = sw_type_info.flagged(model.SelectionManager, "ISelectionMgr")
        data = selection.CreateSelectData()
        data.Mark = _MARK_PROFILE
        sw_type_info.flagged(face, "IEntity").Select4(False, data)
        extension = sw_type_info.flagged(model.Extension, "IModelDocExtension")
        extension.SelectByID2(
            path, "SKETCH", 0.0, 0.0, 0.0, True, _MARK_PATH, _null_callout(), 0
        )
        sweep = model.FeatureManager.InsertCutSwept5(
            False, False, 0, False, False, 0, 0, False, 0.0, 0.0, 0, 0,
            True, True, 0.0, True, False, False, False, False, 0.0, 0,
        )  # fmt: skip
        adapter._attempt(lambda: model.ClearSelection2(True), default=None)
        if sweep is None:
            return {
                "error": f"SolidWorks made no fade: the swept cut along {path} "
                "from the thread's end face failed.",
                "features": [path],
            }
        return {
            "style": "fade",
            "basis": f"{runout_rules.BASIS} (x1)",
            **arc,
            "features": [path, str(sw_type_info.flagged(sweep, "IFeature").Name)],
        }

    def _undercut(
        self,
        thread: Any,
        start_axis: tuple[Vector, Vector],
        cut: runout_rules.Undercut,
        diameter_mm: float,
        length_mm: float,
    ) -> dict[str, Any]:
        """Revolve a DIN 76-1 undercut at the thread's end.

        Args:
            thread: The Thread feature.
            start_axis: Its start edge's centre (m) and axis.
            cut: The undercut's dimensions.
            diameter_mm: The thread's major diameter.
            length_mm: The thread's length: the shoulder side is this far
                from the start edge.

        Returns:
            dict[str, Any]: The undercut's dimensions and the features it made.

        On failure the dict has ``error`` and the sketch it made, for the
        caller to remove with the thread.

        Raises:
            InputRefused: No main plane holds the axis.
        """
        adapter: Any = self
        model = adapter.currentModel
        centre, axis = start_axis
        plane, radial = main_plane(centre, axis)
        # The axis from the start edge towards the thread's end face.
        _, axis = self._end_face(thread, centre, axis)
        shoulder = _along(centre, axis, length_mm / 1000.0)
        points, middle = runout_rules.undercut_profile(cut, diameter_mm)

        def model_point(radius_mm: float, back_mm: float) -> Vector:
            p = _along(shoulder, axis, -back_mm / 1000.0)
            return _along(p, radial, radius_mm / 1000.0)

        extension = sw_type_info.flagged(model.Extension, "IModelDocExtension")
        adapter._attempt(lambda: model.ClearSelection2(True), default=None)
        extension.SelectByID2(
            entity_name(adapter, plane), "PLANE", 0.0, 0.0, 0.0, False, 0,
            _null_callout(), 0,
        )  # fmt: skip
        sketches = model.SketchManager
        sketches.InsertSketch(True)
        sketch = sw_type_info.flagged(sketches.ActiveSketch, "ISketch")
        app = sw_type_info.flagged(adapter.swApp, "ISldWorks")
        maths = sw_type_info.flagged(app.GetMathUtility(), "IMathUtility")
        to_sketch = sketch.ModelToSketchTransform

        def flat(p: Vector) -> Vector:
            point = sw_type_info.flagged(
                maths.CreatePoint(double_array(p)), "IMathPoint"
            )
            moved = sw_type_info.flagged(
                point.MultiplyTransform(to_sketch), "IMathPoint"
            )
            return [float(v) for v in as_list(moved.ArrayData)[:3]]

        corners = [flat(model_point(r, b)) for r, b in points]
        sketches.AddToDB = True
        sketches.CreateLine(*corners[0], *corners[1])
        r = cut.radius_mm
        bend = [middle[0] - r / math.sqrt(2), middle[1] - r / math.sqrt(2)]
        sketches.Create3PointArc(*corners[1], *corners[2], *flat(model_point(*bend)))
        for a, b in ((2, 3), (3, 4), (4, 5), (5, 0)):
            sketches.CreateLine(*corners[a], *corners[b])
        sketches.CreateCenterLine(*flat(centre), *flat(_along(centre, axis, 0.01)))
        sketches.AddToDB = False
        sketches.InsertSketch(True)
        name = self._last_feature_name()

        adapter._attempt(lambda: model.ClearSelection2(True), default=None)
        extension.SelectByID2(
            name, "SKETCH", 0.0, 0.0, 0.0, False, 0, _null_callout(), 0
        )
        revolve = model.FeatureManager.FeatureRevolve2(
            True, True, False, True, False, False, 0, 0, 2 * math.pi, 0.0,
            False, False, 0.0, 0.0, 0, 0.0, 0.0, True, False, True,
        )  # fmt: skip
        adapter._attempt(lambda: model.ClearSelection2(True), default=None)
        if revolve is None:
            return {
                "error": f"SolidWorks made no undercut: the revolved cut of {name} "
                "failed.",
                "features": [name],
            }
        return {
            **runout_rules.undercut_reply(cut),
            "plane": plane,
            "full_thread_mm": round(length_mm - cut.width_mm, 4),
            "features": [name, str(sw_type_info.flagged(revolve, "IFeature").Name)],
        }
