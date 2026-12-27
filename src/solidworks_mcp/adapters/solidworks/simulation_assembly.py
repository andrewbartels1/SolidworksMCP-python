"""Simulation studies on assemblies.

Measured live on SOLIDWORKS 2025 (the author's pitfall #56):

* An assembly face is named by its component instance name and a point in
  that component's part coordinates, as ``add_mate`` takes it; the faces
  ``FaceEdgeSelector.component_faces`` returns work as Simulation entities.
* ``ICWSolidManager.SetLibraryMaterialToAllBodiesByCompName`` sets one
  component's material in a study.
* ``ICWContactManager.CreateContactSet(code, faces_a, faces_b, err)`` adds a
  contact set: code 0 no penetration, 1 bonded, 2 free (3 gives err 11);
  ``ContactSetType`` reads them back as 0, 1 and 3. ``SetGlobalContact``
  reads back but does not change the solve, so there is no tool for it.
  Frequency and buckling studies solve a no-penetration set as bonded.

Pure helpers first (no COM, unit-tested directly), then the COM side.

Adapted from Anoymoboy's SolidworksMCP-python (MIT), with the author's leave
and with thanks: https://github.com/Anoymoboy/SolidworksMCP-python,
``adapters/solidworks/simulation_assembly.py``. The comment above each function names the commit it
comes from and the SolidWorks calls it makes. "Live" and "measured" in this
file are the author's runs, on SolidWorks 2025. It has not run here: the
licence we test with refuses Simulation.
"""

from __future__ import annotations

from typing import Any

_PART, _ASSEMBLY = 1, 2  # swDocumentTypes_e
#: What the simulation tools accept, by ``swDocumentTypes_e`` value.
_STUDY_DOCS = {_PART: "part", _ASSEMBLY: "assembly"}
#: The library ``set_study_material`` uses when none is given.
DEFAULT_LIBRARY = "SOLIDWORKS Materials"
#: ``add_contact_set`` types and their ``CreateContactSet`` codes.
CONTACT_TYPES = {"no_penetration": 0, "bonded": 1, "free": 2}
#: ``ICWContactSet.ContactSetType`` read-back codes.
CONTACT_READ_BACK = {0: "no_penetration", 1: "bonded", 3: "free"}
#: Study types that solve every contact set as bonded.
BONDED_ONLY_STUDIES = ("frequency", "buckling")
#: The error for a contact or connector tool on a part.
ASSEMBLY_ONLY = (
    "{operation}: contacts and connectors join components of an assembly, "
    "and the active document is a part."
)


# From Anoymoboy's SolidworksMCP-python: simulation_assembly.py:component_item @ c9f9b808.
def component_item(item: Any) -> dict[str, Any]:
    """A validated ``{"component", "point_mm"}`` face item.

    Raises:
        ValueError: When the component is blank or the point is not three
            numbers.
    """
    name = item.get("component")
    point = item.get("point_mm")
    if not isinstance(name, str) or not name.strip():
        raise ValueError(
            f"Face {item!r} needs a component: the instance name, as "
            "list_components reports it (e.g. 'Plate-1')."
        )
    if (
        not isinstance(point, (list, tuple))
        or len(point) != 3
        or not all(
            isinstance(c, (int, float)) and not isinstance(c, bool) for c in point
        )
    ):
        raise ValueError(
            f"Face {item!r} needs point_mm: [x, y, z] in mm, in the component's "
            "own part coordinates."
        )
    return {"component": name.strip(), "point_mm": [float(c) for c in point]}


# From Anoymoboy's SolidworksMCP-python: simulation_assembly.py:needs_component_message @ c9f9b808.
def needs_component_message(item: Any) -> str:
    """The error for a part-style face item on an assembly."""
    return (
        f"Face {item!r} has no component. On an assembly, name each face as "
        '{"component": <instance name>, "point_mm": [x, y, z]}, the point in '
        "that part's own coordinates (as add_mate takes it); list_faces with "
        "component lists them."
    )


# From Anoymoboy's SolidworksMCP-python: simulation_assembly.py:component_on_part_message @ c9f9b808.
def component_on_part_message(item: Any) -> str:
    """The error for a component face item on a part."""
    return (
        f"Face {item!r} names a component, but the active document is a part: "
        "give a face_id from list_faces or an [x, y, z] point in mm."
    )


# From Anoymoboy's SolidworksMCP-python: simulation_assembly.py:check_items_for_document @ c9f9b808.
def check_items_for_document(items: list[Any], assembly: bool) -> None:
    """Refuse face items of the wrong form for the active document.

    Raises:
        ValueError: Naming the first item of the wrong form.
    """
    for item in items:
        if assembly and not isinstance(item, dict):
            raise ValueError(needs_component_message(item))
        if not assembly and isinstance(item, dict):
            raise ValueError(component_on_part_message(item))


# From Anoymoboy's SolidworksMCP-python: simulation_assembly.py:normalize_contact_type @ f5b0f408.
def normalize_contact_type(value: Any) -> str:
    """``bonded``, ``no_penetration`` or ``free``.

    Raises:
        ValueError: For any other value.
    """
    text = str(value).strip().lower().replace(" ", "_").replace("-", "_")
    if text not in CONTACT_TYPES:
        raise ValueError(
            f"contact_type must be one of {', '.join(CONTACT_TYPES)} (got {value!r})."
        )
    return text


# From Anoymoboy's SolidworksMCP-python: simulation_assembly.py:contact_type_name @ f5b0f408.
def contact_type_name(code: Any) -> str | None:
    """The type name for a ``ContactSetType`` read-back, None when unknown."""
    try:
        return CONTACT_READ_BACK.get(int(code))
    except (TypeError, ValueError):
        return None


# From Anoymoboy's SolidworksMCP-python: simulation_assembly.py:check_contact_components @ f5b0f408.
def check_contact_components(
    items_a: list[dict[str, Any]], items_b: list[dict[str, Any]]
) -> None:
    """Refuse contact groups that share a component.

    Raises:
        ValueError: Naming the components in both groups.
    """
    shared = sorted(
        {item["component"] for item in items_a}
        & {item["component"] for item in items_b}
    )
    if shared:
        raise ValueError(
            f"faces_a and faces_b are both on {', '.join(shared)}: a contact set "
            "joins two components, so put each group on a different one."
        )


# From Anoymoboy's SolidworksMCP-python: simulation_assembly.py:check_contact_for_study @ f5b0f408.
def check_contact_for_study(contact_type: str, study_type: str) -> None:
    """Refuse a non-bonded contact set on a frequency or buckling study.

    Raises:
        ValueError: When SOLIDWORKS would solve the set as bonded.
    """
    if study_type in BONDED_ONLY_STUDIES and contact_type != "bonded":
        raise ValueError(
            f"A {study_type} study takes bonded contact sets only: SOLIDWORKS "
            f"solves {contact_type} as bonded there. Use a static study for "
            f"{contact_type} contact."
        )


# ---- COM side ---------------------------------------------------------------------


# From Anoymoboy's SolidworksMCP-python: simulation_assembly.py:study_doc_problem @ c9f9b808.
def study_doc_problem(adapter: Any, operation: str) -> Any:
    """ERROR result unless a part or an assembly is active."""
    from ..base import AdapterResult, AdapterResultStatus
    from .io import _doc_type

    if not adapter.currentModel:
        return AdapterResult(status=AdapterResultStatus.ERROR, error="No active model")
    doc_type = _doc_type(adapter)
    if doc_type is not None and doc_type not in _STUDY_DOCS:
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error=(
                f"{operation} requires an active part or assembly document "
                f"(active document type is {doc_type})."
            ),
        )
    return None


# From Anoymoboy's SolidworksMCP-python: simulation_assembly.py:is_assembly @ c9f9b808.
def is_assembly(adapter: Any) -> bool:
    """True when the active document is an assembly."""
    from .io import _doc_type

    return _doc_type(adapter) == _ASSEMBLY


# From Anoymoboy's SolidworksMCP-python: simulation_assembly.py:find_components @ c9f9b808.
def find_components(adapter: Any, names: list[str]) -> dict[str, Any]:
    """``IComponent2`` by instance name in the active assembly.

    Raises:
        LookupError: Naming the missing components and listing what the
            assembly holds.
    """
    from .io import _find_components, _sw_type_info

    assembly = _sw_type_info.flagged(adapter.currentModel, "IAssemblyDoc")
    try:
        return _find_components(adapter, assembly, sorted(set(names)))
    except Exception as exc:  # noqa: BLE001 - _find_components raises Exception
        raise LookupError(str(exc)) from None


# From Anoymoboy's SolidworksMCP-python: simulation_assembly.py:resolve_component_items @ c9f9b808.
def resolve_component_items(
    adapter: Any, items: list[dict[str, Any]]
) -> tuple[list[Any], list[dict[str, Any]]]:
    """``(faces, summaries)`` for ``{"component", "point_mm"}`` items.

    Raises:
        LookupError: For an unknown component, or a point on no face of it.
    """
    from .face_selection import FaceEdgeSelector
    from .simulation_support import FaceInspector

    found = find_components(adapter, [item["component"] for item in items])
    selector = FaceEdgeSelector(adapter)
    inspector = FaceInspector(adapter)
    handles, summaries = [], []
    for item in items:
        name, point = item["component"], item["point_mm"]
        try:
            face = selector.face_at_point(
                selector.component_faces(found[name]), point
            ).handle
        except LookupError:
            raise LookupError(
                f"Face {item!r}: no face of {name} at {point} mm (its own part "
                "coordinates); list_faces with component lists its faces."
            ) from None
        handles.append(face)
        summary = inspector.summary(face)
        summaries.append(
            {
                "component": name,
                "surface": summary.get("surface"),
                "area_mm2": summary.get("area_mm2"),
            }
        )
    return handles, summaries


# From Anoymoboy's SolidworksMCP-python: simulation_assembly.py:set_component_materials @ c9f9b808.
# SolidWorks calls: SolidManager, ComponentCount, GetComponentAt, ComponentName,
#   SetLibraryMaterialToAllBodiesByCompName.
def set_component_materials(
    sess: Any, study: Any, component: str | None, library: str, material: str
) -> list[str]:
    """Apply ``material`` to one component of an assembly study, or to all.

    Returns:
        list[str]: The components changed.

    Raises:
        LookupError: When ``component`` is not in the study.
        RuntimeError: When SOLIDWORKS refuses the material.
    """
    from .simulation import _out_int

    manager = sess.flag(
        study.SolidManager, "GetComponentAt", "SetLibraryMaterialToAllBodiesByCompName"
    )
    names = []
    for index in range(int(sess._try(lambda: manager.ComponentCount, 0) or 0)):
        part = sess._try(lambda i=index: manager.GetComponentAt(i, _out_int()))
        name = sess._try(lambda p=part: p.ComponentName)
        if name:
            names.append(str(name))
    if component is not None and component not in names:
        raise LookupError(
            f"Component {component!r} is not in the study (it holds: "
            f"{', '.join(names) or 'none'})."
        )
    targets = [component] if component is not None else names
    for name in targets:
        code = manager.SetLibraryMaterialToAllBodiesByCompName(name, library, material)
        if code not in (0, None):
            raise RuntimeError(
                f"SOLIDWORKS did not apply {material!r} to {name} (error {code})."
            )
    return targets


# From Anoymoboy's SolidworksMCP-python: simulation_assembly.py:contact_set_count @ f5b0f408.
# SolidWorks calls: ContactManager, ContactSetCount.
def contact_set_count(sess: Any, study: Any) -> int:
    """The study's number of contact sets (0 when unreadable)."""
    manager = sess._try(lambda: study.ContactManager)
    if manager is None:
        return 0
    return int(sess._try(lambda: manager.ContactSetCount, 0) or 0)


class SolidWorksSimulationAssemblyMixin:
    """Contact sets between the components of an assembly study."""

    currentModel: Any

    # From Anoymoboy's SolidworksMCP-python: simulation_assembly.py:add_contact_set @ f5b0f408.
    # SolidWorks calls: AnalysisType, ContactManager, CreateContactSet, ContactName,
    #   ContactSetType, Name.
    async def add_contact_set(
        self,
        faces_a: list[Any],
        faces_b: list[Any],
        contact_type: str = "no_penetration",
        study: str | None = None,
    ) -> Any:
        """The ``add_contact_set`` tool (``tools/simulation.py``)."""
        from .simulation import (
            _code,
            _invalid,
            _out_int,
            _variant,
            study_type_name,
            validate_faces,
        )

        try:
            kind = normalize_contact_type(contact_type)
            items_a = validate_faces(faces_a)
            items_b = validate_faces(faces_b)
        except ValueError as exc:
            return _invalid(str(exc))
        failure = study_doc_problem(self, "add_contact_set")
        if failure:
            return failure
        if not is_assembly(self):
            return _invalid(ASSEMBLY_ONLY.format(operation="add_contact_set"))
        try:
            check_items_for_document(items_a + items_b, True)
            check_contact_components(items_a, items_b)
        except ValueError as exc:
            return _invalid(str(exc))

        def _add(sess: Any) -> dict[str, Any]:
            target = sess.study(study)
            check_contact_for_study(
                kind, study_type_name(sess._try(lambda: target.AnalysisType, 0))
            )
            handles_a, summaries_a = resolve_component_items(self, items_a)
            handles_b, summaries_b = resolve_component_items(self, items_b)
            manager = sess.flag(target.ContactManager, "CreateContactSet")
            err = _out_int()
            contact = manager.CreateContactSet(
                CONTACT_TYPES[kind],
                _variant("entities", handles_a),
                _variant("entities", handles_b),
                err,
            )
            if contact is None or _code(err) not in (0, None):
                raise RuntimeError(
                    f"SOLIDWORKS did not add the contact set (error {_code(err)})."
                )
            name = sess._try(lambda: contact.ContactName)
            read_back = contact_type_name(sess._try(lambda: contact.ContactSetType))
            return {
                "study": target.Name,
                "name": str(name) if name else None,
                "contact_type": read_back or kind,
                "faces_a": summaries_a,
                "faces_b": summaries_b,
                "contact_set_count": contact_set_count(sess, target),
            }

        return self._sim("add_contact_set", _add)  # type: ignore[attr-defined]
