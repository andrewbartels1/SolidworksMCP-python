"""Beam and truss treatment of bodies in a SOLIDWORKS Simulation static study.

A new static study already treats every weldment member as a beam and every
other body as a solid. ``set_study_beams`` changes that per body (beam, truss
or solid), sets the beams' section values, and recalculates the study's
joints, which is what connects a beam end to a solid body it touches (a base
plate, a load block). Without the joint step nothing is connected and the
solver stops on a modal "Excessive displacements" box (the author's pitfall #54).

Bodies are named by their part body name (``pipe 1.5 sch 40(1)[2]``), by the
study's name for them (``SolidBody 1(pipe 1.5 sch 40(1)[2])``) or by a point
on them (mm). ``BeamManager.GetBeamBodyByName(<study name>)`` returns the beam
of a body that is a beam and None otherwise, which is how a body's treatment
is read without changing it. No simulation element is ever selected (that
hangs SOLIDWORKS on weldment members).

``add_load`` with ``beams`` puts a force along a reference plane's normal on
whole beams; a per-length value (N/m) is multiplied by each beam's length,
because ``AddForce3``'s per-length flag applies the value as a total
(the author's pitfall #54). ``add_gravity`` adds or edits the study's one gravity load.

Adapted from Anoymoboy's SolidworksMCP-python (MIT), with the author's leave
and with thanks: https://github.com/Anoymoboy/SolidworksMCP-python,
``adapters/solidworks/simulation_beams.py``. The comment above each function names the commit it
comes from and the SolidWorks calls it makes. "Live" and "measured" in this
file are the author's runs, on SolidWorks 2025. It has not run here: the
licence we test with refuses Simulation.
"""

from __future__ import annotations

import math
import re
from typing import Any

from .simulation_assembly import study_doc_problem
from .simulation_modes import study_kind, with_prestress_note

#: ``CWBeamBody.BeamType`` for each element; ``solid`` is not a beam.
ELEMENTS: dict[str, int | None] = {"beam": 0, "truss": 1, "solid": None}
_ELEMENT_NAMES = {0: "beam", 1: "truss"}
_MM4_PER_M4 = 1e12
_WELD_MEMBER = "WeldMemberFeat"
_STUDY_BODY = re.compile(r"^SolidBody \d+\((?P<name>.*)\)$")


# From Anoymoboy's SolidworksMCP-python: simulation_beams.py:normalize_element @ 018e9d7f.
def normalize_element(value: Any) -> str:
    """``beam``, ``truss`` or ``solid`` (case-insensitive).

    Raises:
        ValueError: For anything else.
    """
    text = str(value or "").strip().lower()
    if text not in ELEMENTS:
        raise ValueError(f"element must be 'beam', 'truss' or 'solid', not {value!r}.")
    return text


# From Anoymoboy's SolidworksMCP-python: simulation_beams.py:validate_bodies @ 018e9d7f.
def validate_bodies(
    bodies: Any, label: str = "bodies"
) -> str | list[str | list[float]]:
    """``"all"`` or a non-empty list of body names and [x, y, z] mm points.

    Raises:
        ValueError: Naming the first bad item.
    """
    if bodies is None or (isinstance(bodies, str) and bodies.strip().lower() == "all"):
        return "all"
    if isinstance(bodies, str) or not isinstance(bodies, list) or not bodies:
        raise ValueError(
            f"{label} must be 'all' or a list of body names and [x, y, z] mm points."
        )
    items: list[str | list[float]] = []
    for item in bodies:
        if isinstance(item, str) and item.strip():
            items.append(item.strip())
            continue
        try:
            point = [float(v) for v in item]
        except (TypeError, ValueError):
            point = []
        if len(point) != 3 or not all(math.isfinite(v) for v in point):
            raise ValueError(
                f"Body {item!r} must be a body name or a point [x, y, z] in mm."
            )
        items.append(point)
    return items


# From Anoymoboy's SolidworksMCP-python: simulation_beams.py:validate_section @ 018e9d7f.
def validate_section(
    element: str,
    torsional_constant_mm4: Any = None,
    shear_factor_y: Any = None,
    shear_factor_z: Any = None,
) -> dict[str, float]:
    """The section values given, checked: each positive, none for ``solid``.

    Returns:
        dict[str, float]: Only the values that were given.

    Raises:
        ValueError: For a value that is not a positive number, or any value
            with ``element`` ``solid``.
    """
    given = {
        "torsional_constant_mm4": torsional_constant_mm4,
        "shear_factor_y": shear_factor_y,
        "shear_factor_z": shear_factor_z,
    }
    out: dict[str, float] = {}
    for key, value in given.items():
        if value is None:
            continue
        if element == "solid":
            raise ValueError(
                f"{key} applies to beams and trusses, not to element 'solid'."
            )
        try:
            number = float(value)
        except (TypeError, ValueError):
            number = float("nan")
        if not math.isfinite(number) or number <= 0:
            raise ValueError(f"{key} must be a positive number, not {value!r}.")
        out[key] = number
    return out


# From Anoymoboy's SolidworksMCP-python: simulation_beams.py:mm4_to_m4 @ 018e9d7f.
def mm4_to_m4(value: float) -> float:
    return value / _MM4_PER_M4


# From Anoymoboy's SolidworksMCP-python: simulation_beams.py:m4_to_mm4 @ 018e9d7f.
def m4_to_mm4(value: Any) -> float | None:
    try:
        return round(float(value) * _MM4_PER_M4, 3)
    except (TypeError, ValueError):
        return None


# From Anoymoboy's SolidworksMCP-python: simulation_beams.py:part_body_name @ 018e9d7f.
def part_body_name(study_body_name: str) -> str:
    """The part body inside a study body name (``SolidBody 1(X)`` -> ``X``)."""
    match = _STUDY_BODY.match(study_body_name)
    return match.group("name") if match else study_body_name


# From Anoymoboy's SolidworksMCP-python: simulation_beams.py:find_body @ 018e9d7f.
def find_body(name: str, study_names: list[str]) -> int | None:
    """Index of the study body named ``name`` (study or part name), or None."""
    wanted = name.strip().lower()
    for index, study_name in enumerate(study_names):
        if wanted in (study_name.lower(), part_body_name(study_name).lower()):
            return index
    return None


# From Anoymoboy's SolidworksMCP-python: simulation_beams.py:element_name @ 018e9d7f.
# SolidWorks calls: BeamType.
def element_name(beam_type: Any) -> str:
    """``beam`` / ``truss`` for a ``CWBeamBody.BeamType`` (beam when unreadable)."""
    try:
        return _ELEMENT_NAMES.get(int(beam_type), "beam")
    except (TypeError, ValueError):
        return "beam"


# From Anoymoboy's SolidworksMCP-python: simulation_beams.py:treatment_of @ 018e9d7f.
def treatment_of(elements: list[str]) -> str:
    """The study's ``body_treatment`` from its bodies' elements."""
    beams = sum(1 for e in elements if e != "solid")
    if beams == 0:
        return "solid"
    return "beam" if beams == len(elements) else "mixed"


# From Anoymoboy's SolidworksMCP-python: simulation_beams.py:beams_payload @ 018e9d7f.
def beams_payload(
    study: str, rows: list[dict[str, Any]], changed: list[str], joints: Any
) -> dict[str, Any]:
    """``set_study_beams`` reply: every body, what changed and the joint step."""
    elements = [row["element"] for row in rows]
    return {
        "study": study,
        "bodies": rows,
        "changed": changed,
        "beam_count": sum(1 for e in elements if e != "solid"),
        "body_treatment": treatment_of(elements),
        "joints_recalculated": joints == 0,
    }


# From Anoymoboy's SolidworksMCP-python: simulation_beams.py:body_row @ 018e9d7f.
def body_row(
    study_name: str,
    element: str,
    torsional_constant_m4: Any = None,
    shear_y: Any = None,
    shear_z: Any = None,
) -> dict[str, Any]:
    """One body of the reply; section values for beams and trusses only."""
    row: dict[str, Any] = {
        "name": part_body_name(study_name),
        "study_body": study_name,
        "element": element,
    }
    if element != "solid":
        row["torsional_constant_mm4"] = m4_to_mm4(torsional_constant_m4)
        row["shear_factor_y"] = _number(shear_y)
        row["shear_factor_z"] = _number(shear_z)
    return row


# From Anoymoboy's SolidworksMCP-python: simulation_beams.py:_number @ 018e9d7f.
def _number(value: Any) -> float | None:
    try:
        return round(float(value), 6)
    except (TypeError, ValueError):
        return None


# From Anoymoboy's SolidworksMCP-python: simulation_beams.py:no_body_message @ 018e9d7f.
def no_body_message(item: Any) -> str:
    if isinstance(item, str):
        return (
            f"Body {item!r} is not a body of the study (use a body name from "
            "set_study_beams' reply or a point on the body, mm)."
        )
    return f"Point {item!r} is on no body of the study (give a point on a body's face, mm)."


# ---- beam loads and gravity -------------------------------------------------------

#: Standard gravity, m/s2.
STANDARD_GRAVITY = 9.81
_POWER_STEPS = 200


# From Anoymoboy's SolidworksMCP-python: simulation_beams.py:validate_beam_load @ 22bc29b0.
def validate_beam_load(
    faces: Any, beams: Any, kind: str, where: str, per_length: bool
) -> str | list[str | list[float]] | None:
    """Check where an ``add_load`` goes; the ``beams`` items, or None for faces.

    Raises:
        ValueError: For both or neither of ``faces`` and ``beams``,
            ``per_length`` without ``beams``, a pressure on beams, or a force
            on beams without a reference plane.
    """
    if beams is None:
        if per_length:
            raise ValueError(
                "per_length applies to a force along beams (N/m); give beams, "
                "or leave per_length off for a force on faces."
            )
        if faces is None:
            raise ValueError(
                "add_load needs faces (face_ids or mm points) or beams (beam "
                "names or mm points on them)."
            )
        return None
    if faces is not None:
        raise ValueError("Give faces or beams, not both.")
    if kind != "force":
        raise ValueError(
            f"A load on beams must be a force (load_type 'force'), not a {kind}."
        )
    if where == "normal":
        raise ValueError(
            "A force on beams acts along a reference plane's normal; give "
            "direction as a plane name (e.g. 'Top Plane')."
        )
    return validate_bodies(beams, "beams")


# From Anoymoboy's SolidworksMCP-python: simulation_beams.py:normalize_gravity @ 22bc29b0.
def normalize_gravity(acceleration_m_s2: Any) -> float:
    """The gravity's size in m/s2: a positive number (9.81 when None).

    Raises:
        ValueError: For anything else.
    """
    if acceleration_m_s2 is None:
        return STANDARD_GRAVITY
    try:
        value = float(acceleration_m_s2)
    except (TypeError, ValueError):
        value = float("nan")
    if isinstance(acceleration_m_s2, bool) or not math.isfinite(value) or value <= 0:
        raise ValueError(
            f"acceleration_m_s2 must be a positive number (got "
            f"{acceleration_m_s2!r}); use reverse to flip the direction."
        )
    return value


# From Anoymoboy's SolidworksMCP-python: simulation_beams.py:gravity_values @ 22bc29b0.
def gravity_values(acceleration: float, reverse: bool) -> tuple[float, float, float]:
    """``SetGravitationalAcclerationValues`` arguments, in the plane's axes.

    The third value is along the plane's normal (live, the author's pitfall #54): gravity
    pulls against the normal (down for Top Plane) unless ``reverse``.
    """
    return (0.0, 0.0, acceleration if reverse else -acceleration)


# From Anoymoboy's SolidworksMCP-python: simulation_beams.py:beam_total_n @ 22bc29b0.
def beam_total_n(value: float, length_mm: float, per_length: bool) -> float:
    """The force applied to one beam: ``value`` N, or N/m times its length."""
    return value * length_mm / 1000.0 if per_length else value


# From Anoymoboy's SolidworksMCP-python: simulation_beams.py:principal_axes @ 22bc29b0.
# SolidWorks calls: GetMassProperties.
def principal_axes(props: Any) -> list[tuple[float, float, float]]:
    """The long axis of a slender body from ``IBody2.GetMassProperties``.

    ``props`` holds the moments about the centre of mass at 6-11 (XX, YY, ZZ,
    XY, ZX, YZ). The long axis has the smallest moment; it is found by power
    iteration on ``trace - I``. SOLIDWORKS' sign of the products is not
    documented, so the axis for both signs is returned; the caller keeps the
    one along which the body is longer.

    Returns:
        list: Unit vectors; empty when the moments are unreadable.
    """
    try:
        ixx, iyy, izz, ixy, izx, iyz = (float(v) for v in list(props)[6:12])
    except (TypeError, ValueError):
        return []
    axes = []
    for sign in (1.0, -1.0):
        tensor = (
            (ixx, sign * ixy, sign * izx),
            (sign * ixy, iyy, sign * iyz),
            (sign * izx, sign * iyz, izz),
        )
        trace = ixx + iyy + izz
        shifted = [
            [(trace if r == c else 0.0) - tensor[r][c] for c in range(3)]
            for r in range(3)
        ]
        vector = [1.0, 0.7, 0.4]
        for _ in range(_POWER_STEPS):
            nxt = [sum(shifted[r][c] * vector[c] for c in range(3)) for r in range(3)]
            size = math.sqrt(sum(v * v for v in nxt))
            if size == 0:
                break
            vector = [v / size for v in nxt]
        axis = (vector[0], vector[1], vector[2])
        if axis not in axes:
            axes.append(axis)
    return axes


# From Anoymoboy's SolidworksMCP-python: simulation_beams.py:beam_face_message @ 22bc29b0.
def beam_face_message(item: Any, body: str) -> str:
    """The refusal for a face on a body the study treats as a beam."""
    return (
        f"Face {item!r} is on {body!r}, which the study treats as a beam: "
        "support a frame through a solid body its beams touch, and load beams "
        "through add_load's beams."
    )


# From Anoymoboy's SolidworksMCP-python: simulation_beams.py:no_beams_message @ 22bc29b0.
def no_beams_message(study: str) -> str:
    return (
        f"Study {study!r} has no beams; call set_study_beams first, or give "
        "faces of a solid body."
    )


# From Anoymoboy's SolidworksMCP-python: simulation_beams.py:not_beam_message @ 22bc29b0.
def not_beam_message(name: str, study: str) -> str:
    return (
        f"Body {name!r} is not a beam in study {study!r}; call set_study_beams "
        "to make it one, or load its faces."
    )


# From Anoymoboy's SolidworksMCP-python: simulation_beams.py:beam_load_payload @ 22bc29b0.
def beam_load_payload(
    study: str,
    names: list[str],
    rows: list[dict[str, Any]],
    value: float,
    where: str,
    reverse: bool,
    per_length: bool,
) -> dict[str, Any]:
    """``add_load`` reply for a force on beams."""
    return {
        "study": study,
        "name": names[0] if len(names) == 1 else names,
        "load_type": "force",
        "value": value,
        "units": "N/m" if per_length else "N",
        "per_length": per_length,
        "direction": where,
        "reverse": reverse,
        "beams": rows,
        "applied_total_n": round(sum(row["applied_total_n"] for row in rows), 6),
    }


# From Anoymoboy's SolidworksMCP-python: simulation_beams.py:gravity_payload @ 22bc29b0.
def gravity_payload(
    study: str,
    name: str,
    plane: str,
    reverse: bool,
    acceleration: float,
    stored: Any,
    replaced: bool,
) -> dict[str, Any]:
    """``add_gravity`` reply; ``stored`` is the vector SOLIDWORKS read back."""
    try:
        vector = [round(float(v), 6) + 0.0 for v in list(stored)[:3]]
    except (TypeError, ValueError):
        vector = None
    if vector is not None and len(vector) != 3:
        vector = None
    return {
        "study": study,
        "name": name,
        "direction": plane,
        "reverse": reverse,
        "acceleration_m_s2": acceleration,
        "vector_m_s2": vector,
        "vector_axes": f"{plane} (third value along its normal)",
        "replaced": replaced,
    }


# ---- beam results -----------------------------------------------------------------

#: ``swsBeamStressComponent_e``, as the reply names them. "axial" is the normal
#: stress along the beam's axis at the fibre SOLIDWORKS reports: P/A under an
#: axial load, M c / I under bending (live, 2026-12-02).
BEAM_STRESS_COMPONENTS = (
    ("axial", 0),
    ("bending_dir1", 1),
    ("bending_dir2", 2),
    ("worst_case", 3),
)


# From Anoymoboy's SolidworksMCP-python: simulation_beams.py:beam_stress_payload @ 9d04f2ff.
def beam_stress_payload(raw: dict[str, Any]) -> dict[str, Any] | None:
    """``beam_stress_mpa`` from the raw ``GetBeamMinMaxStress`` returns.

    Each component is ``{"min": {value, element}, "max": {value, element}}``;
    None when no component is readable.
    """
    from .simulation import min_max

    out: dict[str, Any] = {}
    for key, _code in BEAM_STRESS_COMPONENTS:
        pair = min_max(raw.get(key), digits=4)
        if pair is None:
            out[key] = None
            continue
        out[key] = {
            side: {"value": entry["value"], "element": entry["node"]}
            for side, entry in pair.items()
        }
    return out if any(v is not None for v in out.values()) else None


# From Anoymoboy's SolidworksMCP-python: simulation_beams.py:with_beam_results @ 9d04f2ff.
def with_beam_results(
    payload: dict[str, Any],
    treatment: str | None,
    beam_count: int,
    beam_stress: dict[str, Any] | None,
) -> dict[str, Any]:
    """Add beam results to a ``get_study_results`` payload.

    A study without beams is returned unchanged. A study of beams only loses
    ``von_mises_mpa`` and ``factor_of_safety`` (meaningless on beam
    elements); a mixed study keeps them, scoped to its solid bodies.
    """
    if not beam_count:
        return payload
    out = dict(payload)
    out["body_treatment"] = treatment
    out["beam_count"] = beam_count
    out["beam_stress_mpa"] = beam_stress
    if treatment == "beam":
        out.pop("von_mises_mpa", None)
        out.pop("factor_of_safety", None)
    else:
        out["von_mises_scope"] = "solid bodies"
    return out


# ---- COM side ---------------------------------------------------------------------

#: Study types whose bodies can be beams.
BEAM_STUDY_TYPES = ("static", "frequency", "buckling")
_SELECT_BEAMS = 2  # AddForce3 SelectionType: beams
_GRAVITY_TYPE = 4  # swsLoadsAndRestraintsType_e.swsLoadsAndRestraintsTypeGravity
_GRAVITY_SI = 0  # ICWGravity.Unit: m/s2


class SolidWorksSimulationBeamMixin:
    """Beam treatment, beam loads and gravity (see the module docstring)."""

    currentModel: Any

    # From Anoymoboy's SolidworksMCP-python: simulation_beams.py:set_study_beams @ 018e9d7f.
    # SolidWorks calls: Name, SolidBodyName, BeamManager, GetBeamBodyByName,
    #   ConvertToSolidBody, ConvertToBeamBody, BeamType, BeamBeginEdit,
    #   BeamTorsionalConstant, BeamShearY, BeamShearZ, BeamEndEdit.
    async def set_study_beams(
        self,
        bodies: Any = "all",
        element: str = "beam",
        torsional_constant_mm4: float | None = None,
        shear_factor_y: float | None = None,
        shear_factor_z: float | None = None,
        study: str | None = None,
    ) -> Any:
        """The ``set_study_beams`` tool (``tools/simulation.py``)."""
        from .simulation import (
            SimulationSession,
            _invalid,
            _out_int,
            _part_problem,
        )

        try:
            items = validate_bodies(bodies)
            kind = normalize_element(element)
            section = validate_section(
                kind, torsional_constant_mm4, shear_factor_y, shear_factor_z
            )
        except ValueError as exc:
            return _invalid(str(exc))
        failure = _part_problem(self, "set_study_beams")
        if failure:
            return failure

        def _set(sess: SimulationSession) -> dict[str, Any]:
            target = sess.study(study)
            kind_name = study_kind(sess, target)
            if kind_name not in BEAM_STUDY_TYPES:
                raise ValueError(
                    "set_study_beams needs a static, frequency or buckling study; "
                    f"{target.Name!r} is {kind_name}."
                )
            solids, _owners = _study_solids(sess, target)  # keep _owners alive
            if not solids:
                raise ValueError("The study has no bodies to treat as beams.")
            names = [str(sess._try(lambda s=s: s.SolidBodyName, "")) for s in solids]
            manager = sess.flag(
                target.BeamManager, "GetBeamBodyByName", "GetJointGroup"
            )

            def beam_of(index: int) -> Any:
                beam = sess._try(
                    lambda: manager.GetBeamBodyByName(names[index], _out_int())
                )
                if beam is None:
                    return None
                return sess.flag(
                    beam, "BeamBeginEdit", "BeamEndEdit", "ConvertToSolidBody"
                )

            chosen = _chosen(sess, items, names, beam_of, self.currentModel)
            changed = []
            for index in chosen:
                beam = beam_of(index)
                if kind == "solid":
                    if beam is not None:
                        beam.ConvertToSolidBody()
                        changed.append(part_body_name(names[index]))
                    continue
                converted = beam is None
                if converted:
                    code = solids[index].ConvertToBeamBody()
                    beam = beam_of(index)
                    if beam is None:
                        raise RuntimeError(
                            f"SOLIDWORKS did not make {part_body_name(names[index])!r} "
                            f"a beam (error {code})."
                        )
                was = element_name(sess._try(lambda b=beam: b.BeamType))
                beam.BeamBeginEdit()
                beam.BeamType = ELEMENTS[kind]
                if "torsional_constant_mm4" in section:
                    beam.BeamTorsionalConstant = mm4_to_m4(
                        section["torsional_constant_mm4"]
                    )
                if "shear_factor_y" in section:
                    beam.BeamShearY = section["shear_factor_y"]
                if "shear_factor_z" in section:
                    beam.BeamShearZ = section["shear_factor_z"]
                code = beam.BeamEndEdit()
                if code not in (0, None):
                    raise RuntimeError(
                        f"SOLIDWORKS did not edit beam {part_body_name(names[index])!r} "
                        f"(error {code})."
                    )
                if converted or was != kind or section:
                    changed.append(part_body_name(names[index]))
            joints = _recalculate_joints(sess, manager)
            rows = []
            for index, name in enumerate(names):
                beam = beam_of(index)
                if beam is None:
                    rows.append(body_row(name, "solid"))
                    continue
                rows.append(
                    body_row(
                        name,
                        element_name(sess._try(lambda b=beam: b.BeamType)),
                        sess._try(lambda b=beam: b.BeamTorsionalConstant),
                        sess._try(lambda b=beam: b.BeamShearY),
                        sess._try(lambda b=beam: b.BeamShearZ),
                    )
                )
            return beams_payload(str(target.Name), rows, changed, joints)

        return self._sim("set_study_beams", _set)  # type: ignore[attr-defined]

    # From Anoymoboy's SolidworksMCP-python: simulation_beams.py:_add_beam_load @ 22bc29b0.
    # SolidWorks calls: SolidBodyName, BeamManager, Name, BeamCount, GetBeamBodyByName,
    #   LoadsAndRestraintsManager, AddForce3.
    def _add_beam_load(
        self,
        items: Any,
        amount: float,
        where: str,
        reverse: bool,
        per_length: bool,
        study: str | None,
    ) -> Any:
        """``add_load`` with ``beams``: one force per beam along a plane's normal.

        Called by ``SolidWorksSimulationMixin.add_load`` after validation.
        """
        from .simulation import (
            _FORCE_DIRECTIONAL,
            _REF_PLANE,
            _UCODE_NORMAL_TO_PLANE,
            SimulationSession,
            _code,
            _out_int,
            _variant,
            reference_plane,
            signed,
        )

        def _load(sess: SimulationSession) -> dict[str, Any]:
            target = sess.study(study)
            plane = reference_plane(sess, self.currentModel, where)
            solids, _owners = _study_solids(sess, target)  # keep _owners alive
            names = [str(sess._try(lambda s=s: s.SolidBodyName, "")) for s in solids]
            manager = sess.flag(
                target.BeamManager, "GetBeamBodyByName", "GetJointGroup"
            )
            study_name = str(target.Name)
            if not int(sess._try(lambda: manager.BeamCount, 0) or 0):
                raise ValueError(no_beams_message(study_name))

            def is_beam(index: int) -> bool:
                return (
                    sess._try(
                        lambda: manager.GetBeamBodyByName(names[index], _out_int())
                    )
                    is not None
                )

            if items == "all":
                chosen = [i for i in range(len(names)) if is_beam(i)]
            else:
                chosen = []
                for item in items:
                    index = (
                        find_body(item, names)
                        if isinstance(item, str)
                        else _body_at(sess, item, names)
                    )
                    if index is None:
                        raise LookupError(no_body_message(item))
                    if not is_beam(index):
                        raise ValueError(
                            not_beam_message(part_body_name(names[index]), study_name)
                        )
                    if index not in chosen:
                        chosen.append(index)
            bodies = _part_bodies(sess, self.currentModel)
            lbc = sess.flag(target.LoadsAndRestraintsManager, "AddForce3")
            rows = []
            for index in chosen:
                name = part_body_name(names[index])
                body = bodies.get(name)
                length = _body_length_mm(sess, body) if body is not None else None
                if length is None:
                    raise RuntimeError(
                        f"Could not measure the length of beam {name!r}."
                    )
                total = beam_total_n(amount, length, per_length)
                err = _out_int()
                load = lbc.AddForce3(
                    _FORCE_DIRECTIONAL, _SELECT_BEAMS, _REF_PLANE, 0, 0, 0,
                    _variant("doubles", []), _variant("doubles", []),
                    False, False, 0, 0, _UCODE_NORMAL_TO_PLANE, 0.0,
                    _variant("doubles", [0.0, 0.0, signed(total, reverse), 0.0, 0.0, 0.0]),
                    False, False, _variant("entities", [body]),
                    _variant("dispatch", plane), False, err,
                )  # fmt: skip
                if load is None or _code(err) not in (0, None):
                    raise RuntimeError(
                        f"SOLIDWORKS did not add the force on beam {name!r} "
                        f"(error {_code(err)})."
                    )
                rows.append(
                    {
                        "name": name,
                        "length_mm": round(length, 4),
                        "applied_total_n": round(total, 6),
                        "load": str(sess._try(lambda o=load: o.Name, "") or "") or None,
                    }
                )
            _recalculate_joints(sess, manager)
            payload = beam_load_payload(
                study_name,
                [str(row["load"] or f"Force on {row['name']}") for row in rows],
                rows,
                amount,
                where,
                reverse,
                per_length,
            )
            return with_prestress_note(payload, study_kind(sess, target))

        return self._sim("add_load", _load)  # type: ignore[attr-defined]

    # From Anoymoboy's SolidworksMCP-python: simulation_beams.py:add_gravity @ 22bc29b0.
    # SolidWorks calls: LoadsAndRestraintsManager, Count, GetLoadsAndRestraints, Type,
    #   Name, DeleteLoadsAndRestraints, AddGravity, GravityBeginEdit, Unit,
    #   SetGravitationalAcclerationValues, GravityEndEdit,
    #   GetGravitationalAcclerationValues.
    async def add_gravity(
        self,
        direction: str = "Top Plane",
        reverse: bool = False,
        acceleration_m_s2: float | None = None,
        study: str | None = None,
    ) -> Any:
        """The ``add_gravity`` tool (``tools/simulation.py``)."""
        from .simulation import (
            SimulationSession,
            _code,
            _invalid,
            _out_double,
            _out_int,
            _variant,
            reference_plane,
        )

        try:
            size = normalize_gravity(acceleration_m_s2)
        except ValueError as exc:
            return _invalid(str(exc))
        where = str(direction or "").strip()
        if not where or where.lower() == "normal":
            return _invalid(
                "direction must be a reference plane's name (e.g. 'Top Plane'); "
                "gravity acts along its normal."
            )
        failure = study_doc_problem(self, "add_gravity")
        if failure:
            return failure
        values = gravity_values(size, bool(reverse))

        def _gravity(sess: SimulationSession) -> dict[str, Any]:
            target = sess.study(study)
            plane = reference_plane(sess, self.currentModel, where)
            lbc = sess.flag(
                target.LoadsAndRestraintsManager,
                "GetLoadsAndRestraints",
                "AddGravity",
                "DeleteLoadsAndRestraints",
            )
            # Live (2026-12-02): editing the gravity GetLoadsAndRestraints
            # returns throws RPC_E_SERVERFAULT (SetReferenceEntity), so a
            # second call deletes it and adds a new one.
            old = None
            for i in range(int(sess._try(lambda: lbc.Count, 0) or 0)):
                item = sess._try(lambda i=i: lbc.GetLoadsAndRestraints(i, _out_int()))
                if (
                    item is not None
                    and sess._try(lambda o=item: o.Type) == _GRAVITY_TYPE
                ):
                    old = str(sess._try(lambda o=item: o.Name, "") or "")
                    break
            replaced = old is not None
            if old:
                lbc.DeleteLoadsAndRestraints(old)
            err = _out_int()
            gravity = lbc.AddGravity(_variant("dispatch", plane), err)
            if gravity is None or _code(err) not in (0, None):
                raise RuntimeError(
                    f"SOLIDWORKS did not add gravity (error {_code(err)})."
                )
            sess.flag(
                gravity,
                "GravityBeginEdit",
                "GravityEndEdit",
                "SetGravitationalAcclerationValues",
                "GetGravitationalAcclerationValues",
            )
            gravity.GravityBeginEdit()
            gravity.Unit = _GRAVITY_SI
            gravity.SetGravitationalAcclerationValues(*values)
            code = gravity.GravityEndEdit()
            if code not in (0, None):
                raise RuntimeError(
                    f"SOLIDWORKS refused the gravity settings (error {code})."
                )
            outs = (_out_double(), _out_double(), _out_double())
            got = sess._try(lambda: gravity.GetGravitationalAcclerationValues(*outs))
            stored = (
                got
                if isinstance(got, (list, tuple)) and len(got) >= 3
                else [_code(o) for o in outs]
            )
            payload = gravity_payload(
                str(target.Name),
                str(sess._try(lambda: gravity.Name, "") or "Gravity-1"),
                where,
                bool(reverse),
                size,
                stored,
                replaced,
            )
            return with_prestress_note(payload, study_kind(sess, target))

        return self._sim("add_gravity", _gravity)  # type: ignore[attr-defined]


# From Anoymoboy's SolidworksMCP-python: simulation_beams.py:_part_bodies @ 22bc29b0.
# SolidWorks calls: GetBodies2, Name.
def _part_bodies(sess: Any, model: Any) -> dict[str, Any]:
    """The part's solid bodies (``IBody2``) by name."""
    part = sess.flag(model, "GetBodies2")
    out = {}
    for body in sess._try(lambda: part.GetBodies2(0, False), None) or ():
        out[str(sess._try(lambda b=body: b.Name, ""))] = sess.flag(
            body, "GetMassProperties", "GetExtremePoint"
        )
    return out


# From Anoymoboy's SolidworksMCP-python: simulation_beams.py:_body_length_mm @ 22bc29b0.
# SolidWorks calls: GetMassProperties, GetExtremePoint.
def _body_length_mm(sess: Any, body: Any) -> float | None:
    """A straight member's length: its extent along its long axis, mm."""
    from .io import _byref_double

    props = sess._try(lambda: body.GetMassProperties(1.0))
    best: float | None = None
    for axis in principal_axes(props or ()):
        ends: list[list[Any]] = []
        for sign in (1.0, -1.0):
            out = (_byref_double(), _byref_double(), _byref_double())
            found = sess._try(
                lambda s=sign, o=out, a=axis: body.GetExtremePoint(
                    s * a[0], s * a[1], s * a[2], *o
                )
            )
            point = [getattr(o, "value", None) for o in out]
            if not found or not all(isinstance(v, (int, float)) for v in point):
                return None
            ends.append(point)
        extent = sum((ends[0][k] - ends[1][k]) * axis[k] for k in range(3)) * 1000.0
        best = extent if best is None else max(best, extent)
    return best


# From Anoymoboy's SolidworksMCP-python: simulation_beams.py:beam_face_problem @ 22bc29b0.
# SolidWorks calls: SolidBodyName, GetBody, Name, GetBeamBodyByName.
def beam_face_problem(
    sess: Any, study: Any, items: list[Any], handles: list[Any]
) -> None:
    """Refuse faces that lie on a body the study treats as a beam.

    Raises:
        ValueError: Naming the first such face and its body.
    """
    from .simulation import _out_int

    manager = _beam_manager(sess, study)
    if manager is None:
        return
    solids, _owners = _study_solids(sess, study)  # keep _owners alive
    names = [str(sess._try(lambda s=s: s.SolidBodyName, "")) for s in solids]
    for item, face in zip(items, handles, strict=True):
        sess.flag(face, "GetBody")
        body = sess._try(lambda f=face: f.GetBody())
        name = sess._try(lambda b=body: b.Name) if body is not None else None
        index = find_body(str(name), names) if name else None
        if index is None:
            continue
        beam = sess._try(
            lambda i=index: manager.GetBeamBodyByName(names[i], _out_int())
        )
        if beam is not None:
            raise ValueError(beam_face_message(item, part_body_name(names[index])))


# From Anoymoboy's SolidworksMCP-python: simulation_beams.py:recalculate_joints_if_beams @ 22bc29b0.
def recalculate_joints_if_beams(sess: Any, study: Any) -> bool:
    """Recalculate the joints of a study that has beams; True when done."""
    manager = _beam_manager(sess, study)
    return manager is not None and _recalculate_joints(sess, manager) == 0


# From Anoymoboy's SolidworksMCP-python: simulation_beams.py:_beam_manager @ 22bc29b0.
# SolidWorks calls: BeamManager, BeamCount.
def _beam_manager(sess: Any, study: Any) -> Any:
    """The study's beam manager when it holds beams, else None."""
    manager = sess._try(lambda: study.BeamManager)
    if manager is None or not int(sess._try(lambda: manager.BeamCount, 0) or 0):
        return None
    return sess.flag(manager, "GetBeamBodyByName", "GetJointGroup")


# From Anoymoboy's SolidworksMCP-python: simulation_beams.py:_study_solids @ 018e9d7f.
# SolidWorks calls: SolidManager, ComponentCount, GetComponentAt, SolidBodyCount,
#   GetSolidBodyAt.
def _study_solids(sess: Any, study: Any) -> tuple[list[Any], list[Any]]:
    """``(bodies, owners)``: every ``ICWSolidBody`` of the study, flagged.

    Keep ``owners`` (the solid manager and its components) referenced while
    the bodies are used. Live (SOLIDWORKS 2025, 2026-12-02): once the
    ``ICWSolidComponent`` a body came from is released, that body's
    ``ConvertToBeamBody`` throws RPC_E_SERVERFAULT. This is why
    ``SimulationSession.solid_bodies``, which drops its components, is not
    used here.
    """
    from .simulation import _out_int

    manager = sess.flag(study.SolidManager, "GetComponentAt")
    owners: list[Any] = [manager]
    bodies = []
    for i in range(int(manager.ComponentCount or 0)):
        comp = sess.flag(manager.GetComponentAt(i, _out_int()), "GetSolidBodyAt")
        owners.append(comp)
        for j in range(int(comp.SolidBodyCount or 0)):
            body = comp.GetSolidBodyAt(j, _out_int())
            if body is not None:
                bodies.append(sess.flag(body, "ConvertToBeamBody"))
    return bodies, owners


# From Anoymoboy's SolidworksMCP-python: simulation_beams.py:_chosen @ 018e9d7f.
def _chosen(
    sess: Any, items: Any, names: list[str], beam_of: Any, model: Any
) -> list[int]:
    """Indices of the bodies ``items`` names, all resolved before any change.

    ``"all"``: the structural members (part bodies built by a weldment
    member feature) and any body already a beam.

    Raises:
        LookupError: Naming the first item that is not a body of the study.
    """
    if items == "all":
        members = _member_names(sess, model)
        return [
            i
            for i, name in enumerate(names)
            if part_body_name(name) in members or beam_of(i) is not None
        ]
    chosen: list[int] = []
    for item in items:
        if isinstance(item, str):
            index = find_body(item, names)
        else:
            index = _body_at(sess, item, names)
        if index is None:
            raise LookupError(no_body_message(item))
        if index not in chosen:
            chosen.append(index)
    return chosen


# From Anoymoboy's SolidworksMCP-python: simulation_beams.py:_member_names @ 018e9d7f.
# SolidWorks calls: GetBodies2, GetFeatures, GetTypeName2, Name.
def _member_names(sess: Any, model: Any) -> set[str]:
    """Names of the part's solid bodies built by a weldment member feature."""
    part = sess.flag(model, "GetBodies2")
    names = set()
    for body in sess._try(lambda: part.GetBodies2(0, False), None) or ():
        sess.flag(body, "GetFeatures")
        for feature in sess._try(lambda b=body: b.GetFeatures(), None) or ():
            sess.flag(feature, "GetTypeName2")
            if sess._try(lambda f=feature: f.GetTypeName2()) == _WELD_MEMBER:
                names.add(str(sess._try(lambda b=body: b.Name, "")))
                break
    return names


# From Anoymoboy's SolidworksMCP-python: simulation_beams.py:_body_at @ 018e9d7f.
# SolidWorks calls: GetBody, Name.
def _body_at(sess: Any, point: list[float], names: list[str]) -> int | None:
    """Index of the study body whose face the mm point lies on, or None."""
    try:
        faces, _summaries = sess.resolve_faces([point])
    except LookupError:
        return None
    face = sess.flag(faces[0], "GetBody")
    body = sess._try(lambda: face.GetBody())
    name = sess._try(lambda: body.Name) if body is not None else None
    return find_body(str(name), names) if name else None


# From Anoymoboy's SolidworksMCP-python: simulation_beams.py:_recalculate_joints @ 018e9d7f.
# SolidWorks calls: BeamCount, GetJointGroup, JointsBeginEdit, IncludeAllSelectedBeam,
#   IncludeTreatAsJointForClearanceLessThan, CalculateJoints, JointsEndEdit.
def _recalculate_joints(sess: Any, manager: Any) -> Any:
    """Recalculate the study's joints so beam ends connect to touching solids.

    Returns:
        Any: ``JointsEndEdit``'s code (0 when done), or None with no beams.
    """
    if not int(sess._try(lambda: manager.BeamCount, 0) or 0):
        return None
    from .simulation import _out_int

    group = sess.flag(
        manager.GetJointGroup(_out_int()),
        "JointsBeginEdit",
        "JointsEndEdit",
        "CalculateJoints",
    )
    group.JointsBeginEdit()
    group.IncludeAllSelectedBeam = True
    group.IncludeTreatAsJointForClearanceLessThan = True
    group.CalculateJoints()
    return group.JointsEndEdit()


# From Anoymoboy's SolidworksMCP-python: simulation_beams.py:study_beam_treatment @ 9d04f2ff.
# SolidWorks calls: BeamCount.
def study_beam_treatment(sess: Any, study: Any) -> tuple[str | None, int]:
    """``(body_treatment, beam_count)``: ``beam`` or ``mixed`` with beams.

    ``(None, 0)`` for a study without beams (its treatment is read as
    before: solid or shell).
    """
    manager = _beam_manager(sess, study)
    if manager is None:
        return None, 0
    beams = int(sess._try(lambda: manager.BeamCount, 0) or 0)
    solids, _owners = _study_solids(sess, study)  # keep _owners alive
    return ("beam" if beams >= len(solids) else "mixed"), beams


# From Anoymoboy's SolidworksMCP-python: simulation_beams.py:read_beam_stress @ 9d04f2ff.
# SolidWorks calls: GetBeamMinMaxStress.
def read_beam_stress(sess: Any, results: Any) -> dict[str, Any]:
    """Raw ``GetBeamMinMaxStress`` returns by component name (N/mm2)."""
    from .simulation import _N_PER_MM2, _out_int

    sess.flag(results, "GetBeamMinMaxStress")
    return {
        key: sess._try(
            lambda c=code: results.GetBeamMinMaxStress(c, 1, _N_PER_MM2, _out_int())
        )
        for key, code in BEAM_STRESS_COMPONENTS
    }
