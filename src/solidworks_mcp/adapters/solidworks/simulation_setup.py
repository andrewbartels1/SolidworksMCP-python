"""Simulation setup controls: symmetry fixtures and torques.

Measured live on SOLIDWORKS 2025 (the author's pitfall #57):

* A symmetry fixture is ``AddRestraint`` type 2 on planar faces.
* A torque is ``AddForce3(2, 0, 2, ..., TorqueNFVal = T, ..., RefGeom =
  axis)``: ``RefGeom`` must be a reference axis feature (a cylindrical face
  fails with error 10). The value is N·m. A positive torque turns
  right-handed about the axis of the faces' cylinder as ``ISurface.
  CylinderParams`` gives it, a negative one the other way.
* A reference axis through a cylinder: select the face (``Select4``), then
  ``IModelDoc2.InsertAxis2(True)``; the new axis is the last feature.

The module has two halves: pure helpers (validation, axis geometry; no COM,
unit-tested directly) and the COM side (the torque's reference axis).

Adapted from Anoymoboy's SolidworksMCP-python (MIT), with the author's leave
and with thanks: https://github.com/Anoymoboy/SolidworksMCP-python,
``adapters/solidworks/simulation_setup.py``. The comment above each function names the commit it
comes from and the SolidWorks calls it makes. "Live" and "measured" in this
file are the author's runs, on SolidWorks 2025. It has not run here: the
licence we test with refuses Simulation.
"""

from __future__ import annotations

import math
from typing import Any

#: Coaxial tolerance for a torque's faces, mm (1e-5 m).
COAXIAL_TOLERANCE_MM = 0.01
#: Parallel tolerance for two axis directions (sine of the angle).
PARALLEL_TOLERANCE = 1e-6

TORQUE_UNITS = "N·m"


# ---- pure helpers -----------------------------------------------------------------


# From Anoymoboy's SolidworksMCP-python: simulation_setup.py:_unit @ 0f68560b.
def _unit(vector: Any) -> list[float]:
    values = [float(c) for c in vector]
    length = math.sqrt(sum(c * c for c in values))
    if length == 0:
        raise ValueError("An axis direction is zero.")
    return [c / length for c in values]


# From Anoymoboy's SolidworksMCP-python: simulation_setup.py:_cross @ 0f68560b.
def _cross(a: list[float], b: list[float]) -> list[float]:
    return [
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    ]


# From Anoymoboy's SolidworksMCP-python: simulation_setup.py:_norm @ 0f68560b.
def _norm(v: list[float]) -> float:
    return math.sqrt(sum(c * c for c in v))


# From Anoymoboy's SolidworksMCP-python: simulation_setup.py:normalize_axis_name @ 0f68560b.
def normalize_axis_name(axis: Any) -> str | None:
    """A reference axis name stripped, or None when not given.

    Raises:
        ValueError: For a blank or non-text name.
    """
    if axis is None:
        return None
    if not isinstance(axis, str) or not axis.strip():
        raise ValueError(
            f"axis must be a reference axis's name, e.g. 'Axis1' (got {axis!r})."
        )
    return axis.strip()


# From Anoymoboy's SolidworksMCP-python: simulation_setup.py:check_torque_request @ 0f68560b.
def check_torque_request(kind: str, per_length: bool, axis: str | None) -> None:
    """Refuse options that do not apply to the load type.

    (``normalize_load`` refuses a torque's direction.)

    Raises:
        ValueError: A torque with ``per_length``; ``axis`` on a force or
            pressure.
    """
    if kind != "torque":
        if axis is not None:
            raise ValueError(f"axis applies to a torque; a {kind} does not take it.")
        return
    if per_length:
        raise ValueError("per_length applies to a force along beams, not a torque.")


# From Anoymoboy's SolidworksMCP-python: simulation_setup.py:torque_axis @ 0f68560b.
def torque_axis(faces: list[dict[str, Any]]) -> dict[str, Any]:
    """The common axis of a torque's cylindrical faces.

    Args:
        faces: Face descriptions with ``face_id``, ``surface`` and, for
            cylinders, ``axis_point_mm`` and ``axis``.

    Returns:
        dict: ``axis_point_mm`` and ``axis_direction`` (the first face's).

    Raises:
        ValueError: When a face is not a cylinder, its axis is unreadable, or
            the faces are not coaxial.
    """
    first: dict[str, Any] | None = None
    for face in faces:
        if face.get("surface") != "cylinder":
            raise ValueError(
                f"A torque needs cylindrical faces or axis (a reference axis's "
                f"name), but {face.get('face_id')!r} is a {face.get('surface')}."
            )
        if face.get("axis") is None or face.get("axis_point_mm") is None:
            raise ValueError(
                f"The axis of cylinder {face.get('face_id')!r} could not be read; "
                "give axis (a reference axis's name)."
            )
        if first is None:
            first = face
            continue
        direction = _unit(first["axis"])
        other = _unit(face["axis"])
        offset = [
            b - a
            for a, b in zip(first["axis_point_mm"], face["axis_point_mm"], strict=True)
        ]
        if (
            _norm(_cross(direction, other)) > PARALLEL_TOLERANCE
            or _norm(_cross(direction, offset)) > COAXIAL_TOLERANCE_MM
        ):
            raise ValueError(
                f"The torque's faces are not coaxial: {face.get('face_id')!r} does "
                f"not share the axis of {first.get('face_id')!r}. Give the faces "
                "of one cylinder, or axis."
            )
    if first is None:
        raise ValueError("A torque needs at least one face.")
    return {
        "axis_point_mm": [round(float(c), 4) + 0.0 for c in first["axis_point_mm"]],
        "axis_direction": [round(c, 6) + 0.0 for c in _unit(first["axis"])],
    }


# From Anoymoboy's SolidworksMCP-python: simulation_setup.py:reference_axis_geometry @ 0f68560b.
# SolidWorks calls: GetRefAxisParams.
def reference_axis_geometry(params: Any) -> dict[str, Any] | None:
    """``axis_point_mm`` and ``axis_direction`` from ``IRefAxis.GetRefAxisParams``.

    The call returns two points in metres (start, end); None when unreadable.
    """
    try:
        values = [float(v) for v in params]
    except (TypeError, ValueError):
        return None
    if len(values) < 6:
        return None
    start, end = values[0:3], values[3:6]
    try:
        direction = _unit([b - a for a, b in zip(start, end, strict=True)])
    except ValueError:
        return None
    return {
        "axis_point_mm": [round(c * 1000.0, 4) + 0.0 for c in start],
        "axis_direction": [round(c, 6) + 0.0 for c in direction],
    }


# From Anoymoboy's SolidworksMCP-python: simulation_setup.py:torque_payload @ 0f68560b.
def torque_payload(
    payload: dict[str, Any], axis_name: str | None, created: bool, geometry: Any
) -> dict[str, Any]:
    """Add the torque's axis to an ``add_load`` reply."""
    geometry = geometry or {}
    payload["axis"] = {
        "name": axis_name,
        "created": created,
        "axis_point_mm": geometry.get("axis_point_mm"),
        "axis_direction": geometry.get("axis_direction"),
        "sense": "right-hand about axis_direction"
        + (" (reversed)" if payload.get("reverse") else ""),
    }
    return payload


# ---- COM side ---------------------------------------------------------------------


# From Anoymoboy's SolidworksMCP-python: simulation_setup.py:axis_through_face @ 0f68560b.
# SolidWorks calls: SelectionManager, ClearSelection2, CreateSelectData, Select4,
#   InsertAxis2, FeatureByPositionReverse, Name.
def axis_through_face(sess: Any, model: Any, face: Any) -> tuple[Any, str]:
    """Create a reference axis through a cylindrical face; ``(feature, name)``.

    Raises:
        RuntimeError: When the face does not select or no axis appears.
    """
    from .features import _feature_count

    adapter = sess._adapter
    doc = sess.flag(model, "ClearSelection2", "InsertAxis2", "FeatureByPositionReverse")
    manager = sess.flag(doc.SelectionManager, "CreateSelectData")
    before = _feature_count(adapter)
    sess._try(lambda: doc.ClearSelection2(True))
    data = sess._try(lambda: manager.CreateSelectData())
    sess.flag(face, "Select4")
    selected = sess._try(lambda: face.Select4(False, data), False)
    if not selected:
        sess._try(lambda: doc.ClearSelection2(True))
        raise RuntimeError("The torque's cylindrical face could not be selected.")
    sess._try(lambda: doc.InsertAxis2(True))
    sess._try(lambda: doc.ClearSelection2(True))
    after = _feature_count(adapter)
    if before is None or after is None or after <= before:
        raise RuntimeError(
            "SOLIDWORKS did not create a reference axis through the torque's "
            "face; create one (create_axis) and give its name as axis."
        )
    feature = sess._try(lambda: doc.FeatureByPositionReverse(0))
    name = sess._try(lambda: feature.Name) if feature is not None else None
    if feature is None or not name:
        raise RuntimeError("The new reference axis could not be read back.")
    return feature, str(name)


# From Anoymoboy's SolidworksMCP-python: simulation_setup.py:named_axis @ 0f68560b.
# SolidWorks calls: FeatureByName, GetTypeName2, GetSpecificFeature2, GetRefAxisParams.
def named_axis(sess: Any, model: Any, name: str) -> tuple[Any, dict[str, Any] | None]:
    """The reference axis feature ``name`` and its geometry (None if unread).

    Raises:
        LookupError: When the model has no reference axis of that name.
    """
    doc = sess.flag(model, "FeatureByName")
    feature = sess._try(lambda: doc.FeatureByName(name))
    kind = (
        sess._try(lambda: sess.flag(feature, "GetTypeName2").GetTypeName2())
        if feature is not None
        else None
    )
    if feature is None or (kind is not None and str(kind) != "RefAxis"):
        raise LookupError(
            f"No reference axis named {name!r}; create one with create_axis or "
            "leave axis out to turn about the faces' cylinder."
        )
    spec = sess._try(
        lambda: sess.flag(feature, "GetSpecificFeature2").GetSpecificFeature2()
    )
    params = (
        sess._try(lambda: sess.flag(spec, "GetRefAxisParams").GetRefAxisParams())
        if spec is not None
        else None
    )
    return feature, reference_axis_geometry(params)


# ---- the setup listing (pure) ------------------------------------------------------

#: ``ICWLoadsAndRestraints.Type`` (``swsLoadsAndRestraintsType_e``, and the
#: connector codes read live) to ``(kind, type)``; None types are refined by
#: ``RestraintType`` or ``ForceType``.
ITEM_TYPES: dict[int, tuple[str, str | None]] = {
    1: ("load", "pressure"),
    2: ("fixture", None),
    3: ("load", None),
    4: ("load", "gravity"),
    11: ("load", "remote"),
    13: ("load", "bearing"),
    34: ("connector", "pin"),
    36: ("connector", "bolt"),
}
#: ``swsRestraintType_e`` to the ``fixture_type`` names.
RESTRAINT_NAMES = {0: "fixed", 1: "immovable", 2: "symmetry", 3: "roller", 4: "hinge"}
#: ``swsForceType_e`` to load types (directional and normal are both forces).
FORCE_NAMES = {0: "force", 1: "force", 2: "torque"}
#: Every item kind, in listing order.
ITEM_KINDS = ("fixture", "load", "contact_set", "connector", "mesh_control")


# From Anoymoboy's SolidworksMCP-python: simulation_setup.py:_int @ d67c0deb.
def _int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


# From Anoymoboy's SolidworksMCP-python: simulation_setup.py:classify_item @ d67c0deb.
def classify_item(
    type_code: Any, restraint_type: Any, force_type: Any
) -> tuple[str, str]:
    """``(kind, type)`` of a loads-and-restraints item.

    Unknown codes give ``("other", "type <code>")`` rather than a guess.
    """
    code = _int(type_code)
    kind, name = (
        ITEM_TYPES.get(code, ("other", None)) if code is not None else ("other", None)
    )
    if kind == "fixture":
        sub = _int(restraint_type)
        name = (
            RESTRAINT_NAMES.get(sub, f"restraint {sub}")
            if sub is not None
            else "fixture"
        )
    elif kind == "load" and name is None:
        sub = _int(force_type)
        name = FORCE_NAMES.get(sub, f"force {sub}") if sub is not None else "force"
    elif kind == "other":
        name = f"type {code}"
    return kind, str(name)


# From Anoymoboy's SolidworksMCP-python: simulation_setup.py:setup_item @ d67c0deb.
def setup_item(
    name: Any, kind: str, item_type: str, entity_count: Any, state: Any
) -> dict[str, Any]:
    """One ``list_study_setup`` entry (``suppressed`` None when unreadable)."""
    code = _int(state)
    return {
        "name": str(name),
        "kind": kind,
        "type": item_type,
        "entity_count": _int(entity_count),
        "suppressed": None if code is None else code == 1,
    }


# From Anoymoboy's SolidworksMCP-python: simulation_setup.py:kind_counts @ d67c0deb.
def kind_counts(items: list[dict[str, Any]]) -> dict[str, int]:
    """How many items of each kind (every kind present, zero when none)."""
    counts = dict.fromkeys(ITEM_KINDS, 0)
    for item in items:
        counts[item["kind"]] = counts.get(item["kind"], 0) + 1
    return counts


# From Anoymoboy's SolidworksMCP-python: simulation_setup.py:validate_item_name @ d67c0deb.
def validate_item_name(name: Any) -> str:
    """A study item's name, stripped; raises ``ValueError`` when blank."""
    text = str(name).strip() if isinstance(name, str) else ""
    if not text:
        raise ValueError(
            "name must be a study item's name as list_study_setup gives it "
            f"(got {name!r})."
        )
    return text


# From Anoymoboy's SolidworksMCP-python: simulation_setup.py:find_item @ d67c0deb.
def find_item(items: list[dict[str, Any]], name: str, study: str) -> dict[str, Any]:
    """The item named ``name`` (exact first, then ignoring case).

    Raises:
        LookupError: Naming the study's items.
    """
    for item in items:
        if item["name"] == name:
            return item
    for item in items:
        if item["name"].lower() == name.lower():
            return item
    names = ", ".join(item["name"] for item in items) or "none"
    raise LookupError(
        f"Study {study!r} has no item named {name!r} (items: {names}); nothing "
        "was removed."
    )


# ---- the setup listing (COM) -------------------------------------------------------


# From Anoymoboy's SolidworksMCP-python: simulation_setup.py:read_setup @ d67c0deb.
# SolidWorks calls: LoadsAndRestraintsManager, Count, GetLoadsAndRestraints, Type,
#   RestraintType, ForceType, Name, EntityCount, State, ContactManager, ContactSetCount,
#   GetContactSetAt, SourceEntityCount, TargetEntityCount, ContactName, ContactSetType,
#   Mesh, MeshControlCount, GetMeshControlAt.
def read_setup(sess: Any, study: Any) -> list[dict[str, Any]]:
    """Every fixture, load, connector, contact set and mesh control of a study.

    Each entry is a :func:`setup_item` plus ``_owner`` (the manager that
    deletes it), dropped before replying.
    """
    from .simulation import _out_int

    items: list[dict[str, Any]] = []
    lbc = sess.flag(study.LoadsAndRestraintsManager, "GetLoadsAndRestraints")
    for i in range(int(sess._try(lambda: lbc.Count, 0) or 0)):
        obj = sess._try(lambda i=i: lbc.GetLoadsAndRestraints(i, _out_int()))
        if obj is None:
            continue
        kind, item_type = classify_item(
            sess._try(lambda o=obj: o.Type),
            sess._try(lambda o=obj: o.RestraintType),
            sess._try(lambda o=obj: o.ForceType),
        )
        entry = setup_item(
            sess._try(lambda o=obj: o.Name, ""),
            kind,
            item_type,
            sess._try(lambda o=obj: o.EntityCount),
            sess._try(lambda o=obj: o.State),
        )
        items.append({**entry, "_owner": "lbc"})
    contacts = sess._try(lambda: study.ContactManager)
    if contacts is not None:
        from .simulation_assembly import contact_type_name

        sess.flag(contacts, "GetContactSetAt")
        for i in range(int(sess._try(lambda: contacts.ContactSetCount, 0) or 0)):
            obj = sess._try(lambda i=i: contacts.GetContactSetAt(i))
            if obj is None:
                continue
            source = _int(sess._try(lambda o=obj: o.SourceEntityCount)) or 0
            target = _int(sess._try(lambda o=obj: o.TargetEntityCount)) or 0
            entry = setup_item(
                sess._try(lambda o=obj: o.ContactName, ""),
                "contact_set",
                contact_type_name(sess._try(lambda o=obj: o.ContactSetType))
                or "contact",
                source + target,
                sess._try(lambda o=obj: o.State),
            )
            items.append({**entry, "_owner": "contacts"})
    mesh = sess.flag(study.Mesh, "GetMeshControlAt")
    for i in range(int(sess._try(lambda: mesh.MeshControlCount, 0) or 0)):
        obj = sess._try(lambda i=i: mesh.GetMeshControlAt(i))
        if obj is None:
            continue
        entry = setup_item(
            sess._try(lambda o=obj: o.Name, ""),
            "mesh_control",
            "mesh_control",
            sess._try(lambda o=obj: o.EntityCount),
            None,  # a live control reads State 1; its meaning is unknown
        )
        items.append({**entry, "_owner": "mesh"})
    return items


# From Anoymoboy's SolidworksMCP-python: simulation_setup.py:public @ d67c0deb.
def public(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The listing without the internal ``_owner`` keys."""
    return [{k: v for k, v in item.items() if not k.startswith("_")} for item in items]


# From Anoymoboy's SolidworksMCP-python: simulation_setup.py:delete_item @ d67c0deb.
# SolidWorks calls: ContactManager, DeleteContactSet, Mesh, DeleteMeshControl,
#   LoadsAndRestraintsManager, DeleteLoadsAndRestraints.
def delete_item(sess: Any, study: Any, item: dict[str, Any]) -> None:
    """Delete one listed item with its manager's call (they return nothing)."""
    name = item["name"]
    if item["_owner"] == "contacts":
        manager = sess.flag(study.ContactManager, "DeleteContactSet")
        manager.DeleteContactSet(name)
    elif item["_owner"] == "mesh":
        mesh = sess.flag(study.Mesh, "DeleteMeshControl")
        mesh.DeleteMeshControl(name)
    else:
        lbc = sess.flag(study.LoadsAndRestraintsManager, "DeleteLoadsAndRestraints")
        lbc.DeleteLoadsAndRestraints(name)


class SolidWorksSimulationSetupMixin:
    """Listing and removing a study's items (see the module docstring)."""

    currentModel: Any

    # From Anoymoboy's SolidworksMCP-python: simulation_setup.py:list_study_setup @ d67c0deb.
    # SolidWorks calls: Name.
    async def list_study_setup(self, study: str | None = None) -> Any:
        """The ``list_study_setup`` tool (``tools/simulation.py``)."""
        from .simulation_assembly import study_doc_problem

        failure = study_doc_problem(self, "list_study_setup")
        if failure:
            return failure

        def _list(sess: Any) -> dict[str, Any]:
            target = sess.study(study)
            items = public(read_setup(sess, target))
            return {
                "study": str(target.Name),
                "items": items,
                "counts": kind_counts(items),
            }

        return self._sim("list_study_setup", _list)  # type: ignore[attr-defined]

    # From Anoymoboy's SolidworksMCP-python: simulation_setup.py:remove_study_item @ d67c0deb.
    # SolidWorks calls: Name, Results.
    async def delete_study_item(self, name: str, study: str | None = None) -> Any:
        """The ``delete_study_item`` tool (``tools/simulation.py``)."""
        from .simulation import _invalid
        from .simulation_assembly import study_doc_problem

        try:
            wanted = validate_item_name(name)
        except ValueError as exc:
            return _invalid(str(exc))
        failure = study_doc_problem(self, "delete_study_item")
        if failure:
            return failure

        def _remove(sess: Any) -> dict[str, Any]:
            target = sess.study(study)
            study_name = str(target.Name)
            before = read_setup(sess, target)
            item = find_item(before, wanted, study_name)
            had_results = sess._try(lambda: target.Results) is not None
            delete_item(sess, target, item)
            after = read_setup(sess, target)
            if len(after) != len(before) - 1 or any(
                i["name"] == item["name"] and i["_owner"] == item["_owner"]
                for i in after
            ):
                raise RuntimeError(
                    f"SOLIDWORKS did not remove {item['name']!r} from study "
                    f"{study_name!r}."
                )
            left = public(after)
            return {
                "study": study_name,
                "removed": {k: item[k] for k in ("name", "kind", "type")},
                "counts": kind_counts(left),
                "results_stale": had_results,
            }

        return self._sim("delete_study_item", _remove)  # type: ignore[attr-defined]


# ---- mesh controls (pure) ----------------------------------------------------------

#: ``swsMeshControlError_e`` names (``cosworks.tlb``), without the prefix.
MESH_CONTROL_ERRORS = {
    1: "NoEntityAtIndex",
    2: "EntityAlreadyExists",
    3: "NoEntities",
    4: "SelectVerticesEdgesFacesBodiesOrComponents",
    5: "SelectFaceEdgeOrVertex",
    6: "ElementSize",
    7: "NumberOfLayers",
}
#: The growth ratio's range and default (SOLIDWORKS' own default is 1.4).
RATIO_RANGE = (1.1, 3.0)
DEFAULT_RATIO = 1.5
#: How far a point may be from the edge it names, m.
ON_EDGE_M = 1e-5


# From Anoymoboy's SolidworksMCP-python: simulation_setup.py:_positive @ a6670738.
def _positive(value: Any, label: str) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value <= 0
    ):
        raise ValueError(f"{label} must be a positive number (got {value!r}).")
    return float(value)


# From Anoymoboy's SolidworksMCP-python: simulation_setup.py:validate_edge_points @ a6670738.
def validate_edge_points(edges: Any) -> list[Any]:
    """``edges`` items: ``[x, y, z]`` mm points, or ``{component, point_mm}``.

    Raises:
        ValueError: When the list is empty or an item is neither form.
    """
    from .simulation_assembly import component_item

    if not isinstance(edges, (list, tuple)) or not edges:
        raise ValueError(
            "edges must be a non-empty list of [x, y, z] points (mm) on edges, or "
            '{"component", "point_mm"} items on an assembly.'
        )
    items: list[Any] = []
    for item in edges:
        if isinstance(item, dict):
            items.append(component_item(item))
        elif (
            isinstance(item, (list, tuple))
            and len(item) == 3
            and all(
                isinstance(c, (int, float)) and not isinstance(c, bool) for c in item
            )
        ):
            items.append([float(c) for c in item])
        else:
            raise ValueError(f"Edge {item!r} is not an [x, y, z] point in mm.")
    return items


# From Anoymoboy's SolidworksMCP-python: simulation_setup.py:normalize_mesh_control @ a6670738.
def normalize_mesh_control(
    faces: Any, edges: Any, element_size_mm: Any, ratio: Any
) -> tuple[str, list[Any], float, float]:
    """Check an ``add_mesh_control`` request.

    Returns:
        tuple: ``(where, items, element_size_mm, ratio)``, ``where`` being
        ``faces`` or ``edges``.

    Raises:
        ValueError: With a sentence saying what is wrong.
    """
    from .simulation import validate_faces

    if (faces is None) == (edges is None):
        raise ValueError("add_mesh_control needs faces or edges (one of them).")
    size = _positive(element_size_mm, "element_size_mm")
    growth = DEFAULT_RATIO if ratio is None else _positive(ratio, "ratio")
    low, high = RATIO_RANGE
    if not low <= growth <= high:
        raise ValueError(f"ratio must be from {low} to {high} (got {ratio!r}).")
    if faces is not None:
        return "faces", validate_faces(faces), size, growth
    return "edges", validate_edge_points(edges), size, growth


# From Anoymoboy's SolidworksMCP-python: simulation_setup.py:check_control_size @ a6670738.
def check_control_size(size: float, global_size: float | None) -> None:
    """Refuse a control size not below the study's global element size."""
    if global_size is not None and size >= global_size:
        raise ValueError(
            f"element_size_mm {size} is not below the study's global element size "
            f"({round(global_size, 4)} mm); a mesh control only refines. Give a "
            "smaller size."
        )


# From Anoymoboy's SolidworksMCP-python: simulation_setup.py:mesh_control_entry @ a6670738.
def mesh_control_entry(name: Any, size: Any, ratio: Any, count: Any) -> dict[str, Any]:
    """One mesh control as the replies give it (unreadable values None)."""

    def number(value: Any) -> float | None:
        try:
            return round(float(value), 4)
        except (TypeError, ValueError):
            return None

    return {
        "name": str(name),
        "element_size_mm": number(size),
        "ratio": number(ratio),
        "entity_count": _int(count),
    }


# ---- mesh controls (COM) -----------------------------------------------------------


# From Anoymoboy's SolidworksMCP-python: simulation_setup.py:edge_at_point @ a6670738.
# SolidWorks calls: GetEdges, GetClosestPointOn.
def edge_at_point(
    adapter: Any, faces: list[Any], point: list[float], label: str
) -> Any:
    """``(edge, description)`` of the edge through ``point`` (mm).

    Raises:
        LookupError: When the point is on no face, or on no edge of it.
    """
    from .face_selection import FaceEdgeSelector, _attempt, _flag, describe_edge

    try:
        face = FaceEdgeSelector(adapter).face_at_point(faces, point)
    except LookupError:
        raise LookupError(
            f"Edge {label}: {point} mm is on no face of the model; give a point "
            "on the edge."
        ) from None
    q = [c / 1000.0 for c in point]
    best = None
    for edge in _attempt(adapter, lambda: face.handle.GetEdges()) or []:
        _flag(adapter, edge, "GetClosestPointOn")
        closest = _attempt(adapter, lambda e=edge: list(e.GetClosestPointOn(*q)))
        if not closest or len(closest) < 3:
            continue
        d = math.dist(closest[:3], q)
        if best is None or d < best[0]:
            best = (d, edge)
    if best is None or best[0] > ON_EDGE_M:
        raise LookupError(
            f"Edge {label}: {point} mm is on a face but on none of its edges; give "
            "a point on the edge."
        )
    return best[1], describe_edge(adapter, best[1])


# From Anoymoboy's SolidworksMCP-python: simulation_setup.py:resolve_edges @ a6670738.
def resolve_edges(adapter: Any, items: list[Any]) -> tuple[list[Any], list[dict]]:
    """``(edges, summaries)`` for validated ``edges`` items, all or nothing."""
    from .face_selection import FaceEdgeSelector
    from .simulation_assembly import (
        check_items_for_document,
        find_components,
        is_assembly,
    )

    assembly = is_assembly(adapter)
    check_items_for_document(items, assembly)
    selector = FaceEdgeSelector(adapter)
    handles, summaries = [], []
    if assembly:
        found = find_components(adapter, [item["component"] for item in items])
    else:
        part_faces = selector.faces()
    for item in items:
        if assembly:
            faces = selector.component_faces(found[item["component"]])
            point = item["point_mm"]
        else:
            faces, point = part_faces, item
        edge, info = edge_at_point(adapter, faces, point, repr(item))
        handles.append(edge)
        summary = {k: info[k] for k in ("curve", "radius_mm") if k in info}
        if assembly:
            summary["component"] = item["component"]
        summaries.append(summary)
    return handles, summaries


# From Anoymoboy's SolidworksMCP-python: simulation_setup.py:read_mesh_controls @ a6670738.
# SolidWorks calls: Mesh, MeshControlCount, GetMeshControlAt, Name, ElementSize, Ratio,
#   EntityCount.
def read_mesh_controls(sess: Any, study: Any) -> list[dict[str, Any]]:
    """Every mesh control of a study (name, size, ratio, entity count)."""
    mesh = sess.flag(study.Mesh, "GetMeshControlAt")
    controls = []
    for i in range(int(sess._try(lambda: mesh.MeshControlCount, 0) or 0)):
        obj = sess._try(lambda i=i: mesh.GetMeshControlAt(i))
        if obj is None:
            continue
        controls.append(
            mesh_control_entry(
                sess._try(lambda o=obj: o.Name, ""),
                sess._try(lambda o=obj: o.ElementSize),
                sess._try(lambda o=obj: o.Ratio),
                sess._try(lambda o=obj: o.EntityCount),
            )
        )
    return controls


# From Anoymoboy's SolidworksMCP-python: simulation_setup.py:global_element_size @ a6670738.
# SolidWorks calls: Mesh, GetDefaultElementSizeAndTolerance.
def global_element_size(sess: Any, study: Any) -> float | None:
    """The study's default (global) element size, mm; None when unread."""
    from .simulation import _MESH_MM, _code, _out_double

    mesh = sess.flag(study.Mesh, "GetDefaultElementSizeAndTolerance")
    element, tolerance = _out_double(), _out_double()
    sess._try(
        lambda: mesh.GetDefaultElementSizeAndTolerance(_MESH_MM, element, tolerance)
    )
    try:
        size = float(_code(element))
    except (TypeError, ValueError):
        return None
    return size if size > 0 else None


class SolidWorksSimulationMeshControlMixin:
    """Local mesh refinement on faces or edges (``add_mesh_control``)."""

    currentModel: Any

    # From Anoymoboy's SolidworksMCP-python: simulation_setup.py:add_mesh_control @ a6670738.
    # SolidWorks calls: Mesh, ApplyMeshControl, MeshControlBeginEdit, Units,
    #   ElementSize, Ratio, MeshControlEndEdit, Name, EntityCount, MeshState.
    async def add_mesh_control(
        self,
        faces: list[Any] | None = None,
        edges: list[Any] | None = None,
        element_size_mm: float = 0.0,
        ratio: float | None = None,
        study: str | None = None,
    ) -> Any:
        """The ``add_mesh_control`` tool (``tools/simulation.py``)."""
        from .simulation import (
            _MESH_CURRENT,
            _MESH_MM,
            _code,
            _invalid,
            _out_int,
            _variant,
            error_name,
        )
        from .simulation_assembly import study_doc_problem

        try:
            where, items, size, growth = normalize_mesh_control(
                faces, edges, element_size_mm, ratio
            )
        except ValueError as exc:
            return _invalid(str(exc))
        failure = study_doc_problem(self, "add_mesh_control")
        if failure:
            return failure

        def _control(sess: Any) -> dict[str, Any]:
            target = sess.study(study)
            default = global_element_size(sess, target)
            check_control_size(size, default)
            if where == "faces":
                handles, summaries = sess.resolve_faces(items)
            else:
                handles, summaries = resolve_edges(self, items)
            mesh = sess.flag(target.Mesh, "ApplyMeshControl")
            err = _out_int()
            control = mesh.ApplyMeshControl(_variant("entities", handles), err)
            if control is None or _code(err) not in (0, None):
                raise RuntimeError(
                    "SOLIDWORKS did not add the mesh control: "
                    f"{error_name(MESH_CONTROL_ERRORS, _code(err))}."
                )
            sess.flag(control, "MeshControlBeginEdit", "MeshControlEndEdit")
            control.MeshControlBeginEdit()
            control.Units = _MESH_MM
            control.ElementSize = size
            control.Ratio = growth
            code = control.MeshControlEndEdit()
            if code not in (0, None):
                raise RuntimeError(
                    "SOLIDWORKS refused the mesh control settings: "
                    f"{error_name(MESH_CONTROL_ERRORS, code)}."
                )
            entry = mesh_control_entry(
                sess._try(lambda: control.Name, ""),
                sess._try(lambda: control.ElementSize),
                sess._try(lambda: control.Ratio),
                sess._try(lambda: control.EntityCount),
            )
            if (
                entry["element_size_mm"] is None
                or abs(entry["element_size_mm"] - size) > 1e-6
            ):
                raise RuntimeError(
                    f"SOLIDWORKS kept the mesh control at {entry['element_size_mm']} "
                    f"mm, not {size} mm."
                )
            current = sess._try(lambda: target.Mesh.MeshState) == _MESH_CURRENT
            return {
                "study": str(target.Name),
                **entry,
                where: summaries,
                "global_element_size_mm": None
                if default is None
                else round(default, 4),
                "note": (
                    "The study's mesh predates this control: call create_study_mesh to "
                    "apply it before run_study."
                    if current
                    else "The next create_study_mesh or run_study applies it."
                ),
            }

        return self._sim("add_mesh_control", _control)  # type: ignore[attr-defined]
