"""Revolved and lofted cuts, domes, and deleting faces (queue item 47).

Each is judged by the part's volume (``_measured``): a cut must remove material
and a dome add it (a concave one remove it), or the feature is deleted again and
the call fails. ``InsertDome`` and ``InsertDeleteFace`` return no feature, so it is
found as the one that wasn't in the tree before.

Every call runs inside ``_handle_com_operation``, on the connect thread.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any, cast

from .. import sw_type_info
from ..base import (
    AdapterResult,
    CutLoftParameters,
    CutRevolveParameters,
    DeleteFacesParameters,
    DomeParameters,
    RevolveParameters,
)
from ..entity_ids import pick_reply
from .com_utils import flag
from .face_picks import find_face
from .features import (
    _BodyEntityPicker,
    _select_loft_inputs,
    _select_revolve_inputs,
    _tree_features,
)

#: ``swEndConditions_e.swEndCondBlind``: revolve by an angle.
_BLIND = 0
#: ``swFaceDeleteOption_e``: extend the faces around the gap, or fill it.
_PATCH, _FILL = 1, 2
#: The selection marks a face may be read by; SolidWorks's macros use both.
_FACE_MARKS = (0, 1)


def _made(adapter: Any, faces: list[Any], insert: Callable[[], Any]) -> str:
    """Select faces and insert a feature on them; the new feature's name.

    Raises:
        RuntimeError: SolidWorks made nothing.
    """
    picker = _BodyEntityPicker(adapter)
    before = {name for _, name in _tree_features(adapter)}
    for mark in _FACE_MARKS:
        for index, face in enumerate(faces):
            picker.select(face, index > 0, mark)
        insert()
        new = [name for _, name in _tree_features(adapter) if name not in before]
        if new:
            return new[-1]
    raise RuntimeError("SolidWorks made no feature from the picked faces.")


class SolidWorksSolidEditsMixin:
    """``create_cut_revolve``, ``create_cut_loft``, ``add_dome``, ``delete_faces``."""

    async def create_cut_revolve(
        self, params: CutRevolveParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Cut by turning a closed sketch about an axis.

        Args:
            params: The sketch, the axis and the angle.

        Returns:
            AdapterResult[dict[str, Any]]: ``name``, ``sketch``, ``angle`` and the
            volume before, after and change.
        """
        adapter: Any = self

        def build() -> dict[str, Any]:
            # Reading the volume clears the selection, so the sketch closed last
            # has to be named too.
            sketch = _select_revolve_inputs(
                adapter,
                RevolveParameters(
                    angle=params.angle,
                    sketch_name=params.sketch_name or adapter._last_sketch_name,
                    axis_entity=params.axis_entity,
                ),
            )
            turn = math.radians(params.angle)
            feature = adapter.currentModel.FeatureManager.FeatureRevolve2(
                True,  # SingleDir
                True,  # IsSolid
                False,  # IsThin
                True,  # IsCut
                params.reverse_direction,
                False,  # BothDirectionUpToSameEntity
                _BLIND,
                _BLIND,
                turn,
                0.0,
                False,  # OffsetReverse1
                False,  # OffsetReverse2
                0.0,
                0.0,
                0,  # ThinType
                0.0,
                0.0,
                False,  # Merge
                False,  # UseFeatScope
                True,  # UseAutoSelect
            )
            if not feature:
                raise RuntimeError(
                    f"SolidWorks cut nothing by turning '{sketch}'. The sketch must "
                    "be closed, on one side of the axis, and overlap the part."
                )
            return {"name": feature.Name, "sketch": sketch, "angle": params.angle}

        return cast(
            AdapterResult[dict[str, Any]],
            await adapter._measured("create_cut_revolve", build, direction=-1),
        )

    async def create_cut_loft(
        self, params: CutLoftParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Cut by lofting through closed sketches, in order.

        Args:
            params: The profiles and guide curves.

        Returns:
            AdapterResult[dict[str, Any]]: ``name``, ``profiles`` and the volume
            before, after and change.
        """
        adapter: Any = self

        def build() -> dict[str, Any]:
            _select_loft_inputs(adapter, params.profiles, params.guide_curves)
            feature = adapter.currentModel.FeatureManager.InsertCutBlend(
                False,  # Closed
                True,  # KeepTangency
                False,  # ForceNonRational
                1.0,  # TessToleranceFactor
                0,  # StartMatchingType
                0,  # EndMatchingType
                False,  # IsThinBody
                0.0,
                0.0,
                0,  # ThinType
                True,  # UseFeatScope
                True,  # UseAutoSelect
            )
            if not feature:
                raise RuntimeError(
                    "SolidWorks cut nothing between the profiles. Each must be "
                    "closed, on its own plane, and the loft must overlap the part."
                )
            return {"name": feature.Name, "profiles": params.profiles}

        return cast(
            AdapterResult[dict[str, Any]],
            await adapter._measured("create_cut_loft", build, direction=-1),
        )

    async def add_dome(self, params: DomeParameters) -> AdapterResult[dict[str, Any]]:
        """Dome a face.

        Args:
            params: The face, the height and which way.

        Returns:
            AdapterResult[dict[str, Any]]: ``name``, the face, ``height_mm``,
            ``concave`` and the volume before, after and change.
        """
        adapter: Any = self

        def build() -> dict[str, Any]:
            face = find_face(adapter, params.face_point)
            model = adapter.currentModel
            flag(adapter, model, "InsertDome")
            name = _made(
                adapter,
                [face],
                lambda: model.InsertDome(
                    params.height / 1000.0, params.concave, params.elliptical
                ),
            )
            return {
                "name": name,
                **pick_reply("face", params.face_point),
                "height_mm": params.height,
                "concave": params.concave,
            }

        direction = -1 if params.concave else 1
        return cast(
            AdapterResult[dict[str, Any]],
            await adapter._measured("add_dome", build, direction=direction),
        )

    async def delete_faces(
        self, params: DeleteFacesParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Delete faces and close the gap they leave.

        Args:
            params: The faces' ids, and how to close the gap.

        Returns:
            AdapterResult[dict[str, Any]]: ``name``, ``deleted`` and the volume
            before, after and change.
        """
        adapter: Any = self

        def build() -> dict[str, Any]:
            faces = [adapter.entity_by_id(i, "face") for i in params.faces]
            extension = sw_type_info.flagged(
                adapter.currentModel.Extension, "IModelDocExtension"
            )
            option = _FILL if params.fill else _PATCH
            name = _made(adapter, faces, lambda: extension.InsertDeleteFace(option))
            return {"name": name, "deleted": params.faces, "filled": params.fill}

        return cast(
            AdapterResult[dict[str, Any]],
            await adapter._measured("delete_faces", build),
        )
