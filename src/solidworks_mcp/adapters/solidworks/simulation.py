"""SOLIDWORKS Simulation linear static studies.

Simulation is a separate COM library (``Simulation\\cosworks.tlb``) reached
through ``ISldWorks.GetAddInObject("SldWorks.Simulation").CosmosWorks``.
What the calls below take and return was measured live on SOLIDWORKS 2025
(the author's pitfall #38):

* ByRef out-parameters are ``VARIANT(VT_BYREF | ...)``; entity arrays are
  ``VARIANT(VT_ARRAY | VT_VARIANT, [...])``; a null reference is
  ``VARIANT(VT_DISPATCH, None)``.
* A positive normal force or pressure pushes into the face; a negative value
  pulls - the reverse-direction flags do nothing. Pressure is set in Pa
  (``ICWPressure.Unit`` does not stick).
* ``ICWStudyManager.ActiveStudy`` is an index (-1 with no study).
* The study's material name cannot be read back from Simulation, so the
  part's material is the one reported (``set_study_material`` sets both).

The module has two halves: pure helpers (validation, units, payloads; no
COM, unit-tested directly) and the COM side (:class:`SimulationSession` and
the adapter mixin).

Adapted from Anoymoboy's SolidworksMCP-python (MIT), with the author's leave
and with thanks: https://github.com/Anoymoboy/SolidworksMCP-python,
``adapters/solidworks/simulation.py``. The comment above each function names the commit it
comes from and the SolidWorks calls it makes. "Live" and "measured" in this
file are the author's runs, on SolidWorks 2025. It has not run here: the
licence we test with refuses Simulation.
"""

from __future__ import annotations

import math
from typing import Any

from .simulation_assembly import (
    DEFAULT_LIBRARY,
    check_items_for_document,
    component_item,
    contact_set_count,
    is_assembly,
    resolve_component_items,
    set_component_materials,
    study_doc_problem,
)
from .simulation_beams import (
    beam_face_problem,
    beam_stress_payload,
    read_beam_stress,
    recalculate_joints_if_beams,
    study_beam_treatment,
    validate_beam_load,
    with_beam_results,
)
from .simulation_connectors import (
    connector_count,
    is_connector,
    read_connector_forces,
    with_connector_forces,
)
from .simulation_modes import (
    ANALYSIS_TYPE_CODES,
    MODAL_TYPES,
    check_adaptive,
    normalize_modes,
    read_mode_results,
    set_study_modes,
    study_kind,
    study_modes,
    with_prestress_note,
)
from .simulation_setup import (
    TORQUE_UNITS,
    axis_through_face,
    check_torque_request,
    named_axis,
    normalize_axis_name,
    read_mesh_controls,
    torque_axis,
    torque_payload,
)

#: Study types the tools create (``simulation_modes`` holds the modal ones).
STUDY_TYPES = ("static", "frequency", "buckling", "thermal", "fatigue")
#: Fixture types, with their ``swsRestraintType_e`` values. ``fixed`` locks
#: every degree of freedom (on shells, rotations too); ``immovable`` locks
#: translations only, so shell edges stay free to rotate (a pinned edge);
#: ``roller`` (roller/slider) holds a flat face in its plane - it slides
#: along it but not off it; ``hinge`` (fixed hinge) lets a cylindrical face
#: turn about its own axis only; ``symmetry`` holds a half or quarter
#: model's planar cut faces in their plane, as the missing half would.
FIXTURE_TYPES = {"fixed": 0, "immovable": 1, "symmetry": 2, "roller": 3, "hinge": 4}
#: The surface every face of a fixture type must be (others: any surface).
FIXTURE_SURFACES = {"roller": "plane", "hinge": "cylinder", "symmetry": "plane"}
#: Fixture names as SOLIDWORKS shows them in the study tree.
FIXTURE_LABELS = {
    "fixed": "Fixed",
    "immovable": "Immovable",
    "roller": "Roller-Slider",
    "hinge": "Fixed-Hinge",
    "symmetry": "Symmetry",
}
#: Remote-load connections, with their ``swsRemoteLoadConnectionType_e``
#: values: ``rigid`` keeps the faces' shape; ``distributed`` lets them deform.
REMOTE_CONNECTIONS = {"rigid": 0, "distributed": 1}
#: Adaptive methods, with their ``swsSimAdaptiveMethodType_e`` values.
ADAPTIVE_METHODS = {"none": 0, "h": 1}
#: Meshers, with their ``swsMesherTypeNew_e`` values. H-adaptive needs
#: ``standard``.
MESHERS = {"standard": 0, "curvature": 1, "blended_curvature": 2}
#: Load types: a force (N), a pressure (MPa) and a torque (N·m).
LOAD_TYPES = ("force", "pressure", "torque")
#: The units of each load type's ``value``.
LOAD_UNITS = {"force": "N", "pressure": "MPa", "torque": TORQUE_UNITS}
#: Load names as SOLIDWORKS shows them (the fallback when unread).
LOAD_LABELS = {"force": "Force", "pressure": "Pressure", "torque": "Torque"}
#: Mesh qualities, with their ``ICWMesh.Quality`` values.
MESH_QUALITIES = {"high": 1, "draft": 0}
#: ``swsFOS_NonCompositeCriterion_e.swsFOSNonCompositeCriterion_Automatic``.
FOS_CRITERION_AUTOMATIC = 4
#: SolidWorks' default mesh tolerance as a fraction of the element size.
MESH_TOLERANCE_RATIO = 0.05

#: ``swsRunAnalysisError_e`` names (``cosworks.tlb``), without the prefix.
RUN_ERRORS = {
    1: "UseHighQualityMesh",
    2: "DefineRigidVirtualWallContact",
    3: "DefineInitialTemperature",
    4: "MultipleLoadsUseSameTimeCurve",
    5: "SetUpDropTestStudy",
    6: "NeedOneOrMoreStaticStudies",
    7: "NoFatigueEvent",
    8: "TimeDependentOrAmplitideOnlyLoads",
    9: "NoSNCurve",
    11: "MeshNotIdentical",
    12: "NoValidShell",
    13: "EXMaterialPropertyNotDefined",
    14: "EXValue",
    15: "PoissonsRatio",
    16: "ThermalConductivityNotDefined",
    17: "RemoveOrChangeCreep",
    18: "MaterialNotDefinedForShells",
    19: "MaterialNotDefined",
    20: "MaterialNotDefinedForComponents",
    21: "NoSolidBody",
    22: "AuthorizationFailed",
    23: "MeshNotFound",
    24: "AnalysisFailed",
    25: "StudyNotExist",
    26: "PadaptiveNotSupportLargeDisplacement",
    27: "PadaptiveNotSupportCyclicSymmetry",
    28: "PadaptiveNotSupportNoPenetration",
    29: "PadaptiveNotSupportRemoteLoadMassGapContactConnector",
    30: "InvalidLBC",
}
#: ``swsStudyMeshError_e`` names (``cosworks.tlb``), without the prefix.
MESH_ERRORS = {
    1: "NoValidShells",
    2: "NoSolidBody",
    3: "ElementSizeTooSmall",
    4: "ElementSizeTooBig",
    5: "SpecifyPositiveValue",
    6: "SpecifyElementSizeScaleFactor",
    7: "SpecifyToleranceScaleFactor",
}
#: Run errors that mean the licence or add-in refused the solve.
UNAVAILABLE_RUN_ERRORS = frozenset({22})
#: ``swsRunAnalysisError_NoSNCurve``: a fatigue study's material has no S-N curve.
NO_SN_CURVE = 9
#: Run errors that mean a body has no material.
MATERIAL_RUN_ERRORS = frozenset({13, 19, 20})

#: The message every "Simulation is not available" failure starts with; the
#: error classifier maps it to ``simulation_unavailable``.
UNAVAILABLE_PREFIX = "SOLIDWORKS Simulation is not available"


class SimulationUnavailableError(RuntimeError):
    """The Simulation add-in is missing, could not be loaded, or is unlicensed."""

    # From Anoymoboy's SolidworksMCP-python: simulation.py:__init__ @ 97608cb8.
    def __init__(self, detail: str) -> None:
        super().__init__(f"{UNAVAILABLE_PREFIX}: {detail}")


# ---- validation ---------------------------------------------------------------


# From Anoymoboy's SolidworksMCP-python: simulation.py:_choice @ 97608cb8.
def _choice(value: Any, allowed: tuple[str, ...] | dict[str, Any], label: str) -> str:
    text = str(value).strip().lower() if value is not None else ""
    if text not in allowed:
        raise ValueError(
            f"{label} must be one of {', '.join(allowed)} (got {value!r})."
        )
    return text


# From Anoymoboy's SolidworksMCP-python: simulation.py:normalize_study_type @ 97608cb8.
def normalize_study_type(value: Any) -> str:
    """Lower-case ``study_type``; raises ``ValueError`` when unsupported."""
    return _choice(value if value is not None else "static", STUDY_TYPES, "study_type")


# From Anoymoboy's SolidworksMCP-python: simulation.py:normalize_fixture_type @ 97608cb8.
def normalize_fixture_type(value: Any) -> str:
    """Lower-case ``fixture_type``; raises ``ValueError`` when unsupported."""
    return _choice(
        value if value is not None else "fixed", FIXTURE_TYPES, "fixture_type"
    )


# From Anoymoboy's SolidworksMCP-python: simulation.py:check_fixture_surfaces @ 2227a566.
def check_fixture_surfaces(kind: str, faces: list[dict[str, Any]]) -> None:
    """Refuse a hinge on a non-cylinder or a roller on a non-planar face.

    Args:
        kind: A normalized fixture type.
        faces: Face summaries (``face_id``, ``surface``) of the request.

    Raises:
        ValueError: Naming the first face of the wrong surface.
    """
    wanted = FIXTURE_SURFACES.get(kind)
    if wanted is None:
        return
    for face in faces:
        if face.get("surface") != wanted:
            raise ValueError(
                f"A {kind} fixture needs {wanted} faces, but "
                f"{face.get('face_id')!r} is a {face.get('surface')}; pick the "
                f"{wanted} faces with list_faces."
            )


# From Anoymoboy's SolidworksMCP-python: simulation.py:normalize_adaptive @ 2227a566.
def normalize_adaptive(value: Any) -> str:
    """``none`` or ``h`` (H-adaptive); raises ``ValueError`` otherwise."""
    text = str(value).strip().lower() if value is not None else "none"
    text = {"h-adaptive": "h", "h_adaptive": "h", "off": "none"}.get(text, text)
    return _choice(text, ADAPTIVE_METHODS, "adaptive")


# From Anoymoboy's SolidworksMCP-python: simulation.py:normalize_mesher @ 2227a566.
def normalize_mesher(value: Any) -> str | None:
    """A ``MESHERS`` key, or None to keep the study's mesher."""
    if value is None:
        return None
    return _choice(value, MESHERS, "mesher")


# From Anoymoboy's SolidworksMCP-python: simulation.py:_vector @ 2227a566.
def _vector(value: Any, label: str) -> list[float]:
    if (
        not isinstance(value, (list, tuple))
        or len(value) != 3
        or not all(
            isinstance(c, (int, float)) and not isinstance(c, bool) and math.isfinite(c)
            for c in value
        )
    ):
        raise ValueError(f"{label} must be three numbers [x, y, z] (got {value!r}).")
    return [float(c) for c in value]


# From Anoymoboy's SolidworksMCP-python: simulation.py:normalize_remote_load @ 2227a566.
def normalize_remote_load(
    force: Any, location: Any, connection: Any
) -> tuple[list[float], list[float], str]:
    """Check an ``add_remote_load`` request.

    Returns:
        tuple: ``(force_n, location_mm, connection)``.

    Raises:
        ValueError: With a sentence saying what is wrong.
    """
    force_n = _vector(force, "force_n")
    if not any(force_n):
        raise ValueError("force_n must not be zero in every direction.")
    location_mm = _vector(location, "location_mm")
    kind = _choice(connection, REMOTE_CONNECTIONS, "connection")
    return force_n, location_mm, kind


# From Anoymoboy's SolidworksMCP-python: simulation.py:body_treatment @ 2227a566.
# SolidWorks calls: ShellCount.
def body_treatment(shell_count: Any) -> str | None:
    """How Simulation meshes the part: ``shell`` with any shell, else ``solid``.

    A sheet-metal part is always a shell (``ICWShellManager.ShellCount`` 1);
    the API cannot switch it to solid (``create_solid_copy`` can). None when
    the count is unreadable.
    """
    try:
        shells = int(shell_count)
    except (TypeError, ValueError):
        return None
    return "shell" if shells > 0 else "solid"


# From Anoymoboy's SolidworksMCP-python: simulation.py:reaction_totals @ 2227a566.
def reaction_totals(raw: Any, digits: int = 4) -> dict[str, float] | None:
    """Summed reaction force ``{x, y, z}`` (N) from ``GetReactionForcesAndMoments``.

    Live (SOLIDWORKS 2025) the array has nine values per node: node, Fx, Fy,
    Fz and five more. Anything else gives None (unreadable, not zero).
    """
    try:
        values = [float(v) for v in raw]
    except (TypeError, ValueError):
        return None
    if not values or len(values) % 9:
        return None
    rows = [values[i : i + 9] for i in range(0, len(values), 9)]
    return {
        axis: round(sum(row[k] for row in rows), digits) + 0.0
        for k, axis in ((1, "x"), (2, "y"), (3, "z"))
    }


# From Anoymoboy's SolidworksMCP-python: simulation.py:normalize_quality @ 97608cb8.
def normalize_quality(value: Any) -> str:
    """Lower-case mesh ``quality``; raises ``ValueError`` when unknown."""
    return _choice(value if value is not None else "high", MESH_QUALITIES, "quality")


# From Anoymoboy's SolidworksMCP-python: simulation.py:validate_study_name @ 97608cb8.
def validate_study_name(name: Any) -> str:
    """Stripped study name; raises ``ValueError`` when blank."""
    text = str(name or "").strip()
    if not text:
        raise ValueError("A study name is required.")
    return text


# From Anoymoboy's SolidworksMCP-python: simulation.py:validate_faces @ 97608cb8.
def validate_faces(faces: Any) -> list[Any]:
    """Check a ``faces`` list: each item a ``face_id``, an ``[x, y, z]`` mm
    point, or (on an assembly) ``{"component", "point_mm"}``.

    Returns:
        list: The items, points as lists of floats.

    Raises:
        ValueError: When the list is empty or an item is neither form.
    """
    if not isinstance(faces, (list, tuple)) or not faces:
        raise ValueError(
            "faces must be a non-empty list of face_ids (from list_faces) or "
            "[x, y, z] points in mm."
        )
    items: list[Any] = []
    for item in faces:
        if isinstance(item, dict):
            items.append(component_item(item))
            continue
        if isinstance(item, str) and item.strip():
            items.append(item.strip())
            continue
        if (
            isinstance(item, (list, tuple))
            and len(item) == 3
            and all(
                isinstance(c, (int, float)) and not isinstance(c, bool) for c in item
            )
        ):
            items.append([float(c) for c in item])
            continue
        raise ValueError(
            f"Face {item!r} is neither a face_id from list_faces nor an "
            "[x, y, z] point in mm."
        )
    return items


# From Anoymoboy's SolidworksMCP-python: simulation.py:normalize_load @ 97608cb8.
def normalize_load(
    load_type: Any, value: Any, direction: Any
) -> tuple[str, float, str]:
    """Check an ``add_load`` request; return ``(load_type, value, direction)``.

    A force's direction is ``normal`` or a reference plane's name; a
    pressure's is ``normal``; a torque takes none (``normal``). ``value``
    must be a positive number.

    Raises:
        ValueError: With a sentence saying what is wrong.
    """
    kind = _choice(load_type, LOAD_TYPES, "load_type")
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value <= 0
    ):
        raise ValueError(
            f"value must be a positive number (got {value!r}); use reverse to "
            "flip the direction."
        )
    where = str(direction).strip() if direction is not None else "normal"
    if not where or where.lower() == "normal":
        where = "normal"
    elif kind == "pressure":
        raise ValueError(
            f"A pressure acts normal to its faces; direction must be 'normal' "
            f"(got {direction!r})."
        )
    elif kind == "torque":
        raise ValueError(
            "A torque turns about an axis; it takes no direction (use reverse "
            f"to turn it the other way, got direction {direction!r})."
        )
    return kind, float(value), where


# From Anoymoboy's SolidworksMCP-python: simulation.py:validate_element_size @ 97608cb8.
def validate_element_size(value: Any) -> float | None:
    """``element_size_mm`` as a float, or None for the default size."""
    if value is None:
        return None
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value <= 0
    ):
        raise ValueError(f"element_size_mm must be a positive number (got {value!r}).")
    return float(value)


# ---- units and payloads ---------------------------------------------------------


# From Anoymoboy's SolidworksMCP-python: simulation.py:mpa_to_pa @ 97608cb8.
def mpa_to_pa(value: float) -> float:
    """MPa (N/mm2) to Pa."""
    return value * 1e6


# From Anoymoboy's SolidworksMCP-python: simulation.py:pa_to_mpa @ 97608cb8.
def pa_to_mpa(value: float | None) -> float | None:
    """Pa to MPa (N/mm2), keeping None."""
    return None if value is None else value / 1e6


# From Anoymoboy's SolidworksMCP-python: simulation.py:signed @ 97608cb8.
def signed(value: float, reverse: bool) -> float:
    """The value to send: negated to reverse a load (live: flags do nothing)."""
    return -value if reverse else value


# From Anoymoboy's SolidworksMCP-python: simulation.py:min_max @ 97608cb8.
def min_max(raw: Any, digits: int = 7) -> dict[str, Any] | None:
    """``{"min": {value, node}, "max": {value, node}}`` from a 4-value result.

    Simulation's ``GetMinMax*`` calls return ``(min node, min, max node,
    max)``. Anything else gives None (the value is unreadable, not zero).
    """
    try:
        values = [float(v) for v in raw]
    except (TypeError, ValueError):
        return None
    if len(values) < 4:
        return None
    return {
        "min": {"value": round(values[1], digits), "node": int(values[0])},
        "max": {"value": round(values[3], digits), "node": int(values[2])},
    }


# From Anoymoboy's SolidworksMCP-python: simulation.py:results_payload @ 97608cb8.
def results_payload(
    displacement: dict[str, Any],
    von_mises: Any,
    fos: Any,
    *,
    reactions: Any = None,
    mesh: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """The ``get_study_results`` payload from the raw Simulation returns.

    Args:
        displacement: ``{"ux"|"uy"|"uz"|"ures": raw 4-value result}`` (mm).
        von_mises: Raw 4-value von Mises result (MPa).
        fos: Raw ``[min, max]`` factor of safety, or None.
        reactions: Raw ``GetReactionForcesAndMoments`` array, or None.
        mesh: The solved mesh (``adaptive``, ``node_count``,
            ``element_count``); an adaptive solve refines the mesh, so the
            counts are the final loop's.
    """
    ures = min_max(displacement.get("ures"))
    fos_values: list[float] = []
    try:
        fos_values = [float(v) for v in fos or []]
    except (TypeError, ValueError):
        fos_values = []
    return {
        "displacement_mm": {
            "max_resultant": None if ures is None else ures["max"],
            "ux": min_max(displacement.get("ux")),
            "uy": min_max(displacement.get("uy")),
            "uz": min_max(displacement.get("uz")),
        },
        "von_mises_mpa": min_max(von_mises, digits=4),
        "factor_of_safety": {
            "min": round(fos_values[0], 4) if fos_values else None,
            "criterion": "automatic",
        },
        "reaction_force_n": reaction_totals(reactions),
        "mesh": mesh,
    }


# From Anoymoboy's SolidworksMCP-python: simulation.py:strength_factor @ c7af0335.
def strength_factor(strength: float, peak: float | None) -> float | None:
    """Compare with the reported peak in MPa. Zero stress has no finite ratio."""
    return round(strength / peak, 4) if peak else None


# From Anoymoboy's SolidworksMCP-python: simulation.py:strength_comparison @ c7af0335.
def strength_comparison(
    data: dict[str, Any], strength: float, basis: str
) -> dict[str, Any]:
    """Keep stress ratios separate from the solver's automatic minimum."""
    peak = ((data.get("von_mises_mpa") or {}).get("max") or {}).get("value")
    return {
        "strength_mpa": strength,
        "basis": basis,
        "von_mises_max_mpa": peak,
        "min": strength_factor(strength, peak),
    }


# From Anoymoboy's SolidworksMCP-python: simulation.py:add_material_factors @ c7af0335.
def add_material_factors(data: dict[str, Any], props: dict[str, Any] | None) -> None:
    """Unknown properties do not establish that the material lacks yield strength."""
    if "factor_of_safety" not in data:
        return
    fos = data["factor_of_safety"]
    no_yield = props is not None and not props.get("yield_strength_mpa")
    tensile = (props or {}).get("tensile_strength_mpa")
    if no_yield and tensile and tensile > 0:
        fos["against_ultimate"] = strength_comparison(data, tensile, "ultimate")
    if fos["min"] is None:
        reason = (
            "The part material has no yield strength in the library."
            if no_yield
            else "SolidWorks returned no automatic factor of safety."
        )
        fos["reason"] = (
            f"{reason} Supply strength_mpa to compare against a known strength."
        )


# From Anoymoboy's SolidworksMCP-python: simulation.py:missing_for_run @ 97608cb8.
def missing_for_run(
    material: str | None,
    fixture_count: int,
    load_count: int,
    study_type: str = "static",
) -> list[str]:
    """What a study still needs before ``run_study`` (empty when ready).

    A frequency study needs no load; static and buckling studies do.
    """
    missing = []
    if not material:
        missing.append("a material (set_study_material)")
    if fixture_count < 1:
        missing.append("a fixture (add_fixture)")
    if load_count < 1 and study_type != "frequency":
        missing.append("a load (add_load)")
    return missing


# From Anoymoboy's SolidworksMCP-python: simulation.py:solid_copy_paths @ 2227a566.
def solid_copy_paths(source: Any, output: Any) -> tuple[str, str]:
    """``(part_path, parasolid_path)`` for ``create_solid_copy``.

    ``output`` None puts ``<name>_solid.sldprt`` beside ``source``; the
    Parasolid file sits beside the output with the ``.x_t`` suffix.

    Raises:
        ValueError: When there is nowhere to write or the output is not a
            ``.sldprt`` in an existing folder.
    """
    import os

    text = str(output or "").strip()
    if not text:
        origin = str(source or "").strip()
        if not origin:
            raise ValueError(
                "The active part has never been saved; give output_path (a "
                ".sldprt path) for the solid copy."
            )
        stem, _ext = os.path.splitext(origin)
        text = f"{stem}_solid.sldprt"
    path = os.path.abspath(text)
    stem, ext = os.path.splitext(path)
    if ext.lower() != ".sldprt":
        raise ValueError(f"output_path must end in .sldprt (got {output!r}).")
    if not os.path.isdir(os.path.dirname(path)):
        raise ValueError(f"The folder of {path!r} does not exist.")
    if source and os.path.normcase(path) == os.path.normcase(
        os.path.abspath(str(source))
    ):
        raise ValueError("output_path must differ from the active part's path.")
    return path, stem + _PARASOLID_EXT


# From Anoymoboy's SolidworksMCP-python: simulation.py:error_name @ 97608cb8.
def error_name(table: dict[int, str], code: Any) -> str:
    """``"<name> (<code>)"`` for a Simulation error code."""
    try:
        number = int(code)
    except (TypeError, ValueError):
        return str(code)
    return f"{table.get(number, 'unknown error')} ({number})"


#: ``swsAnalysisStudyType_e`` values this server names (others: ``other``).
ANALYSIS_TYPES = {
    0: "static",
    1: "frequency",
    2: "buckling",
    3: "thermal",
    7: "fatigue",
}


# From Anoymoboy's SolidworksMCP-python: simulation.py:study_type_name @ 97608cb8.
# SolidWorks calls: AnalysisType.
def study_type_name(analysis_type: Any) -> str:
    """``static``/``frequency``/... for an ``ICWStudy.AnalysisType``."""
    try:
        return ANALYSIS_TYPES.get(int(analysis_type), "other")
    except (TypeError, ValueError):
        return "other"


# From Anoymoboy's SolidworksMCP-python: simulation.py:study_summary @ 97608cb8.
def study_summary(
    name: str,
    *,
    analysis_type: Any = 0,
    active: bool,
    material: str | None,
    fixture_count: int,
    load_count: int,
    mesh_state: Any,
    node_count: Any,
    element_count: Any,
    has_results: bool,
    adaptive: str | None = "none",
    treatment: str | None = "solid",
    beam_count: int = 0,
    modes: int | None = None,
    contact_set_count: int | None = None,
    connector_count: int | None = None,
) -> dict[str, Any]:
    """One ``list_studies`` entry (mesh counts only when meshed).

    ``treatment`` is how the part is meshed (``solid``, ``shell`` - sheet
    metal always is - ``beam`` or ``mixed``; None when unreadable).
    ``beam_count`` is given only for a study with beams, ``modes`` only for
    a frequency or buckling study, ``contact_set_count`` and
    ``connector_count`` only on an assembly.
    """
    meshed = mesh_state == 1
    entry = {
        "name": name,
        "study_type": study_type_name(analysis_type),
        "active": active,
        "material": material or None,
        "fixture_count": fixture_count,
        "load_count": load_count,
        "meshed": meshed,
        "node_count": int(node_count) if meshed and node_count is not None else None,
        "element_count": (
            int(element_count) if meshed and element_count is not None else None
        ),
        "has_results": has_results,
        "adaptive": adaptive,
        "body_treatment": treatment,
    }
    if beam_count:
        entry["beam_count"] = beam_count
    if modes is not None:
        entry["modes"] = modes
    if contact_set_count is not None:
        entry["contact_set_count"] = contact_set_count
    if connector_count is not None:
        entry["connector_count"] = connector_count
    return entry


# ---- COM side ---------------------------------------------------------------------

_ADDIN_PROGID = "SldWorks.Simulation"
_ADDIN_DLL = ("Simulation", "cosworks.dll")
_PART = 1  # swDocumentTypes_e.swDocPART
_FORCE_NORMAL, _FORCE_DIRECTIONAL, _FORCE_TORQUE = 1, 0, 2  # swsForceType_e
_PRESSURE_NORMAL = 0  # swsPressureType_e
_REF_PLANE = 2  # AddForce3 RefDirType: face or plane
_UCODE_NORMAL_TO_PLANE = 4  # AddForce3 Ucode: the 3rd component (normal to plane)
_MESH_MM = 0  # swsLinearUnit_e.swsLinearUnitMillimeters
_MESH_CURRENT = 1  # swsMeshState_e.swsMeshStateExistsAndCurrent
_VON_MISES, _N_PER_MM2 = 9, 3  # swsStressComponent_e, swsStrengthUnit_e
_DISPLACEMENTS = (("ux", 0), ("uy", 1), ("uz", 2), ("ures", 3))
_FOS_SHELL_TOP = 1  # swsFOS_ShellFaceOption_e (ignored for solids)
_REMOTE_DIRECT = 0  # AddRemoteLoad NLoadType: direct transfer (a load)
_FORCE_N = 0  # swsForceUnit_e: N
_REACTIONS_N = 0  # GetReactionForcesAndMoments units: N, N.m
_PARASOLID_EXT = ".x_t"


# From Anoymoboy's SolidworksMCP-python: simulation.py:_variant @ 97608cb8.
def _variant(kind: str, value: Any) -> Any:
    """A pywin32 VARIANT of the given shape (replaced in unit tests)."""
    import pythoncom
    from win32com.client import VARIANT

    vt = {
        "out_int": pythoncom.VT_BYREF | pythoncom.VT_I4,
        "out_double": pythoncom.VT_BYREF | pythoncom.VT_R8,
        "entities": pythoncom.VT_ARRAY | pythoncom.VT_VARIANT,
        "doubles": pythoncom.VT_ARRAY | pythoncom.VT_R8,
        "dispatch": pythoncom.VT_DISPATCH,
        "dispatches": pythoncom.VT_ARRAY | pythoncom.VT_DISPATCH,
        "strings": pythoncom.VT_ARRAY | pythoncom.VT_BSTR,
    }[kind]
    return VARIANT(vt, value)


# From Anoymoboy's SolidworksMCP-python: simulation.py:_out_int @ 97608cb8.
def _out_int() -> Any:
    return _variant("out_int", -1)


# From Anoymoboy's SolidworksMCP-python: simulation.py:_out_double @ 97608cb8.
def _out_double() -> Any:
    return _variant("out_double", 0.0)


# From Anoymoboy's SolidworksMCP-python: simulation.py:_code @ 97608cb8.
def _code(out: Any) -> Any:
    return getattr(out, "value", out)


# From Anoymoboy's SolidworksMCP-python: simulation.py:_read_name @ 0f68560b.
# SolidWorks calls: Name.
def _read_name(sess: Any, item: Any, fallback: str) -> str:
    """The name SOLIDWORKS gave a new study item, or ``fallback`` if unread."""
    name = sess._try(lambda: item.Name)
    return str(name) if name else fallback


class SimulationSession:
    """Simulation objects for the active part, inside one COM operation.

    Args:
        adapter: A connected ``PyWin32Adapter`` (``swApp``, ``currentModel``,
            ``_attempt``).
    """

    # From Anoymoboy's SolidworksMCP-python: simulation.py:__init__ @ 97608cb8.
    def __init__(self, adapter: Any) -> None:
        self._adapter = adapter
        self._doc: Any = None

    # From Anoymoboy's SolidworksMCP-python: simulation.py:_try @ 97608cb8.
    def _try(self, fn: Any, default: Any = None) -> Any:
        return self._adapter._attempt(fn, default=default)

    # From Anoymoboy's SolidworksMCP-python: simulation.py:flag @ 97608cb8.
    def flag(self, obj: Any, *names: str) -> Any:
        """Flag ``names`` as methods on ``obj`` and return it."""
        from .com_utils import flag

        flag(self._adapter, obj, *names)
        return obj

    # From Anoymoboy's SolidworksMCP-python: simulation.py:addin @ 97608cb8.
    # SolidWorks calls: GetAddInObject (LoadAddIn is in simulation_support).
    def addin(self, load: bool) -> Any:
        """The Simulation add-in object; loaded when ``load`` (else None).

        Raises:
            SimulationUnavailableError: When ``load`` and it cannot be had.
        """
        from .simulation_support import addin_refusal, load_addin

        # Ours: never touch an add-in the licence refused (see addin_refusal).
        reason = addin_refusal(self._adapter)
        if reason is not None:
            if not load:
                return None
            raise SimulationUnavailableError(reason)
        app = self.flag(self._adapter.swApp, "GetAddInObject")
        addin = self._try(lambda: app.GetAddInObject(_ADDIN_PROGID))
        if addin is not None or not load:
            return addin
        # Ours: the same LoadAddIn call, with a refused licence's box answered.
        dll, _code = load_addin(self._adapter, *_ADDIN_DLL)
        reason = addin_refusal(self._adapter)
        if reason is not None:
            raise SimulationUnavailableError(reason)
        addin = self._try(lambda: app.GetAddInObject(_ADDIN_PROGID))
        if addin is None:
            raise SimulationUnavailableError(
                f"the add-in could not be loaded from {dll}. Enable SOLIDWORKS "
                "Simulation under Tools > Add-ins (it needs a licence that "
                "includes Simulation)."
            )
        return addin

    # From Anoymoboy's SolidworksMCP-python: simulation.py:manager @ 97608cb8.
    # SolidWorks calls: CosmosWorks, ActiveDoc, StudyManager.
    def manager(self) -> Any:
        """``ICWStudyManager`` of the active part (loads the add-in if needed)."""
        if self._doc is None:
            addin = self.addin(load=True)
            cosmos = self._try(lambda: addin.CosmosWorks)
            doc = self._try(lambda: cosmos.ActiveDoc) if cosmos is not None else None
            if doc is None:
                raise SimulationUnavailableError(
                    "Simulation did not return the active part (check the add-in "
                    "is licensed and the part is the active document)."
                )
            self._doc = doc
        return self.flag(self._doc.StudyManager, "GetStudy", "CreateNewStudy3")

    # From Anoymoboy's SolidworksMCP-python: simulation.py:studies @ 97608cb8.
    # SolidWorks calls: StudyCount, GetStudy.
    def studies(self) -> list[tuple[int, Any]]:
        """``(index, study)`` for every study."""
        mgr = self.manager()
        count = int(self._try(lambda: mgr.StudyCount, 0) or 0)
        out = []
        for i in range(count):
            study = self._try(lambda i=i: mgr.GetStudy(i))
            if study is not None:
                out.append((i, self.flag(study, "RunAnalysis", "CreateMesh")))
        return out

    # From Anoymoboy's SolidworksMCP-python: simulation.py:active_index @ 97608cb8.
    # SolidWorks calls: ActiveStudy.
    def active_index(self) -> int:
        """``ICWStudyManager.ActiveStudy`` (live: an index, -1 for none)."""
        mgr = self.manager()
        return int(self._try(lambda: mgr.ActiveStudy, -1))

    # From Anoymoboy's SolidworksMCP-python: simulation.py:study @ 97608cb8.
    # SolidWorks calls: Name.
    def study(self, name: str | None) -> Any:
        """The named study, or the active one when ``name`` is None.

        The study is fetched again once found: a study object goes stale as
        soon as another study is fetched with ``GetStudy``. Using a stale one
        meshed and solved nothing (``MeshNotFound (23)``) and read no results
        (``DatabaseNotAvailable``) once a part had a second study (a
        robot-arm build; reproduced live on SW 2025).

        Raises:
            LookupError: Naming the studies that exist.
        """
        studies = self.studies()
        if name is None:
            index = self.active_index()
            if any(i == index for i, _s in studies):
                return self.fetch(index)
            raise LookupError(
                "The active part has no simulation study; call create_study first."
            )
        for i, study in studies:
            if self._try(lambda s=study: s.Name) == name:
                return self.fetch(i)
        names = ", ".join(str(self._try(lambda s=s: s.Name)) for _i, s in studies)
        raise LookupError(f"No study named {name!r} (studies: {names or 'none'}).")

    # From Anoymoboy's SolidworksMCP-python: simulation.py:fetch @ 8eb96d70.
    # SolidWorks calls: GetStudy.
    def fetch(self, index: int) -> Any:
        """Study ``index`` fetched now, so it is the current one (see ``study``)."""
        mgr = self.manager()
        return self.flag(mgr.GetStudy(index), "RunAnalysis", "CreateMesh")

    # From Anoymoboy's SolidworksMCP-python: simulation.py:recreate @ 97608cb8.
    # SolidWorks calls: AnalysisType, DeleteStudy, CreateNewStudy3, ActiveStudy,
    #   StudyCount.
    def recreate(self, name: str) -> Any:
        """Delete study ``name`` and create it again (empty), as the active one.

        A study created after the part has its material inherits it - the
        reliable way to give an empty study a material (see
        ``set_study_material``).

        The study type, its mode count and the adaptive method are carried
        over to the new study (re-created as static, a frequency study
        silently solved as a static one; the author's pitfall #55).

        Raises:
            RuntimeError: When SolidWorks does not re-create it.
        """
        mgr = self.flag(self.manager(), "DeleteStudy")
        old = self.study(name)
        adaptive = self.adaptive(old)
        kind = study_type_name(self._try(lambda: old.AnalysisType, 0))
        kind = kind if kind in ANALYSIS_TYPE_CODES else "static"
        modes = study_modes(self, old, kind)
        self._try(lambda: mgr.DeleteStudy(name))
        err = _out_int()
        study = mgr.CreateNewStudy3(name, ANALYSIS_TYPE_CODES[kind], 0, err)
        if study is None or _code(err) not in (0, None):
            raise RuntimeError(
                f"SOLIDWORKS did not re-create study {name!r} (error {_code(err)})."
            )
        mgr.ActiveStudy = int(mgr.StudyCount) - 1  # the re-created study
        set_study_modes(self, study, kind, modes)
        if adaptive is not None and adaptive != "none":
            self.set_adaptive(study, adaptive)
        return study

    # From Anoymoboy's SolidworksMCP-python: simulation.py:_adaptive_key @ 2227a566.
    # SolidWorks calls: GetPathName, GetTitle, Name.
    def _adaptive_key(self, study: Any) -> str:
        model = self._adapter.currentModel
        doc = self._try(lambda: model.GetPathName()) or self._try(
            lambda: model.GetTitle()
        )
        return f"{doc}|{self._try(lambda: study.Name)}"

    # From Anoymoboy's SolidworksMCP-python: simulation.py:_remember @ 2227a566.
    def _remember(self, study: Any, kind: str | None) -> None:
        memo = getattr(self._adapter, "_sim_adaptive", None)
        if memo is None:
            memo = {}
            self._adapter._sim_adaptive = memo
        memo[self._adaptive_key(study)] = kind

    # From Anoymoboy's SolidworksMCP-python: simulation.py:geometry_mark @ 1862323e.
    def geometry_mark(self) -> str | None:
        """The part's solid volume, body count and size; None when unreadable."""
        from .simulation_support import snapshot

        mark: str | None = self._try(
            lambda: repr(sorted(snapshot(self._adapter).items()))
        )
        return mark

    # From Anoymoboy's SolidworksMCP-python: simulation.py:_mesh_memo @ 1862323e.
    def _mesh_memo(self) -> dict[str, dict[str, Any]]:
        memo = getattr(self._adapter, "_sim_mesh_geometry", None)
        if memo is None:
            memo = self._adapter._sim_mesh_geometry = {}
        return memo

    # From Anoymoboy's SolidworksMCP-python: simulation.py:remember_mesh @ bebad0f8.
    def remember_mesh(self, study: Any, settings: dict[str, Any] | None = None) -> None:
        """Note the geometry ``study``'s mesh was made for.

        ``settings`` (``quality``, ``size``, ``mesher`` as given to ``_mesh``)
        are kept too, so a later re-mesh for a changed part can use them;
        None keeps the ones already noted.
        """
        memo, key = self._mesh_memo(), self._adaptive_key(study)
        kept = settings or memo.get(key, {}).get("settings")
        memo[key] = {"geometry": self.geometry_mark(), "settings": kept}

    # From Anoymoboy's SolidworksMCP-python: simulation.py:mesh_settings @ bebad0f8.
    def mesh_settings(self, study: Any) -> dict[str, Any] | None:
        """The settings this server last meshed ``study`` with, or None."""
        return self._mesh_memo().get(self._adaptive_key(study), {}).get("settings")

    # From Anoymoboy's SolidworksMCP-python: simulation.py:mesh_is_stale @ 1862323e.
    def mesh_is_stale(self, study: Any) -> bool:
        """True when the part changed since ``study`` was meshed.

        Live (SOLIDWORKS 2025): after ``set_dimension`` the study's
        ``MeshState`` can still read "current", and ``RunAnalysis`` then
        solves the old shape: a thinner bracket reported the thicker one's
        stress. So the geometry is compared as well. Only a part is compared:
        an assembly has no bodies of its own to measure, so it relies on
        ``MeshState`` alone.
        """
        before = self._mesh_memo().get(self._adaptive_key(study), {}).get("geometry")
        now = self.geometry_mark()
        return before is not None and now is not None and before != now

    # From Anoymoboy's SolidworksMCP-python: simulation.py:adaptive @ 2227a566.
    # SolidWorks calls: Mesh, MeshState, StaticStudyOptions, AdaptiveMethodType.
    def adaptive(self, study: Any) -> str | None:
        """The study's adaptive method (``none``/``h``/``p``), or None.

        Live (SOLIDWORKS 2025): reading ``StaticStudyOptions`` once the study
        has a mesh throws RPC_E_SERVERFAULT inside SOLIDWORKS, and the next
        ``RunAnalysis`` then hangs. So the options are read only while there
        is no current mesh; after that the method this server last read or
        set for the study is reported (None when it never knew).
        """
        state = self._try(lambda: study.Mesh.MeshState)
        if state == _MESH_CURRENT:
            memo = getattr(self._adapter, "_sim_adaptive", None) or {}
            return memo.get(self._adaptive_key(study))
        code = self._try(lambda: study.StaticStudyOptions.AdaptiveMethodType)
        names = {v: k for k, v in ADAPTIVE_METHODS.items()} | {2: "p"}
        try:
            kind = names.get(int(code))
        except (TypeError, ValueError):
            return None
        self._remember(study, kind)
        return kind

    # From Anoymoboy's SolidworksMCP-python: simulation.py:set_adaptive @ 2227a566.
    # SolidWorks calls: StaticStudyOptions, AdaptiveMethodType, HAdaptiveTargetAccuracy,
    #   HAdaptiveAccuracyBias, HAdaptiveMaxNoIterations.
    def set_adaptive(self, study: Any, kind: str) -> dict[str, Any]:
        """Set the adaptive method (SOLIDWORKS' default settings otherwise).

        Returns:
            dict: ``method`` and, for ``h``, ``target_accuracy``,
            ``accuracy_bias`` and ``max_loops`` as read back.

        Raises:
            RuntimeError: When the method does not read back.
        """
        options = study.StaticStudyOptions
        options.AdaptiveMethodType = ADAPTIVE_METHODS[kind]
        if self.adaptive(study) != kind:
            raise RuntimeError(f"SOLIDWORKS did not set the {kind!r} adaptive method.")
        settings: dict[str, Any] = {"method": kind}
        if kind == "h":
            settings.update(
                target_accuracy=self._try(lambda: options.HAdaptiveTargetAccuracy),
                accuracy_bias=self._try(lambda: options.HAdaptiveAccuracyBias),
                max_loops=self._try(lambda: options.HAdaptiveMaxNoIterations),
            )
        return settings

    # From Anoymoboy's SolidworksMCP-python: simulation.py:treatment @ 2227a566.
    # SolidWorks calls: ShellManager, ShellCount.
    def treatment(self, study: Any) -> tuple[str | None, Any]:
        """``(body_treatment, shell_count)`` of a study."""
        shells = self._try(lambda: study.ShellManager.ShellCount)
        return body_treatment(shells), shells

    # From Anoymoboy's SolidworksMCP-python: simulation.py:part_material @ c9f9b808.
    def part_material(self) -> str | None:
        """The part's material name (what the studies report), or None.

        On an assembly each component has its own: ``"per component"``.
        """
        if is_assembly(self._adapter):
            return "per component"
        return self._part_assignment()[0] or None

    # From Anoymoboy's SolidworksMCP-python: simulation.py:_part_assignment @ c7af0335.
    def _part_assignment(self) -> tuple[str, str]:
        from .documentation import _read_material
        from .io import _sw_type_info

        part = _sw_type_info.flagged(self._adapter.currentModel, "IPartDoc")
        assigned: tuple[str, str] = self._try(
            lambda: _read_material(part, None), ("", "")
        )
        return assigned

    # From Anoymoboy's SolidworksMCP-python: simulation.py:part_properties @ c7af0335.
    def part_properties(self) -> dict[str, float | None] | None:
        """Use the part library because Simulation cannot identify the study material."""
        from .simulation_support import (
            find_library_material,
            library_files,
            material_library_folders,
            material_properties,
        )

        name, database = self._part_assignment()
        if not name:
            return None
        files = library_files(
            material_library_folders(self._adapter, self._adapter.swApp)
        )
        found = find_library_material(files, name, database)
        return material_properties(found[0], name) if found else None

    # From Anoymoboy's SolidworksMCP-python: simulation.py:solid_bodies @ 97608cb8.
    # SolidWorks calls: SolidManager, ComponentCount, GetComponentAt, SolidBodyCount,
    #   GetSolidBodyAt.
    def solid_bodies(self, study: Any) -> list[Any]:
        """Every ``ICWSolidBody`` of the study."""
        manager = self.flag(study.SolidManager, "GetComponentAt")
        bodies = []
        for i in range(int(self._try(lambda: manager.ComponentCount, 0) or 0)):
            comp = self._try(lambda i=i: manager.GetComponentAt(i, _out_int()))
            if comp is None:
                continue
            self.flag(comp, "GetSolidBodyAt")
            for j in range(int(self._try(lambda c=comp: c.SolidBodyCount, 0) or 0)):
                body = self._try(lambda c=comp, j=j: c.GetSolidBodyAt(j, _out_int()))
                if body is not None:
                    bodies.append(self.flag(body, "SetLibraryMaterial"))
        return bodies

    # From Anoymoboy's SolidworksMCP-python: simulation.py:counts @ 97608cb8.
    # SolidWorks calls: LoadsAndRestraintsManager, Count, GetLoadsAndRestraints,
    #   RestraintType.
    def counts(self, study: Any) -> tuple[int, int]:
        """``(fixtures, loads)`` of a study (live: a fixture has RestraintType).

        Bolts and pins are neither (``connector_count`` counts them).
        """
        lbc = self.flag(study.LoadsAndRestraintsManager, "GetLoadsAndRestraints")
        fixtures = loads = 0
        for i in range(int(self._try(lambda: lbc.Count, 0) or 0)):
            item = self._try(lambda i=i: lbc.GetLoadsAndRestraints(i, _out_int()))
            if item is None or is_connector(self, item):
                continue
            if self._try(lambda o=item: o.RestraintType) is not None:
                fixtures += 1
            else:
                loads += 1
        return fixtures, loads

    # From Anoymoboy's SolidworksMCP-python: simulation.py:resolve_faces @ 97608cb8.
    def resolve_faces(self, items: list[Any]) -> tuple[list[Any], list[dict[str, Any]]]:
        """``(faces, summaries)`` for validated ``faces`` items, all or nothing.

        Raises:
            LookupError: Naming the first item that is not a face of the part.
        """
        from .face_selection import FaceEdgeSelector
        from .simulation_support import FaceInspector

        assembly = is_assembly(self._adapter)
        check_items_for_document(items, assembly)
        if assembly:
            return resolve_component_items(self._adapter, items)
        inspector = FaceInspector(self._adapter)
        selector = FaceEdgeSelector(self._adapter)
        listed = None
        handles = []
        for item in items:
            if isinstance(item, str):
                handles.append(inspector.resolve(item))
                continue
            if listed is None:
                listed = selector.faces()
            try:
                handles.append(selector.face_at_point(listed, item).handle)
            except LookupError:
                raise LookupError(
                    f"Face {item!r} is not a face of the active part (use a "
                    "face_id from list_faces or a point on the face, mm)."
                ) from None
        return handles, [inspector.summary(face) for face in handles]


# From Anoymoboy's SolidworksMCP-python: simulation.py:_part_problem @ 97608cb8.
def _part_problem(adapter: Any, operation: str) -> Any:
    """ERROR result unless a part is active (as the selection tools check)."""
    from ..base import AdapterResult, AdapterResultStatus
    from .io import _doc_type

    if not adapter.currentModel:
        return AdapterResult(status=AdapterResultStatus.ERROR, error="No active model")
    doc_type = _doc_type(adapter)
    if doc_type is not None and doc_type != _PART:
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error=(
                f"{operation} requires an active part document "
                f"(active document type is {doc_type})."
            ),
        )
    return None


# From Anoymoboy's SolidworksMCP-python: simulation.py:_volume_mm3 @ 2227a566.
def _volume_mm3(mass_properties: Any) -> float | None:
    """Volume (mm3) from ``GetMassProperties`` (index 3, m3), or None."""
    try:
        return round(float(mass_properties[3]) * 1e9, 3)
    except (TypeError, ValueError, IndexError):
        return None


# From Anoymoboy's SolidworksMCP-python: simulation.py:_invalid @ 97608cb8.
def _invalid(message: str) -> Any:
    from ..base import AdapterResult, AdapterResultStatus

    # ``refused`` is ours: the tools then report invalid_input.
    return AdapterResult(status=AdapterResultStatus.ERROR, error=message, refused=True)


# From Anoymoboy's SolidworksMCP-python: simulation.py:reference_plane @ 22bc29b0.
# SolidWorks calls: FeatureByName.
def reference_plane(sess: SimulationSession, model: Any, name: str) -> Any:
    """The reference plane feature named ``name``.

    Raises:
        LookupError: When the part has no feature of that name.
    """
    doc = sess.flag(model, "FeatureByName")
    plane = sess._try(lambda: doc.FeatureByName(name))
    if plane is None:
        raise LookupError(f"No reference plane named {name!r}.")
    return plane


#: What ``run_study`` meshes with when nothing else is known.
_DEFAULT_MESH: dict[str, Any] = {"quality": "high", "size": None, "mesher": None}


# From Anoymoboy's SolidworksMCP-python: simulation.py:_mesh @ 97608cb8.
# SolidWorks calls: Mesh, MesherType, Quality, GetDefaultElementSizeAndTolerance,
#   CreateMesh, NodeCount, ElementCount.
def _mesh(
    sess: SimulationSession,
    target: Any,
    quality: str,
    size: float | None,
    mesher: str | None = None,
) -> dict[str, Any]:
    """Mesh ``target``; the default size and tolerance when ``size`` is None.

    ``mesher`` None keeps the study's mesher, except that an H-adaptive
    study gets ``standard`` (the only mesher H-adaptive works with).
    """
    mesh = sess.flag(target.Mesh, "GetDefaultElementSizeAndTolerance")
    if mesher is None and sess.adaptive(target) == "h":
        mesher = "standard"
    if mesher is not None:
        mesh.MesherType = MESHERS[mesher]
    mesh.Quality = MESH_QUALITIES[quality]
    asked = {"quality": quality, "size": size, "mesher": mesher}
    if size is None:
        element, tolerance = _out_double(), _out_double()
        mesh.GetDefaultElementSizeAndTolerance(_MESH_MM, element, tolerance)
        size, tol = float(_code(element)), float(_code(tolerance))
    else:
        tol = size * MESH_TOLERANCE_RATIO
    code = target.CreateMesh(_MESH_MM, size, tol)
    if code not in (0, None):
        raise RuntimeError(f"Meshing failed: {error_name(MESH_ERRORS, code)}.")
    sess.remember_mesh(target, asked)
    names = {v: k for k, v in MESHERS.items()}
    used = sess._try(lambda: names.get(int(mesh.MesherType)))
    return {
        "quality": quality,
        "mesher": used,
        "element_size_mm": round(size, 4),
        "node_count": int(mesh.NodeCount),
        "element_count": int(mesh.ElementCount),
    }


class SolidWorksSimulationMixin:
    """Linear static studies on the active part (see the module docstring)."""

    currentModel: Any
    swApp: Any

    # From Anoymoboy's SolidworksMCP-python: simulation.py:_sim @ 97608cb8.
    def _sim(self, operation: str, fn: Any) -> Any:
        from .simulation_support import run_clean

        return run_clean(self, operation, lambda: fn(SimulationSession(self)))

    # From Anoymoboy's SolidworksMCP-python: simulation.py:create_study @ 97608cb8.
    # SolidWorks calls: ForceRebuild3, Name, CreateNewStudy3, StudyCount, ActiveStudy.
    async def create_study(
        self,
        name: str,
        study_type: str = "static",
        adaptive: str = "none",
        modes: int | None = None,
    ) -> Any:
        """The ``create_study`` tool (``tools/simulation.py``)."""
        try:
            name = validate_study_name(name)
            kind = normalize_study_type(study_type)
            method = normalize_adaptive(adaptive)
            check_adaptive(kind, method)
            count = normalize_modes(kind, modes)
        except ValueError as exc:
            return _invalid(str(exc))
        failure = study_doc_problem(self, "create_study")
        if failure:
            return failure

        def _create(sess: SimulationSession) -> dict[str, Any]:
            # Live: Simulation does not see a body built since the last rebuild
            # (CreateNewStudy3 returns swsNewStudyErrorNoSolidBody = 1).
            model = sess.flag(self.currentModel, "ForceRebuild3")
            sess._try(lambda: model.ForceRebuild3(False))
            mgr = sess.manager()
            for _i, study in sess.studies():
                if study.Name == name:
                    raise ValueError(f"A study named {name!r} already exists.")
            err = _out_int()
            study = mgr.CreateNewStudy3(name, ANALYSIS_TYPE_CODES[kind], 0, err)
            if study is None or _code(err) not in (0, None):
                raise RuntimeError(
                    f"SOLIDWORKS did not create the study (error {_code(err)})."
                )
            index = int(mgr.StudyCount) - 1
            if int(mgr.ActiveStudy) != index:
                mgr.ActiveStudy = index
            read_modes = set_study_modes(sess, study, kind, count)
            settings = (
                sess.set_adaptive(study, method)
                if method != "none"
                else {"method": "none"}
            )
            treatment, shells = sess.treatment(study)
            created = {
                "name": name,
                "study_type": kind,
                "material": sess.part_material(),
                "adaptive": settings,
                "body_treatment": treatment,
                "shell_count": shells,
            }
            if read_modes is not None:
                created["modes"] = read_modes
            return created

        return self._sim("create_study", _create)

    # From Anoymoboy's SolidworksMCP-python: simulation.py:set_study_material @ 97608cb8.
    # SolidWorks calls: Name, SetMaterialPropertyName2, SetLibraryMaterial.
    async def set_study_material(
        self,
        material_name: str,
        database: str | None = None,
        study: str | None = None,
        component: str | None = None,
    ) -> Any:
        """The ``set_study_material`` tool (``tools/simulation.py``)."""
        name = str(material_name or "").strip()
        if not name:
            return _invalid("material_name is required.")
        part_name = str(component).strip() if component is not None else None
        if part_name == "":
            return _invalid("component must be a component instance name.")
        failure = study_doc_problem(self, "set_study_material")
        if failure:
            return failure
        assembly = is_assembly(self)
        if part_name is not None and not assembly:
            return _invalid(
                "component applies to an assembly; the active document is a part."
            )

        def _apply(sess: SimulationSession) -> dict[str, Any]:
            from .io import _sw_type_info
            from .simulation_support import (
                find_library_material,
                library_files,
                material_library_folders,
                material_properties,
            )

            target = sess.study(study)
            files = library_files(material_library_folders(self, self.swApp))
            found = find_library_material(files, name, database)
            if found is None:
                raise LookupError(
                    f"Material {name!r} not found in "
                    f"{database or 'the material libraries'!r}; use "
                    "list_available_materials for the exact name and library."
                )
            path, library = found
            study_name = str(target.Name)
            props = material_properties(path, name) or {}
            if assembly:
                # Each component in the study; the part files are left alone.
                changed = set_component_materials(
                    sess, target, part_name, database or DEFAULT_LIBRARY, name
                )
                return {
                    "study": study_name,
                    "material": name,
                    "database": database or DEFAULT_LIBRARY,
                    "components": changed,
                    "elastic_modulus_mpa": props.get("elastic_modulus_mpa"),
                    "poisson_ratio": props.get("poisson_ratio"),
                    "yield_strength_mpa": props.get("yield_strength_mpa"),
                }
            # 1. The part's material - reliable, and what new studies take.
            part = _sw_type_info.flagged(self.currentModel, "IPartDoc")
            db_name = database or (
                "SOLIDWORKS Materials"
                if library.lower() == "solidworks materials"
                else library
            )
            part.SetMaterialPropertyName2("", db_name, name)
            if (sess.part_material() or "").lower() != name.lower():
                raise RuntimeError(f"SOLIDWORKS did not apply {name!r} to the part.")
            # 2. The study. Live, ICWSolidBody.SetLibraryMaterial throws
            # RPC_E_SERVERFAULT at random and retrying does not help, but a
            # study created after the part has its material inherits it. So an
            # empty study (the usual create -> material order) is re-created;
            # only a study that already has fixtures or loads tries the call.
            fixtures, loads = sess.counts(target)
            if fixtures == 0 and loads == 0:
                sess.recreate(study_name)
            else:
                bodies = sess.solid_bodies(target)
                applied = bool(bodies) and all(
                    sess._try(lambda b=b: b.SetLibraryMaterial(path, name), False)
                    for b in bodies
                )
                if not applied:
                    raise RuntimeError(
                        f"The part now uses {name!r}, but Simulation refused to "
                        f"change study {study_name!r}, which already has fixtures "
                        "or loads. Create a new study with create_study (it takes "
                        "the part's material) and add them again."
                    )
            return {
                "study": study_name,
                "material": name,
                "database": db_name,
                "elastic_modulus_mpa": props.get("elastic_modulus_mpa"),
                "poisson_ratio": props.get("poisson_ratio"),
                "yield_strength_mpa": props.get("yield_strength_mpa"),
            }

        return self._sim("set_study_material", _apply)

    # From Anoymoboy's SolidworksMCP-python: simulation.py:add_fixture @ 97608cb8.
    # SolidWorks calls: LoadsAndRestraintsManager, AddRestraint, Name.
    async def add_fixture(
        self,
        faces: list[Any],
        fixture_type: str = "fixed",
        study: str | None = None,
    ) -> Any:
        """The ``add_fixture`` tool (``tools/simulation.py``)."""
        try:
            items = validate_faces(faces)
            kind = normalize_fixture_type(fixture_type)
        except ValueError as exc:
            return _invalid(str(exc))
        failure = study_doc_problem(self, "add_fixture")
        if failure:
            return failure

        def _fix(sess: SimulationSession) -> dict[str, Any]:
            target = sess.study(study)
            handles, summaries = sess.resolve_faces(items)
            check_fixture_surfaces(kind, summaries)
            beam_face_problem(sess, target, items, handles)
            lbc = sess.flag(target.LoadsAndRestraintsManager, "AddRestraint")
            err = _out_int()
            restraint = lbc.AddRestraint(
                FIXTURE_TYPES[kind],
                _variant("entities", handles),
                _variant("dispatch", None),
                err,
            )
            if restraint is None or _code(err) not in (0, None):
                raise RuntimeError(
                    f"SOLIDWORKS did not add the fixture (error {_code(err)})."
                )
            recalculate_joints_if_beams(sess, target)
            fixtures, _loads = sess.counts(target)
            return {
                "study": target.Name,
                "name": _read_name(
                    sess, restraint, f"{FIXTURE_LABELS[kind]}-{fixtures}"
                ),
                "fixture_type": kind,
                "faces": summaries,
            }

        return self._sim("add_fixture", _fix)

    # From Anoymoboy's SolidworksMCP-python: simulation.py:add_remote_load @ 2227a566.
    # SolidWorks calls: LoadsAndRestraintsManager, AddRemoteLoad, RemoteLoadBeginEdit,
    #   ConnectionType, SetReferenceCoordinateSystem2, LocationUnit, SetLocationValues,
    #   ForceUnit, SetForceOrTranslationValues2, RemoteLoadEndEdit, Name.
    async def add_remote_load(
        self,
        faces: list[Any],
        force_n: list[float],
        location_mm: list[float],
        connection: str,
        study: str | None = None,
    ) -> Any:
        """The ``add_remote_load`` tool (``tools/simulation.py``)."""
        try:
            items = validate_faces(faces)
            force, where, kind = normalize_remote_load(force_n, location_mm, connection)
        except ValueError as exc:
            return _invalid(str(exc))
        failure = study_doc_problem(self, "add_remote_load")
        if failure:
            return failure

        def _remote(sess: SimulationSession) -> dict[str, Any]:
            target = sess.study(study)
            handles, summaries = sess.resolve_faces(items)
            lbc = sess.flag(target.LoadsAndRestraintsManager, "AddRemoteLoad")
            err = _out_int()
            x, y, z = where
            load = lbc.AddRemoteLoad(
                _REMOTE_DIRECT, _variant("entities", handles), _MESH_MM, x, y, z, err
            )
            if load is None or _code(err) not in (0, None):
                raise RuntimeError(
                    f"SOLIDWORKS did not add the remote load (error {_code(err)})."
                )
            sess.flag(
                load,
                "RemoteLoadBeginEdit",
                "RemoteLoadEndEdit",
                "SetReferenceCoordinateSystem2",
                "SetLocationValues",
                "SetForceOrTranslationValues2",
            )
            # Live (SIM1): the Get* readbacks return None, so the check is the
            # solve's reactions (get_study_results reaction_force_n).
            load.RemoteLoadBeginEdit()
            load.ConnectionType = REMOTE_CONNECTIONS[kind]
            load.SetReferenceCoordinateSystem2(True, _variant("dispatch", None))
            load.LocationUnit = _MESH_MM
            load.SetLocationValues(x, y, z)
            load.ForceUnit = _FORCE_N
            fx, fy, fz = force
            load.SetForceOrTranslationValues2(True, True, fx, True, fy, True, fz)
            code = load.RemoteLoadEndEdit()
            if code not in (0, None):
                raise RuntimeError(
                    f"SOLIDWORKS refused the remote load settings (error {code})."
                )
            _fixtures, loads = sess.counts(target)
            payload = {
                "study": target.Name,
                "name": _read_name(sess, load, f"Remote Load-{loads}"),
                "force_n": force,
                "location_mm": where,
                "connection": kind,
                "coordinate_system": "global",
                "faces": summaries,
            }
            return with_prestress_note(payload, study_kind(sess, target))

        return self._sim("add_remote_load", _remote)

    # From Anoymoboy's SolidworksMCP-python: simulation.py:add_load @ 97608cb8.
    # SolidWorks calls: LoadsAndRestraintsManager, AddForce3, AddPressure,
    #   PressureBeginEdit, Value, PressureEndEdit, Name.
    async def add_load(
        self,
        faces: list[Any] | None,
        load_type: str,
        value: float,
        direction: str = "normal",
        reverse: bool = False,
        study: str | None = None,
        beams: Any = None,
        per_length: bool = False,
        axis: str | None = None,
    ) -> Any:
        """The ``add_load`` tool (``tools/simulation.py``)."""
        try:
            kind, amount, where = normalize_load(load_type, value, direction)
            axis_name = normalize_axis_name(axis)
            check_torque_request(kind, bool(per_length), axis_name)
            on_beams = validate_beam_load(faces, beams, kind, where, bool(per_length))
            items = validate_faces(faces) if on_beams is None else []
        except ValueError as exc:
            return _invalid(str(exc))
        failure = study_doc_problem(self, "add_load")
        if failure:
            return failure
        if on_beams is not None:
            return self._add_beam_load(  # type: ignore[attr-defined]
                on_beams, amount, where, bool(reverse), bool(per_length), study
            )
        sent = signed(amount, bool(reverse))

        def _load(sess: SimulationSession) -> dict[str, Any]:
            target = sess.study(study)
            plane = None
            if where != "normal":
                plane = reference_plane(sess, self.currentModel, where)
            handles, summaries = sess.resolve_faces(items)
            beam_face_problem(sess, target, items, handles)
            torque = None
            if kind == "torque":
                torque = self._torque_axis(sess, handles, summaries, axis_name)
            lbc = sess.flag(
                target.LoadsAndRestraintsManager, "AddForce3", "AddPressure"
            )
            err = _out_int()
            entities = _variant("entities", handles)
            null = _variant("dispatch", None)
            none: list[float] = []
            if torque is not None:
                load = lbc.AddForce3(
                    _FORCE_TORQUE, 0, _REF_PLANE, 0, 0, 0,
                    _variant("doubles", none), _variant("doubles", none),
                    False, False, 0, 0, 0, sent,
                    _variant("doubles", [1.0] * 6),
                    False, False, entities, _variant("dispatch", torque[0]),
                    False, err,
                )  # fmt: skip
            elif kind == "pressure":
                load = lbc.AddPressure(_PRESSURE_NORMAL, entities, null, err)
                if load is not None and _code(err) in (0, None):
                    sess.flag(load, "PressureBeginEdit", "PressureEndEdit")
                    load.PressureBeginEdit()
                    load.Value = mpa_to_pa(sent)  # live: only Pa sticks
                    if load.PressureEndEdit() not in (0, None):
                        raise RuntimeError("SOLIDWORKS refused the pressure value.")
            elif plane is None:
                load = lbc.AddForce3(
                    _FORCE_NORMAL, 0, -1, 0, 0, 0,
                    _variant("doubles", none), _variant("doubles", none),
                    False, False, 0, 0, 0, sent,
                    _variant("doubles", [1.0] * 6),
                    False, False, entities, null, False, err,
                )  # fmt: skip
            else:
                load = lbc.AddForce3(
                    _FORCE_DIRECTIONAL, 0, _REF_PLANE, 0, 0, 0,
                    _variant("doubles", none), _variant("doubles", none),
                    False, False, 0, 0, _UCODE_NORMAL_TO_PLANE, 0.0,
                    _variant("doubles", [0.0, 0.0, sent]),
                    False, False, entities, _variant("dispatch", plane), False, err,
                )  # fmt: skip
            if load is None or _code(err) not in (0, None):
                raise RuntimeError(
                    f"SOLIDWORKS did not add the {kind} (error {_code(err)})."
                )
            recalculate_joints_if_beams(sess, target)
            _fixtures, loads = sess.counts(target)
            payload = {
                "study": target.Name,
                "name": _read_name(sess, load, f"{LOAD_LABELS[kind]}-{loads}"),
                "load_type": kind,
                "value": amount,
                "units": LOAD_UNITS[kind],
                "direction": where,
                "reverse": bool(reverse),
                "faces": summaries,
            }
            if torque is not None:
                payload = torque_payload(payload, *torque[1:])
            return with_prestress_note(payload, study_kind(sess, target))

        return self._sim("add_load", _load)

    # From Anoymoboy's SolidworksMCP-python: simulation.py:_torque_axis @ 0f68560b.
    def _torque_axis(
        self,
        sess: SimulationSession,
        handles: list[Any],
        summaries: list[dict[str, Any]],
        axis_name: str | None,
    ) -> tuple[Any, str, bool, dict[str, Any] | None]:
        """``(axis feature, name, created, geometry)`` for a torque.

        A named axis is looked up; otherwise the faces must be coaxial
        cylinders of a part, and a reference axis is created through the
        first (SOLIDWORKS turns a torque only about a reference axis).
        """
        from .simulation_support import FaceInspector

        if axis_name is not None:
            feature, geometry = named_axis(sess, self.currentModel, axis_name)
            return feature, axis_name, False, geometry
        if is_assembly(self):
            raise ValueError(
                "On an assembly a torque needs axis: the name of a reference "
                "axis of the assembly (create_axis)."
            )
        inspector = FaceInspector(self)
        described = [inspector.describe_one(s["face_id"]) for s in summaries]
        geometry = torque_axis(described)
        feature, name = axis_through_face(sess, self.currentModel, handles[0])
        return feature, name, True, geometry

    # From Anoymoboy's SolidworksMCP-python: simulation.py:mesh_study @ 97608cb8.
    # SolidWorks calls: Name.
    async def create_study_mesh(
        self,
        quality: str = "high",
        element_size_mm: float | None = None,
        study: str | None = None,
        mesher: str | None = None,
    ) -> Any:
        """The ``create_study_mesh`` tool (``tools/simulation.py``)."""
        try:
            level = normalize_quality(quality)
            size = validate_element_size(element_size_mm)
            kind = normalize_mesher(mesher)
        except ValueError as exc:
            return _invalid(str(exc))
        failure = study_doc_problem(self, "create_study_mesh")
        if failure:
            return failure

        def _do(sess: SimulationSession) -> dict[str, Any]:
            target = sess.study(study)
            if kind not in (None, "standard") and sess.adaptive(target) == "h":
                raise ValueError(
                    f"Study {target.Name!r} is H-adaptive, which needs the "
                    "standard mesher (omit mesher or pass 'standard')."
                )
            recalculate_joints_if_beams(sess, target)  # discards a mesh: before it
            meshed = {"study": target.Name, **_mesh(sess, target, level, size, kind)}
            controls = read_mesh_controls(sess, target)
            if controls:
                meshed["mesh_controls"] = controls
            return meshed

        return self._sim("create_study_mesh", _do)

    # From Anoymoboy's SolidworksMCP-python: simulation.py:run_study @ 97608cb8.
    # SolidWorks calls: AnalysisType, Name, ForceRebuild3, Mesh, MeshState, RunAnalysis,
    #   Results.
    async def run_study(self, study: str | None = None) -> Any:
        """The ``run_study`` tool (``tools/simulation.py``)."""
        import time

        failure = study_doc_problem(self, "run_study")
        if failure:
            return failure

        def _run(sess: SimulationSession) -> dict[str, Any]:
            from .simulation_thermal import missing_for_thermal, thermal_kinds
            from .simulation_transient import transient_times

            target = sess.study(study)
            fixtures, loads = sess.counts(target)
            kind = study_type_name(sess._try(lambda: target.AnalysisType, 0))
            if kind == "thermal":
                missing = missing_for_thermal(
                    sess.part_material(),
                    thermal_kinds(sess, target),
                    transient_times(sess, target) is not None,
                )
            elif kind == "fatigue":
                from .simulation_fatigue import event_count, missing_for_fatigue

                missing = missing_for_fatigue(event_count(sess, target))
            else:
                missing = missing_for_run(sess.part_material(), fixtures, loads, kind)
            if missing:
                raise ValueError(
                    f"Study {target.Name!r} needs {', '.join(missing)} before it "
                    "can run."
                )
            # A fatigue study uses its static study's mesh and results; reading
            # its static options or meshing it is not needed.
            fatigue = kind == "fatigue"
            # A dimension changed while a study is open can wait for a rebuild;
            # without one the solver (and the checks below) see the old shape.
            model = self.currentModel
            sess._try(lambda: model.ForceRebuild3(False))
            state = None if fatigue else sess._try(lambda: target.Mesh.MeshState)
            stale = not fatigue and sess.mesh_is_stale(target)
            meshed = not fatigue and (state != _MESH_CURRENT or stale)
            # A study meshed with create_study_mesh keeps its quality, size and mesher
            # when it has to be meshed again (live: a 2 mm draft mesh came
            # back as the default high-quality one after a dimension change).
            kept = (sess.mesh_settings(target) if meshed else None) or _DEFAULT_MESH
            defaulted = meshed and kept == _DEFAULT_MESH
            if meshed:
                # Joints before the mesh: recalculating them discards it, and
                # an unconnected beam opens a modal solver box (the author's pitfall #54).
                recalculate_joints_if_beams(sess, target)
                _mesh(sess, target, kept["quality"], kept["size"], kept["mesher"])
            adaptive = (
                None if fatigue else sess.adaptive(target)
            )  # unreadable after a run
            started = time.perf_counter()
            code = target.RunAnalysis()
            elapsed = time.perf_counter() - started
            if code in UNAVAILABLE_RUN_ERRORS:
                raise SimulationUnavailableError(
                    f"the solve was refused: {error_name(RUN_ERRORS, code)}."
                )
            if fatigue and code == NO_SN_CURVE:
                from .simulation_fatigue import no_curve_message

                raise RuntimeError(no_curve_message(target.Name))
            if code in MATERIAL_RUN_ERRORS:
                raise RuntimeError(
                    f"The solve failed: {error_name(RUN_ERRORS, code)}. The study "
                    "has no material: call set_study_material (setting only the "
                    "part's material does not reach a study created earlier)."
                )
            if code not in (0, None):
                raise RuntimeError(f"The solve failed: {error_name(RUN_ERRORS, code)}.")
            if sess._try(lambda: target.Results) is None:
                # Live (2026-12-03): after a solver error dialog is dismissed,
                # RunAnalysis can still return 0 with no results.
                raise RuntimeError(
                    "SOLIDWORKS finished the solve without results: a solver "
                    "message in SOLIDWORKS stopped it. Read that message, fix the "
                    "setup and run the study again."
                )
            if not fatigue:
                sess.remember_mesh(target)
            return {
                "study": target.Name,
                "solve_seconds": round(elapsed, 2),
                "meshed_with_defaults": defaulted,
                "remeshed_for_new_geometry": stale,
                "mesh_settings_kept": meshed and not defaulted,
                "adaptive": adaptive,
            }

        return self._sim("run_study", _run)

    # From Anoymoboy's SolidworksMCP-python: simulation.py:get_study_results @ 97608cb8.
    # SolidWorks calls: Results, Name, Mesh, NodeCount, ElementCount,
    #   GetMinMaxDisplacement, GetMinMaxStress, GetMinMaxFactorOfSafety,
    #   GetReactionForcesAndMoments.
    async def get_study_results(
        self, study: str | None = None, reactions: bool = True
    ) -> Any:
        """The ``get_study_results`` tool (``tools/simulation.py``)."""
        failure = study_doc_problem(self, "get_study_results")
        if failure:
            return failure

        def _read(sess: SimulationSession) -> dict[str, Any]:
            target = sess.study(study)
            results = sess._try(lambda: target.Results)
            kind = study_kind(sess, target)
            if kind == "thermal":
                from .simulation_thermal import read_thermal_results
                from .simulation_transient import transient_times

                try:
                    thermal = read_thermal_results(
                        sess, results, transient_times(sess, target)
                    )
                except LookupError:
                    raise LookupError(
                        f"Study {target.Name!r} has no results; call run_study first."
                    ) from None
                mesh = sess._try(lambda: target.Mesh)
                return {
                    "study": target.Name,
                    "study_type": kind,
                    **thermal,
                    "mesh": {
                        "node_count": sess._try(lambda: int(mesh.NodeCount)),
                        "element_count": sess._try(lambda: int(mesh.ElementCount)),
                    },
                }
            if kind == "fatigue":
                from .simulation_fatigue import read_fatigue_results

                try:
                    fatigue = read_fatigue_results(sess, results)
                except LookupError:
                    raise LookupError(
                        f"Study {target.Name!r} has no results; call run_study first."
                    ) from None
                return {"study": target.Name, "study_type": kind, **fatigue}
            if kind in MODAL_TYPES:
                try:
                    modal = read_mode_results(sess, results, kind)
                except LookupError:
                    raise LookupError(
                        f"Study {target.Name!r} has no results; call run_study first."
                    ) from None
                mesh = sess._try(lambda: target.Mesh)
                return {
                    "study": target.Name,
                    "study_type": kind,
                    **modal,
                    "mesh": {
                        "adaptive": "none",
                        "node_count": sess._try(lambda: int(mesh.NodeCount)),
                        "element_count": sess._try(lambda: int(mesh.ElementCount)),
                    },
                }
            if results is not None:
                sess.flag(
                    results,
                    "GetMinMaxDisplacement",
                    "GetMinMaxStress",
                    "GetMinMaxFactorOfSafety",
                    "GetReactionForcesAndMoments",
                )
                null = _variant("dispatch", None)
                displacement = {
                    key: sess._try(
                        lambda c=component: results.GetMinMaxDisplacement(
                            c, 1, null, _MESH_MM, _out_int()
                        )
                    )
                    for key, component in _DISPLACEMENTS
                }
            if results is None or all(v is None for v in displacement.values()):
                raise LookupError(
                    f"Study {target.Name!r} has no results; call run_study first."
                )
            von_mises = sess._try(
                lambda: results.GetMinMaxStress(
                    _VON_MISES, 0, 1, null, _N_PER_MM2, _out_int()
                )
            )
            fos = sess._try(
                lambda: results.GetMinMaxFactorOfSafety(
                    True,
                    _variant("entities", []),
                    FOS_CRITERION_AUTOMATIC,
                    _FOS_SHELL_TOP,
                    _out_int(),
                )
            )
            # The slowest read here: SolidWorks works out a reaction at
            # every node, selection or not (20 s on 132 000 nodes).
            raw_reactions = (
                sess._try(
                    lambda: results.GetReactionForcesAndMoments(
                        0, null, _REACTIONS_N, _out_int()
                    )
                )
                if reactions
                else None
            )
            mesh = sess._try(lambda: target.Mesh)
            solved_mesh = {
                "adaptive": sess.adaptive(target),
                "node_count": sess._try(lambda: int(mesh.NodeCount)),
                "element_count": sess._try(lambda: int(mesh.ElementCount)),
            }
            payload = results_payload(
                displacement, von_mises, fos, reactions=raw_reactions, mesh=solved_mesh
            )
            treatment, beams = study_beam_treatment(sess, target)
            if beams:
                payload = with_beam_results(
                    payload,
                    treatment,
                    beams,
                    beam_stress_payload(read_beam_stress(sess, results)),
                )
            payload = with_connector_forces(
                payload, read_connector_forces(sess, target, results)
            )
            if is_assembly(self):
                from .simulation_probe import read_component_stress

                payload["component_stress"] = read_component_stress(sess, self, results)
            props = None
            if "component_stress" not in payload and "factor_of_safety" in payload:
                props = sess._try(sess.part_properties)
            add_material_factors(payload, props)
            return {"study": target.Name, "study_type": "static", **payload}

        return self._sim("get_study_results", _read)

    # From Anoymoboy's SolidworksMCP-python: simulation.py:list_studies @ 97608cb8.
    # SolidWorks calls: Mesh, Name, AnalysisType, MeshState, NodeCount, ElementCount,
    #   Results.
    async def list_studies(self) -> Any:
        """The ``list_studies`` tool (``tools/simulation.py``) (never loads the add-in)."""
        failure = study_doc_problem(self, "list_studies")
        if failure:
            return failure

        def _list(sess: SimulationSession) -> dict[str, Any]:
            if sess.addin(load=False) is None:
                return {"studies": [], "active_study": None, "simulation_loaded": False}
            active = sess.active_index()
            material = sess.part_material()
            assembly = is_assembly(self)
            entries = []
            active_name = None
            for index, study in sess.studies():
                fixtures, loads = sess.counts(study)
                mesh = sess._try(lambda s=study: s.Mesh)
                name = str(study.Name)
                if index == active:
                    active_name = name
                beam_treatment, beams = study_beam_treatment(sess, study)
                analysis_type = sess._try(lambda s=study: s.AnalysisType, 0)
                kind = study_type_name(analysis_type)
                entries.append(
                    study_summary(
                        name,
                        analysis_type=analysis_type,
                        active=index == active,
                        material=material,
                        fixture_count=fixtures,
                        load_count=loads,
                        mesh_state=sess._try(lambda m=mesh: m.MeshState),
                        node_count=sess._try(lambda m=mesh: m.NodeCount),
                        element_count=sess._try(lambda m=mesh: m.ElementCount),
                        has_results=sess._try(lambda s=study: s.Results) is not None,
                        adaptive=(sess.adaptive(study) if kind == "static" else "none"),
                        treatment=beam_treatment or sess.treatment(study)[0],
                        beam_count=beams,
                        modes=study_modes(sess, study, kind),
                        contact_set_count=(
                            contact_set_count(sess, study) if assembly else None
                        ),
                        connector_count=(
                            connector_count(sess, study) if assembly else None
                        ),
                    )
                )
            return {
                "studies": entries,
                "active_study": active_name,
                "simulation_loaded": True,
            }

        return self._sim("list_studies", _list)

    # From Anoymoboy's SolidworksMCP-python: simulation.py:create_solid_copy @ 2227a566.
    # SolidWorks calls: GetPathName, GetMassProperties, Extension, SaveAs,
    #   GetImportFileData, LoadFile4, SetMaterialPropertyName2.
    async def create_solid_copy(self, output_path: str | None = None) -> Any:
        """The ``create_solid_copy`` tool (``tools/simulation.py``)."""
        failure = _part_problem(self, "create_solid_copy")
        if failure:
            return failure

        def _copy() -> dict[str, Any]:
            from ..sw_type_info import flag_doc
            from .com_utils import flag as _flag
            from .documentation import _read_material
            from .io import _sw_type_info

            def attempt(fn: Any, default: Any = None) -> Any:
                return self._attempt(fn, default=default)  # type: ignore[attr-defined]

            def flag(owner: Any, obj: Any, *names: str) -> Any:
                _flag(owner, obj, *names)
                return obj

            source = flag(self, self.currentModel, "GetPathName", "GetMassProperties")
            path, parasolid = solid_copy_paths(
                attempt(lambda: source.GetPathName(), ""), output_path
            )
            part = _sw_type_info.flagged(source, "IPartDoc")
            material, library = attempt(lambda: _read_material(part, None), ("", ""))
            volume_before = _volume_mm3(attempt(lambda: source.GetMassProperties()))
            null = _variant("dispatch", None)
            ext = flag(self, source.Extension, "SaveAs")
            if not ext.SaveAs(parasolid, 0, 1, null, _out_int(), _out_int()):
                raise RuntimeError(f"SOLIDWORKS did not export {parasolid!r}.")
            app = flag(self, self.swApp, "GetImportFileData", "LoadFile4")
            data = attempt(lambda: app.GetImportFileData(parasolid))
            err = _out_int()
            copy = app.LoadFile4(
                parasolid, "r", data if data is not None else null, err
            )
            if copy is None:
                raise RuntimeError(
                    f"SOLIDWORKS did not import {parasolid!r} (error {_code(err)})."
                )
            attempt(lambda: flag_doc(copy, _PART), 0)
            flag(self, copy, "GetMassProperties", "SetMaterialPropertyName2")
            self.currentModel = copy
            if material:
                copy.SetMaterialPropertyName2("", library, material)
            volume_after = _volume_mm3(attempt(lambda: copy.GetMassProperties()))
            ext = flag(self, copy.Extension, "SaveAs")
            if not ext.SaveAs(path, 0, 1, null, _out_int(), _out_int()):
                raise RuntimeError(f"SOLIDWORKS did not save the solid copy {path!r}.")
            copied = _sw_type_info.flagged(copy, "IPartDoc")
            material_after, _lib = attempt(
                lambda: _read_material(copied, None), ("", "")
            )
            if (
                volume_before
                and volume_after
                and abs(volume_after - volume_before) > 1e-3 * volume_before
            ):
                raise RuntimeError(
                    f"The solid copy's volume ({volume_after} mm3) differs from "
                    f"the original's ({volume_before} mm3); it is open as "
                    f"{path!r} - check it before using it."
                )
            return {
                "path": path,
                "parasolid_path": parasolid,
                "material": material_after or None,
                "volume_mm3": {"original": volume_before, "copy": volume_after},
            }

        from .simulation_support import run_clean

        return run_clean(self, "create_solid_copy", _copy)
