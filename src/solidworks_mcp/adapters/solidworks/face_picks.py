"""The face a point lies on, whatever the view (#290).

``SelectByID2`` picks a face along the current view: seen edge-on a face can't
be picked, and from behind another face is. These measure the distance from
the point to each face instead.

Call them inside ``_handle_com_operation``, on the connect thread.
"""

from __future__ import annotations

from typing import Any

from ...exceptions import InputRefused
from .. import sw_type_info
from ..entity_ids import Pick, pick_name
from .features import _PICK_TOLERANCE_M, _BodyEntityPicker


def find_face(adapter: Any, pick: Pick) -> Any:
    """The active part's face at a point, or with an id.

    Args:
        adapter: The connected adapter, with a part open.
        pick: ``[x, y, z]`` mm on the face, or its id.

    Returns:
        Any: The ``IFace2``, flagged. The selection is left alone.

    Raises:
        InputRefused: No face lies at the point, or the id names none.
    """
    if isinstance(pick, str):
        face = adapter.entity_by_id(pick, "face")
    else:
        # A face made since the last rebuild has no geometry yet.
        adapter._attempt(lambda: adapter.currentModel.ForceRebuild3(True))
        x, y, z = (float(v) / 1000.0 for v in pick)
        nearest = _BodyEntityPicker(adapter).nearest("GetFaces", (x, y, z))
        if nearest is None or nearest[1] > _PICK_TOLERANCE_M:
            away = "" if nearest is None else f" (nearest: {nearest[1] * 1000:.1f} mm)"
            raise InputRefused(
                f"No face at {list(pick)} mm{away}; give a point on the face's "
                "surface. list_faces gives one for each face."
            )
        face = nearest[0]
    return sw_type_info.flagged(face, "IFace2")


def find_flat_face(
    adapter: Any, point: list[float], face_id: str | None = None
) -> tuple[Any, list[float]]:
    """The flat face a point lies on, and its outward normal.

    Args:
        adapter: The connected adapter, with a part open.
        point: ``[x, y, z]`` mm on the face.
        face_id: Which face, when the point is on an edge two faces share.

    Returns:
        tuple[Any, list[float]]: The ``IFace2`` and its unit normal.

    Raises:
        InputRefused: No face there, the point is off the named face, or the
            face isn't flat.
    """
    face = find_face(adapter, face_id or point)
    if face_id:
        x, y, z = (float(v) / 1000.0 for v in point)
        away = _BodyEntityPicker(adapter).distance(face, (x, y, z))
        if away is None or away > _PICK_TOLERANCE_M:
            raise InputRefused(
                f"{list(point)} mm is not on {face_id}; give a point on that face."
            )
    normal = [round(float(c), 6) + 0.0 for c in face.Normal]
    if not any(normal):
        raise InputRefused(
            f"The face at {pick_name(face_id or point)} is not flat; give a "
            "point on a flat face."
        )
    return face, normal


def select_face(adapter: Any, face: Any, point: list[float] | None = None) -> None:
    """Select one face, as if picked at ``point``.

    Args:
        adapter: The connected adapter.
        face: The ``IFace2``.
        point: Where the pick landed, mm; some features are placed there.

    Raises:
        LookupError: SolidWorks would not select it.
    """
    at = None if point is None else [float(v) / 1000.0 for v in point]
    if not _BodyEntityPicker(adapter).select(face, False, 0, at):
        raise LookupError("SolidWorks would not select the face.")
