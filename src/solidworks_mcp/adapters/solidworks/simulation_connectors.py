"""Bolt and pin connectors on assembly studies.

Measured live on SOLIDWORKS 2025 (the author's pitfall #56):

* ``AddBoltConnector(0, head, nut, err)`` (0: standard bolt with nut) takes the
  hole rim **edges**; the hole cylinders give err 11 (select edge). The shank
  diameter, preload and material are set between ``BoltConnectorBeginEdit``
  and ``BoltConnectorEndEdit``; the head diameter is derived when not set.
* The preload is a torque unless ``PreLoadForceType`` is set to axial (0,
  ``swsPreloadForce_e``): left as the default, 1000 N reads as 1000 N·m and
  solves to about 1.25 MN axial on a 4 mm bolt (nut factor 0.2). The adapter
  sets the type and SI units (``BoltUnit`` 0) before the value, and checks
  both after ``BoltConnectorEndEdit``.
* Two solver dialogs stop ``RunAnalysis`` on a bolt: a zero preload, and no
  contact set between the bolted components. ``add_bolt_connector`` refuses
  both setups.
* ``AddPinConnector(faces_a, faces_b, err)`` takes the hole cylinders;
  ``IncludeTypeWithKey`` stops rotation about the pin.
* ``ICWResults.GetConnectorForces2(1, name, 0, err)`` returns 16 values per
  location: shear x, y, z, resultant; axial x, y, z, signed (tension
  positive); bending x, y, z, resultant; torque x, y, z, signed; in N and N·m.
  Connectors are the loads-and-restraints items of type 36 (bolt) and 34
  (pin), named by ``Name``.

Pure helpers first (no COM, unit-tested directly), then the COM side.

Adapted from Anoymoboy's SolidworksMCP-python (MIT), with the author's leave
and with thanks: https://github.com/Anoymoboy/SolidworksMCP-python,
``adapters/solidworks/simulation_connectors.py``. The comment above each function names the commit it
comes from and the SolidWorks calls it makes. "Live" and "measured" in this
file are the author's runs, on SolidWorks 2025. It has not run here: the
licence we test with refuses Simulation.
"""

from __future__ import annotations

import math
from typing import Any

from .simulation_assembly import (
    ASSEMBLY_ONLY,
    DEFAULT_LIBRARY,
    check_contact_components,
    check_items_for_document,
    component_item,
    find_components,
    is_assembly,
    resolve_component_items,
    study_doc_problem,
)

#: ``ICWLoadsAndRestraints.Type`` of each connector kind.
CONNECTOR_TYPES = {36: "bolt", 34: "pin"}
#: The bolt material when none is given.
DEFAULT_BOLT_MATERIAL = "Alloy Steel"
#: A point is on a rim edge when it is this close to it (m).
_ON_EDGE_M = 1e-5
_STANDARD_BOLT = 0  # swsBoltType_e: standard with nut
_AXIAL_PRELOAD = 0  # swsPreloadForce_e: axial force (1 is torque)
_SI_UNITS = 0  # swsUnit_e: SI (N, mm)
_FORCE_UNITS_SI = 0  # GetConnectorForces2: N and N.m
_VALUES_PER_LOCATION = 16

#: ``swsBoltConnectorError_e`` names, without the prefix.
BOLT_ERRORS = dict(
    enumerate(
        (
            "Successful",
            "InvalidMesh",
            "NonLinearStudyAndPartDocument",
            "InvalidStudy",
            "SelectEntity",
            "SelectFaceWithConicalSurface",
            "SelectEdgeWithCircularLine",
            "SelectFaceWithCylindricalSurface",
            "SelectCylindricalThreadFace",
            "SelectConcentricEntities",
            "SelectDatumPlane",
            "SelectEdge",
            "SelectFace",
            "SameEntityHeadAndNut",
            "SelectAssemblyDocument",
            "NoObjectForNutOrHead",
            "SelectNutOrHead",
            "ArrayEmpty",
            "SelectCircularEdgeOnShells",
            "BoltDiameterTooLarge",
            "BodyExcludedFromAnalysis",
            "EdgeFromSameFace",
        )
    )
)
#: ``swsBoltConnectorEndEditError_e`` names (the ones a bolt edit can hit).
BOLT_EDIT_ERRORS = {
    3: "IncorrectHeadDiameter",
    7: "IncorrectShankDiameter",
    9: "SelectConcentricEntities",
    13: "DefineMaterial",
    14: "SpecifyPreloadValue",
    25: "BoltDiameterBiggerShankContactFaceDiameter",
    29: "IncorrectNutDiameter",
}
#: ``swsPinConnectorError_e`` names, without the prefix.
PIN_ERRORS = dict(
    enumerate(
        (
            "Succesful",
            "InvalidMesh",
            "NonlinearStudyPartDocument",
            "InvalidStudy",
            "NoObject",
            "SelectFace",
            "FaceNotCylindrical",
            "SelectConcentricCylindricalFacesForConnector",
            "ComponentConcentricFacesRadiiNotEqual",
            "InvalidArray",
            "SelectAssemblyDocument",
            "SelectFacesFromSameHoleForSource",
            "SelectFaceFromSameHoleForTarget",
            "NullOrEmptyArray",
            "EntitySameForComponents",
            "SelectDifferentBody",
            "ArrayEmtpy",
            "ArrayHasBeamBody",
            "SelectConcentricCylindricalFacesForConnection",
            "SelectCircularEdgesOnShells",
            "BodyExcludedFromAnalysis",
        )
    )
)


# From Anoymoboy's SolidworksMCP-python: simulation_connectors.py:_positive @ 2560b856.
def _positive(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be a positive number (got {value!r}).")
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise ValueError(f"{label} must be a positive number (got {value!r}).")
    return number


# From Anoymoboy's SolidworksMCP-python: simulation_connectors.py:rim_point @ 2560b856.
def rim_point(item: Any, label: str) -> dict[str, Any]:
    """A validated ``{"component", "point_mm"}`` point on a hole rim.

    Raises:
        ValueError: When ``item`` is not that shape.
    """
    if not isinstance(item, dict):
        raise ValueError(
            f"{label} must be {{'component': <instance name>, 'point_mm': [x, y, z]}}"
            f", a point on the rim of the hole where the bolt's "
            f"{label.split('_')[0]} sits, in that part's own coordinates "
            f"(got {item!r})."
        )
    return component_item(item)


# From Anoymoboy's SolidworksMCP-python: simulation_connectors.py:validate_bolt @ 2560b856.
def validate_bolt(
    head_edge: Any,
    nut_edge: Any,
    shank_diameter_mm: Any,
    head_diameter_mm: Any,
    preload_n: Any,
    material: Any,
) -> dict[str, Any]:
    """The checked ``add_bolt_connector`` inputs.

    Raises:
        ValueError: For a missing rim point, bolted parts that are one
            component, a size or preload that is not positive (a zero
            preload stops the solve in a SOLIDWORKS dialog), or a head no
            wider than the shank.
    """
    head = rim_point(head_edge, "head_edge")
    nut = rim_point(nut_edge, "nut_edge")
    if head["component"] == nut["component"]:
        raise ValueError(
            f"head_edge and nut_edge are both on {head['component']}: a bolt "
            "joins two components, so put the head on one and the nut on the "
            "other."
        )
    shank = _positive(shank_diameter_mm, "shank_diameter_mm")
    head_d = None
    if head_diameter_mm is not None:
        head_d = _positive(head_diameter_mm, "head_diameter_mm")
        if head_d <= shank:
            raise ValueError(
                f"head_diameter_mm ({head_d:g}) must be larger than "
                f"shank_diameter_mm ({shank:g})."
            )
    preload = _positive(
        preload_n,
        "preload_n (a zero preload stops the solve in a SOLIDWORKS dialog; "
        "1 N is negligible)",
    )
    name = str(material).strip() if material is not None else ""
    if not name:
        raise ValueError(
            "material must be a library material name, e.g. 'Alloy Steel'."
        )
    return {
        "head": head,
        "nut": nut,
        "shank_diameter_mm": shank,
        "head_diameter_mm": head_d,
        "preload_n": preload,
        "material": name,
    }


# From Anoymoboy's SolidworksMCP-python: simulation_connectors.py:joins @ 2560b856.
def joins(sets: list[tuple[set[str], set[str]]], first: str, second: str) -> bool:
    """True when a contact set has ``first`` on one side and ``second`` on the other."""
    return any(
        (first in a and second in b) or (second in a and first in b) for a, b in sets
    )


# From Anoymoboy's SolidworksMCP-python: simulation_connectors.py:no_contact_message @ 2560b856.
def no_contact_message(head: str, nut: str) -> str:
    """The error for a bolt between components with no contact set."""
    return (
        f"The study has no contact set between {head} and {nut}: SOLIDWORKS "
        "stops the solve of a bolt without one. Call add_contact_set with "
        f"contact_type 'no_penetration' between the touching faces of {head} "
        f"and {nut} first."
    )


# From Anoymoboy's SolidworksMCP-python: simulation_connectors.py:connector_force_entry @ 2560b856.
def connector_force_entry(name: str, kind: str, values: Any) -> dict[str, Any]:
    """One ``connector_forces`` entry from a ``GetConnectorForces2`` array.

    Raises:
        LookupError: When the array holds fewer than 16 values.
    """
    try:
        row = [float(v) for v in list(values or [])[:_VALUES_PER_LOCATION]]
    except (TypeError, ValueError):
        row = []
    if len(row) < _VALUES_PER_LOCATION:
        raise LookupError(f"SOLIDWORKS returned no forces for connector {name!r}.")
    return {
        "name": name,
        "type": kind,
        "shear_n": round(row[3], 4),
        "axial_n": round(row[7], 4),
        "bending_n_m": round(row[11], 6),
        "torque_n_m": round(row[15], 6),
    }


# From Anoymoboy's SolidworksMCP-python: simulation_connectors.py:with_connector_forces @ 2560b856.
def with_connector_forces(
    payload: dict[str, Any], forces: list[dict[str, Any]]
) -> dict[str, Any]:
    """``payload`` with ``connector_forces`` when the study has connectors."""
    return {**payload, "connector_forces": forces} if forces else payload


# ---- COM side ---------------------------------------------------------------------


# From Anoymoboy's SolidworksMCP-python: simulation_connectors.py:connectors @ 2560b856.
# SolidWorks calls: LoadsAndRestraintsManager, Count, GetLoadsAndRestraints, Type, Name.
def connectors(sess: Any, study: Any) -> list[tuple[Any, str, str]]:
    """``(item, name, kind)`` for each bolt and pin of the study."""
    from .simulation import _out_int

    lbc = sess.flag(study.LoadsAndRestraintsManager, "GetLoadsAndRestraints")
    out = []
    for i in range(int(sess._try(lambda: lbc.Count, 0) or 0)):
        item = sess._try(lambda i=i: lbc.GetLoadsAndRestraints(i, _out_int()))
        kind = CONNECTOR_TYPES.get(sess._try(lambda o=item: int(o.Type)))
        if item is not None and kind is not None:
            out.append((item, str(sess._try(lambda o=item: o.Name, "") or ""), kind))
    return out


# From Anoymoboy's SolidworksMCP-python: simulation_connectors.py:is_connector @ 2560b856.
# SolidWorks calls: Type.
def is_connector(sess: Any, item: Any) -> bool:
    """True for a bolt or pin item (not a fixture or load)."""
    return sess._try(lambda: int(item.Type)) in CONNECTOR_TYPES


# From Anoymoboy's SolidworksMCP-python: simulation_connectors.py:_component_name @ 2560b856.
# SolidWorks calls: GetComponent, Name2.
def _component_name(sess: Any, entity: Any) -> str | None:
    holder = sess.flag(entity, "GetComponent")
    component = sess._try(lambda: holder.GetComponent())
    name = sess._try(lambda: component.Name2) if component is not None else None
    return str(name) if name else None


# From Anoymoboy's SolidworksMCP-python: simulation_connectors.py:contact_sides @ 2560b856.
# SolidWorks calls: ContactManager, ContactSetCount, GetContactSetAt.
def contact_sides(sess: Any, study: Any) -> list[tuple[set[str], set[str]]]:
    """The component names on each side of every contact set of the study."""
    from .simulation import _out_int

    manager = sess.flag(study.ContactManager, "GetContactSetAt")
    sides = []
    for i in range(int(sess._try(lambda: manager.ContactSetCount, 0) or 0)):
        contact = sess._try(lambda i=i: manager.GetContactSetAt(i))
        if contact is None:
            continue
        sess.flag(contact, "GetSourceEntityAt", "GetTargetEntityAt")
        side_names = []
        for count, getter in (
            ("SourceEntityCount", "GetSourceEntityAt"),
            ("TargetEntityCount", "GetTargetEntityAt"),
        ):
            names = set()
            total = int(sess._try(lambda o=contact, c=count: getattr(o, c), 0) or 0)
            for j in range(total):
                entity = sess._try(
                    lambda o=contact, g=getter, j=j: getattr(o, g)(j, _out_int())
                )
                name = _component_name(sess, entity) if entity is not None else None
                if name:
                    names.add(name)
            side_names.append(names)
        sides.append((side_names[0], side_names[1]))
    return sides


# From Anoymoboy's SolidworksMCP-python: simulation_connectors.py:rim_edge @ 2560b856.
# SolidWorks calls: GetEdges, GetClosestPointOn.
def rim_edge(adapter: Any, component: Any, item: dict[str, Any]) -> tuple[Any, dict]:
    """``(edge, description)`` of the circular edge through ``item``'s point.

    Raises:
        LookupError: When no edge of the component passes through the point.
        ValueError: When the edge there is not circular.
    """
    from .face_selection import FaceEdgeSelector, _attempt, _flag, describe_edge

    selector = FaceEdgeSelector(adapter)
    name, point = item["component"], item["point_mm"]
    try:
        face = selector.face_at_point(selector.component_faces(component), point)
    except LookupError:
        raise LookupError(
            f"Edge {item!r}: no face of {name} at {point} mm (its own part "
            "coordinates); give a point on the rim of the hole."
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
    if best is None or best[0] > _ON_EDGE_M:
        raise LookupError(
            f"Edge {item!r}: {point} mm is on a face of {name} but on none of its "
            "edges; give a point on the rim of the hole."
        )
    info = describe_edge(adapter, best[1])
    if info.get("curve") != "circular":
        raise ValueError(
            f"Edge {item!r}: the edge of {name} there is {info.get('curve')}, not "
            "a hole's circular rim."
        )
    return best[1], {"component": name, "radius_mm": info.get("radius_mm")}


# From Anoymoboy's SolidworksMCP-python: simulation_connectors.py:_added_name @ 2560b856.
def _added_name(sess: Any, study: Any, before: set[str], kind: str) -> str | None:
    names = [n for _i, n, k in connectors(sess, study) if k == kind and n not in before]
    return names[-1] if names else None


# From Anoymoboy's SolidworksMCP-python: simulation_connectors.py:read_connector_forces @ 2560b856.
# SolidWorks calls: GetConnectorForces2.
def read_connector_forces(sess: Any, study: Any, results: Any) -> list[dict]:
    """``connector_forces`` entries for every bolt and pin of a solved study."""
    from .simulation import _out_int

    found = connectors(sess, study)
    if not found:
        return []
    sess.flag(results, "GetConnectorForces2")
    return [
        connector_force_entry(
            name,
            kind,
            sess._try(
                lambda n=name: results.GetConnectorForces2(
                    1, n, _FORCE_UNITS_SI, _out_int()
                )
            ),
        )
        for _item, name, kind in found
    ]


# From Anoymoboy's SolidworksMCP-python: simulation_connectors.py:connector_count @ 2560b856.
def connector_count(sess: Any, study: Any) -> int:
    """The study's number of bolts and pins."""
    return len(connectors(sess, study))


class SolidWorksSimulationConnectorMixin:
    """Bolt and pin connectors between the components of an assembly study."""

    currentModel: Any

    # From Anoymoboy's SolidworksMCP-python: simulation_connectors.py:_connector_gate @ 2560b856.
    def _connector_gate(self, operation: str) -> Any:
        failure = study_doc_problem(self, operation)
        if failure:
            return failure
        if not is_assembly(self):
            from .simulation import _invalid

            return _invalid(ASSEMBLY_ONLY.format(operation=operation))
        return None

    # From Anoymoboy's SolidworksMCP-python: simulation_connectors.py:add_bolt_connector @ 2560b856.
    # SolidWorks calls: LoadsAndRestraintsManager, AddBoltConnector,
    #   BoltConnectorBeginEdit, BoltShankDiameterValue, HeadDiameterValue, BoltUnit,
    #   PreLoadForceType, PreLoadForceValue, SetLibraryMaterial, BoltConnectorEndEdit,
    #   Name.
    async def add_bolt_connector(
        self,
        head_edge: Any,
        nut_edge: Any,
        shank_diameter_mm: float,
        head_diameter_mm: float | None = None,
        preload_n: float = 1.0,
        material: str = DEFAULT_BOLT_MATERIAL,
        study: str | None = None,
    ) -> Any:
        """The ``add_bolt_connector`` tool (``tools/simulation.py``)."""
        from .simulation import _code, _invalid, _out_int, _variant, error_name

        try:
            bolt = validate_bolt(
                head_edge,
                nut_edge,
                shank_diameter_mm,
                head_diameter_mm,
                preload_n,
                material,
            )
        except ValueError as exc:
            return _invalid(str(exc))
        failure = self._connector_gate("add_bolt_connector")
        if failure:
            return failure
        head, nut = bolt["head"], bolt["nut"]

        def _add(sess: Any) -> dict[str, Any]:
            target = sess.study(study)
            if not joins(
                contact_sides(sess, target), head["component"], nut["component"]
            ):
                raise ValueError(
                    no_contact_message(head["component"], nut["component"])
                )
            found = find_components(self, [head["component"], nut["component"]])
            head_edge_, head_info = rim_edge(self, found[head["component"]], head)
            nut_edge_, nut_info = rim_edge(self, found[nut["component"]], nut)
            before = {n for _i, n, _k in connectors(sess, target)}
            lbc = sess.flag(target.LoadsAndRestraintsManager, "AddBoltConnector")
            err = _out_int()
            added = lbc.AddBoltConnector(
                _STANDARD_BOLT,
                _variant("entities", [head_edge_]),
                _variant("entities", [nut_edge_]),
                err,
            )
            if added is None or _code(err) not in (0, None):
                raise ValueError(
                    "SOLIDWORKS refused the bolt: "
                    f"{error_name(BOLT_ERRORS, _code(err))}. Give points on the "
                    "circular rims of two coaxial holes, one per component."
                )
            sess.flag(
                added,
                "BoltConnectorBeginEdit",
                "BoltConnectorEndEdit",
                "SetLibraryMaterial",
            )
            added.BoltConnectorBeginEdit()
            added.BoltShankDiameterValue = bolt["shank_diameter_mm"]
            if bolt["head_diameter_mm"] is not None:
                added.HeadDiameterValue = bolt["head_diameter_mm"]
            added.BoltUnit = _SI_UNITS
            added.PreLoadForceType = _AXIAL_PRELOAD
            added.PreLoadForceValue = bolt["preload_n"]
            applied = sess._try(
                lambda: added.SetLibraryMaterial(DEFAULT_LIBRARY, bolt["material"])
            )
            code = added.BoltConnectorEndEdit()
            if code not in (0, None):
                raise ValueError(
                    "SOLIDWORKS refused the bolt's settings: "
                    f"{error_name(BOLT_EDIT_ERRORS, code)}. Check the diameters "
                    "against the holes."
                )
            kind = sess._try(lambda: added.PreLoadForceType)
            if kind is not None and kind != _AXIAL_PRELOAD:
                raise ValueError(
                    "SOLIDWORKS kept the bolt preload as a torque, so "
                    f"{bolt['preload_n']} would solve as N·m; delete the bolt "
                    "and add it again."
                )
            if applied is False:
                raise ValueError(
                    f"SOLIDWORKS did not apply the bolt material {bolt['material']!r};"
                    " give a material of its library, e.g. 'Alloy Steel'."
                )
            return {
                "study": target.Name,
                "name": _added_name(sess, target, before, "bolt"),
                "shank_diameter_mm": sess._try(lambda: added.BoltShankDiameterValue),
                "head_diameter_mm": sess._try(lambda: added.HeadDiameterValue),
                "preload_n": sess._try(lambda: added.PreLoadForceValue),
                "preload_type": "axial",
                "material": bolt["material"],
                "head_edge": head_info,
                "nut_edge": nut_info,
                "connector_count": connector_count(sess, target),
            }

        return self._sim("add_bolt_connector", _add)  # type: ignore[attr-defined]

    # From Anoymoboy's SolidworksMCP-python: simulation_connectors.py:add_pin_connector @ 2560b856.
    # SolidWorks calls: LoadsAndRestraintsManager, AddPinConnector,
    #   PinConnectorBeginEdit, IncludeTypeWithKey, PinConnectorEndEdit, Name.
    async def add_pin_connector(
        self,
        faces_a: list[Any],
        faces_b: list[Any],
        keyed: bool = False,
        study: str | None = None,
    ) -> Any:
        """The ``add_pin_connector`` tool (``tools/simulation.py``)."""
        from .simulation import (
            _code,
            _invalid,
            _out_int,
            _variant,
            error_name,
            validate_faces,
        )

        try:
            items_a = validate_faces(faces_a)
            items_b = validate_faces(faces_b)
        except ValueError as exc:
            return _invalid(str(exc))
        failure = self._connector_gate("add_pin_connector")
        if failure:
            return failure
        try:
            check_items_for_document(items_a + items_b, True)
            check_contact_components(items_a, items_b)
        except ValueError as exc:
            return _invalid(str(exc).replace("a contact set", "a pin"))

        def _add(sess: Any) -> dict[str, Any]:
            target = sess.study(study)
            handles_a, summaries_a = resolve_component_items(self, items_a)
            handles_b, summaries_b = resolve_component_items(self, items_b)
            before = {n for _i, n, _k in connectors(sess, target)}
            lbc = sess.flag(target.LoadsAndRestraintsManager, "AddPinConnector")
            err = _out_int()
            added = lbc.AddPinConnector(
                _variant("entities", handles_a), _variant("entities", handles_b), err
            )
            if added is None or _code(err) not in (0, None):
                raise ValueError(
                    "SOLIDWORKS refused the pin: "
                    f"{error_name(PIN_ERRORS, _code(err))}. Give the cylindrical "
                    "faces of coaxial holes of equal radius, on two components."
                )
            sess.flag(added, "PinConnectorBeginEdit", "PinConnectorEndEdit")
            added.PinConnectorBeginEdit()
            added.IncludeTypeWithKey = bool(keyed)
            code = added.PinConnectorEndEdit()
            if code not in (0, None):
                raise ValueError(
                    f"SOLIDWORKS refused the pin's settings (error {code})."
                )
            return {
                "study": target.Name,
                "name": _added_name(sess, target, before, "pin"),
                "keyed": bool(sess._try(lambda: added.IncludeTypeWithKey, keyed)),
                "faces_a": summaries_a,
                "faces_b": summaries_b,
                "connector_count": connector_count(sess, target),
            }

        return self._sim("add_pin_connector", _add)  # type: ignore[attr-defined]
