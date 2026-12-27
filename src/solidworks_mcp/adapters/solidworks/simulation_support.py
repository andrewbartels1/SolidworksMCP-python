"""What the stress modules use from the rest of the adapter.

The ``simulation*.py`` modules are adapted from Anoymoboy's
SolidworksMCP-python (MIT; see ``simulation.py``). Their few outside helpers
are answered here by ours, so the ported code stays as the author measured it.
"""

from __future__ import annotations

import ntpath
import os
from collections.abc import Callable
from typing import Any, cast

from ...exceptions import InputRefused
from .. import topology_rules
from .com_utils import as_list, flag, strip_op_prefix
from .dialog_watch import DialogWatch
from .documentation import _library_files, _material_entry
from .face_selection import FaceEdgeSelector
from .io import _bodies_volume_mm3, _extreme_point_box, _solid_bodies, _sw_type_info
from .topology import TopologyReader

_PA_PER_MPA = 1e6
#: What ``LoadAddIn`` gives for an add-in loaded now, or before (Anoymoboy's
#: motion_study.py @ 510c944f)
LOADED = (0, 2)
#: Seconds an "authorization failed" box may wait before it is answered.
_REFUSAL_BOX_S = 5.0
#: ``swLicenseType_e``: SOLIDWORKS for Makers
_MAKERS = 8
#: Processes of SolidWorks that refused an add-in. Loading one again there hung
#: ``LoadAddIn`` once and crashed SolidWorks once (2027 SP0).
_refused_in: set[int] = set()


def _process(adapter: Any) -> int | None:
    """The connected SolidWorks's process ID."""
    app = adapter.swApp
    flag(adapter, app, "GetProcessID", "GetCurrentLicenseType")
    return cast("int | None", adapter._attempt(lambda: int(app.GetProcessID())))


def addin_refusal(adapter: Any) -> str | None:
    """Why no licensed add-in may be loaded, read without loading one.

    Args:
        adapter: The connected adapter.

    Returns:
        str | None: The reason, or None when loading may be tried.
    """
    if _process(adapter) in _refused_in:
        return (
            "its licence was refused, and trying again can crash SolidWorks. With "
            "another licence, restart SolidWorks first"
        )
    if adapter._attempt(lambda: adapter.swApp.GetCurrentLicenseType()) == _MAKERS:
        return "SOLIDWORKS for Makers doesn't include it"
    return None


def load_addin(adapter: Any, *place: str) -> tuple[str, Any]:
    """Load an add-in from SolidWorks's own folder.

    A licence that refuses it opens an "authorization failed" box, and
    ``LoadAddIn`` doesn't return until that is answered (SolidWorks 2027), so
    the macro tool's watch answers it. Ask ``addin_refusal`` first: a second try
    can crash SolidWorks.

    Args:
        adapter: The connected adapter.
        *place: The DLL, by its folders below SolidWorks's own.

    Returns:
        tuple[str, Any]: The DLL's path, and what ``LoadAddIn`` gave: 0 loaded,
        2 loaded before, None when it raised.
    """
    app = adapter.swApp
    flag(adapter, app, "LoadAddIn", "GetExecutablePath")
    path = str(adapter._attempt(lambda: app.GetExecutablePath()) or "")
    folder = ntpath.dirname(path) if path.lower().endswith(".exe") else path
    dll = ntpath.join(folder, *place)
    pid = _process(adapter)
    if pid is None:
        return dll, None
    with DialogWatch(pid, _REFUSAL_BOX_S) as watch:
        code = adapter._attempt(lambda: app.LoadAddIn(dll))
    # Simulation gives 0 although its box said "authorization failed".
    if code not in LOADED or any(box.text for box in watch.seen):
        _refused_in.add(pid)
    return dll, code


def run_clean(adapter: Any, operation_name: str, operation: Callable[[], Any]) -> Any:
    """Run ``operation`` in the COM boundary, its refusals as plain sentences.

    The ported code raises ``ValueError`` and ``LookupError`` for what the
    caller can put right, so they count as refused input here.

    Args:
        adapter: The connected adapter.
        operation_name: The operation, for the log and the settle pause.
        operation: What to run.

    Returns:
        AdapterResult: The operation's result.
    """

    def checked() -> Any:
        try:
            return operation()
        except InputRefused:
            raise
        except (ValueError, LookupError) as exc:
            raise InputRefused(str(exc)) from exc

    result = adapter._handle_com_operation(operation_name, checked)
    if not result.is_success:
        result.error = strip_op_prefix(result.error, operation_name)
    return result


class FaceInspector:
    """Name the open part's faces by the ids ``list_faces`` gives.

    Args:
        adapter: The connected adapter.
    """

    def __init__(self, adapter: Any) -> None:
        self._adapter = adapter
        self._reader: TopologyReader | None = None

    def resolve(self, face_id: str) -> Any:
        """The ``IFace2`` an id names.

        Raises:
            InputRefused: It names no face, or one that is gone.
        """
        return FaceEdgeSelector(self._adapter).face_by_id(face_id).handle

    def summary(self, face: Any) -> dict[str, Any]:
        """A face's ``face_id``, ``surface`` and ``area_mm2``.

        ``face_id`` is None on an assembly, where ids name nothing.
        """
        flag(self._adapter, face, "GetSurface", "GetArea")
        surface = face.GetSurface()
        flag(self._adapter, surface, "Identity")
        return {
            "face_id": self._adapter._attempt(lambda: self._id(face)),
            "surface": topology_rules.face_type(surface.Identity()),
            "area_mm2": round(float(face.GetArea()) * 1e6, 4),
        }

    def describe_one(self, face_id: str) -> dict[str, Any]:
        """A face's ``surface`` and, on a cylinder, its axis."""
        surface = self.resolve(face_id).GetSurface()
        flag(self._adapter, surface, "Identity")
        kind = topology_rules.face_type(surface.Identity())
        row = {"face_id": face_id, "surface": kind}
        if kind == "cylinder":
            fields = topology_rules.surface_fields(
                kind, as_list(surface.CylinderParams)
            )
            row |= {key: fields[key] for key in ("axis_point_mm", "axis")}
        return row

    def _id(self, face: Any) -> str:
        if self._reader is None:
            self._reader = TopologyReader(self._adapter)
        return self._reader.entity_id("face", face)


def snapshot(adapter: Any) -> dict[str, Any]:
    """The part's volume, body count and box size, to see whether it changed."""
    part = _sw_type_info.flagged(adapter.currentModel, "IPartDoc")
    bodies = _solid_bodies(adapter, part)
    box = _extreme_point_box(adapter, bodies) if bodies else None
    volume = _bodies_volume_mm3(adapter, bodies)
    return {
        "volume_mm3": None if volume is None else round(volume, 4),
        "body_count": None if bodies is None else len(bodies),
        "box_size_mm": box.get("size") if box else None,
    }


def material_library_folders(adapter: Any, _app: Any = None) -> list[str]:
    """The folders SolidWorks reads material libraries from."""
    folders: list[str] = adapter._material_folders()
    return folders


def library_files(folders: list[str]) -> list[str]:
    """The ``.sldmat`` files in the folders."""
    return _library_files(folders)


def find_library_material(
    files: list[str], name: str, database: str | None = None
) -> tuple[str, str] | None:
    """The library file holding a material, and that library's name.

    Args:
        files: ``.sldmat`` files.
        name: The material's exact name.
        database: Only the library of this name, when given.

    Returns:
        tuple[str, str] | None: None when no library holds it.
    """
    wanted = (database or "").strip().lower()
    for path in files:
        library = os.path.splitext(os.path.basename(path))[0]
        if (not wanted or library.lower() == wanted) and _material_entry(
            [path], name, library
        ):
            return path, library
    return None


def material_properties(path: str, name: str) -> dict[str, float | None] | None:
    """A library material's stiffness and strengths, in MPa.

    Args:
        path: The ``.sldmat`` file.
        name: The material's exact name.

    Returns:
        dict[str, float | None] | None: None for what the library doesn't
        give, or altogether when it doesn't hold the material.
    """
    entry = _material_entry([path], name, "")
    if entry is None:
        return None
    values = {key: row["value"] for key, row in entry[1].items()}

    def mpa(key: str) -> float | None:
        return round(values[key] / _PA_PER_MPA, 4) if key in values else None

    return {
        "elastic_modulus_mpa": mpa("elastic_modulus"),
        "poisson_ratio": values.get("poissons_ratio"),
        "tensile_strength_mpa": mpa("tensile_strength"),
        "yield_strength_mpa": mpa("yield_strength"),
    }
