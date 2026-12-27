"""The mock adapter's stress studies and Motion Analysis features.

It keeps what a study was given and checks inputs by the real adapter's own
rules. Nothing is solved: the results are made up, 1 MPa and 0.001 mm for each
100 N of load, so a test can follow a number through.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..exceptions import InputRefused
from .base import AdapterResult
from .solidworks import simulation as sim
from .solidworks import simulation_assembly as asm
from .solidworks import simulation_beams as beams
from .solidworks import simulation_connectors as connectors
from .solidworks import simulation_fatigue as fatigue
from .solidworks import simulation_modes as modes
from .solidworks import simulation_probe as probe
from .solidworks import simulation_setup as setup
from .solidworks import simulation_thermal as thermal
from .solidworks import simulation_transient as transient

_Reply = AdapterResult[dict[str, Any]]
_NODES, _ELEMENTS = 12000, 7500


class MockSimulationMixin:
    """What ``solidworks.simulation*`` and ``motion_analysis`` do, in memory."""

    def _study_reply(self, build: Callable[[], dict[str, Any]]) -> _Reply:
        """``build``'s reply; the ported rules' refusals count as refused input."""

        def checked() -> dict[str, Any]:
            try:
                return build()
            except (ValueError, LookupError) as exc:
                raise InputRefused(str(exc)) from exc

        adapter: Any = self
        result: _Reply = adapter._topology_reply(checked)
        return result

    def _studies(self) -> dict[str, dict[str, Any]]:
        """The open document's studies by name, the active one last."""
        adapter: Any = self
        if adapter._current_model.type == "Drawing":
            raise ValueError("A study needs an open part or assembly.")
        kept: dict[str, dict[str, Any]] = adapter.__dict__.setdefault(
            "_stress_studies", {}
        ).setdefault(adapter._current_model.name, {})
        return kept

    def _stress_study(self, name: str | None) -> dict[str, Any]:
        """The study named, or the active one."""
        studies = self._studies()
        if not studies:
            raise LookupError("There is no study; call create_study first.")
        if name is not None and name not in studies:
            raise LookupError(
                f"No study named {name!r} (studies: {', '.join(studies)})."
            )
        return studies[name or next(reversed(studies))]

    def _add_item(
        self,
        study: str | None,
        kind: str,
        item: str,
        label: str,
        entities: int,
        **reply: Any,
    ) -> dict[str, Any]:
        """Keep a fixture, load, contact set, connector or mesh control."""
        target = self._stress_study(study)
        number = sum(i["name"].startswith(f"{label}-") for i in target["items"]) + 1
        name = f"{label}-{number}"
        target["items"].append(setup.setup_item(name, kind, item, entities, 0))
        return {"study": target["name"], "name": name, **reply}

    def _faces(self, faces: Any) -> list[dict[str, Any]]:
        """The faces asked for, as the real adapter describes them."""
        return [{"face": face} for face in sim.validate_faces(faces)]

    async def create_study(
        self,
        name: str,
        study_type: str = "static",
        adaptive: str = "none",
        modes: int | None = None,
    ) -> _Reply:
        """Mock: remember a new study."""

        def build() -> dict[str, Any]:
            wanted = sim.validate_study_name(name)
            studies = self._studies()
            if wanted in studies:
                raise ValueError(f"A study named {wanted!r} already exists.")
            sim.check_adaptive(study_type, adaptive)
            count = sim.normalize_modes(study_type, modes)
            studies[wanted] = {
                "name": wanted,
                "kind": study_type,
                "material": None,
                "adaptive": adaptive,
                "modes": count,
                "items": [],
                "events": 0,
                "thermal": [],
                "transient": None,
                "force_n": 0.0,
                "meshed": False,
                "solved": False,
            }
            reply = {
                "name": wanted,
                "study_type": study_type,
                "material": None,
                "adaptive": {"method": adaptive},
                "body_treatment": "solid",
                "shell_count": 0,
            }
            return reply if count is None else {**reply, "modes": count}

        return self._study_reply(build)

    async def list_studies(self) -> _Reply:
        """Mock: the studies kept."""

        def build() -> dict[str, Any]:
            studies = self._studies()
            active = next(reversed(studies), None)
            rows = [
                sim.study_summary(
                    study["name"],
                    analysis_type=modes.ANALYSIS_TYPE_CODES[study["kind"]],
                    active=study["name"] == active,
                    material=study["material"],
                    fixture_count=_count(study, "fixture"),
                    load_count=_count(study, "load"),
                    mesh_state=int(study["meshed"]),
                    node_count=_NODES,
                    element_count=_ELEMENTS,
                    has_results=study["solved"],
                    adaptive=study["adaptive"],
                    modes=study["modes"],
                )
                for study in studies.values()
            ]
            return {
                "studies": rows,
                "active_study": active,
                "simulation_loaded": True,
            }

        return self._study_reply(build)

    async def list_study_setup(self, study: str | None = None) -> _Reply:
        """Mock: the items of a study."""

        def build() -> dict[str, Any]:
            target = self._stress_study(study)
            return {
                "study": target["name"],
                "items": list(target["items"]),
                "counts": setup.kind_counts(target["items"]),
            }

        return self._study_reply(build)

    async def delete_study_item(self, name: str, study: str | None = None) -> _Reply:
        """Mock: drop an item by name."""

        def build() -> dict[str, Any]:
            target = self._stress_study(study)
            item = setup.find_item(target["items"], name, target["name"])
            target["items"].remove(item)
            return {
                "study": target["name"],
                "removed": {key: item[key] for key in ("name", "kind", "type")},
                "counts": setup.kind_counts(target["items"]),
                "results_stale": target["solved"],
            }

        return self._study_reply(build)

    async def set_study_material(
        self,
        material_name: str,
        database: str | None = None,
        study: str | None = None,
        component: str | None = None,
    ) -> _Reply:
        """Mock: name the study's material."""

        def build() -> dict[str, Any]:
            target = self._stress_study(study)
            target["material"] = material_name
            reply = {
                "study": target["name"],
                "material": material_name,
                "database": database or asm.DEFAULT_LIBRARY,
            }
            return {**reply, "component": component} if component else reply

        return self._study_reply(build)

    async def set_study_beams(
        self,
        bodies: Any = "all",
        element: str = "beam",
        torsional_constant_mm4: float | None = None,
        shear_factor_y: float | None = None,
        shear_factor_z: float | None = None,
        study: str | None = None,
    ) -> _Reply:
        """Mock: one member, treated as asked."""

        def build() -> dict[str, Any]:
            beams.validate_bodies(bodies)
            section = (torsional_constant_mm4, shear_factor_y, shear_factor_z)
            beams.validate_section(element, *section)
            constant = beams.mm4_to_m4(torsional_constant_mm4 or 1000.0)
            row = beams.body_row(
                "SolidBody 1(Member1)", element, constant, *section[1:]
            )
            name = self._stress_study(study)["name"]
            return beams.beams_payload(name, [row], [row["name"]], 0)

        return self._study_reply(build)

    async def add_fixture(
        self, faces: Any, fixture_type: str = "fixed", study: str | None = None
    ) -> _Reply:
        """Mock: keep a fixture."""

        def build() -> dict[str, Any]:
            held = self._faces(faces)
            label = sim.FIXTURE_LABELS[fixture_type]
            return self._add_item(
                study, "fixture", fixture_type, label, len(held),
                fixture_type=fixture_type, faces=held,
            )  # fmt: skip

        return self._study_reply(build)

    async def add_load(
        self,
        faces: Any,
        load_type: str,
        value: float,
        direction: str = "normal",
        reverse: bool = False,
        study: str | None = None,
        beams: Any = None,
        per_length: bool = False,
        axis: str | None = None,
    ) -> _Reply:
        """Mock: keep a load; its size drives the made-up results."""

        def build() -> dict[str, Any]:
            kind, amount, where = sim.normalize_load(load_type, value, direction)
            setup.check_torque_request(kind, per_length, axis)
            on_beams = sim.validate_beam_load(faces, beams, kind, where, per_length)
            reply = {
                "load_type": kind,
                "value": amount,
                "units": "N/m" if per_length else sim.LOAD_UNITS[kind],
                "direction": where,
                "reverse": reverse,
            }
            if on_beams is None:
                reply["faces"] = self._faces(faces)
            else:
                reply["beams"] = on_beams
            if kind == "torque":
                reply["axis"] = {"name": axis or "Axis1", "created": axis is None}
            label = sim.LOAD_LABELS[kind]
            added = self._add_item(study, "load", kind, label, 1, **reply)
            self._stress_study(study)["force_n"] += amount
            return added

        return self._study_reply(build)

    async def add_remote_load(
        self,
        faces: Any,
        force_n: list[float],
        location_mm: list[float],
        connection: str,
        study: str | None = None,
    ) -> _Reply:
        """Mock: keep a remote load."""

        def build() -> dict[str, Any]:
            held = self._faces(faces)
            force, place, how = sim.normalize_remote_load(
                force_n, location_mm, connection
            )
            return self._add_item(
                study, "load", "remote", "Remote Load", len(held),
                force_n=force, location_mm=place, connection=how, faces=held,
            )  # fmt: skip

        return self._study_reply(build)

    async def add_gravity(
        self,
        direction: str = "Top Plane",
        reverse: bool = False,
        acceleration_m_s2: float | None = None,
        study: str | None = None,
    ) -> _Reply:
        """Mock: keep the study's one gravity."""

        def build() -> dict[str, Any]:
            size = beams.normalize_gravity(acceleration_m_s2)
            target = self._stress_study(study)
            held = [i for i in target["items"] if i["type"] == "gravity"]
            if not held:
                self._add_item(study, "load", "gravity", "Gravity", 0)
            return beams.gravity_payload(
                target["name"], "Gravity-1", direction, reverse, size,
                beams.gravity_values(size, reverse), bool(held),
            )  # fmt: skip

        return self._study_reply(build)

    async def add_contact_set(
        self,
        faces_a: Any,
        faces_b: Any,
        contact_type: str = "no_penetration",
        study: str | None = None,
    ) -> _Reply:
        """Mock: keep a contact set."""

        def build() -> dict[str, Any]:
            a, b = self._faces(faces_a), self._faces(faces_b)
            return self._add_item(
                study, "contact_set", contact_type, "Local Interaction",
                len(a) + len(b), contact_type=contact_type, faces_a=a, faces_b=b,
            )  # fmt: skip

        return self._study_reply(build)

    async def add_bolt_connector(
        self,
        head_edge: Any,
        nut_edge: Any,
        shank_diameter_mm: float,
        head_diameter_mm: float | None = None,
        preload_n: float = 1.0,
        material: str = connectors.DEFAULT_BOLT_MATERIAL,
        study: str | None = None,
    ) -> _Reply:
        """Mock: keep a bolt."""

        def build() -> dict[str, Any]:
            connectors.validate_bolt(
                head_edge, nut_edge, shank_diameter_mm, head_diameter_mm, preload_n,
                material,
            )  # fmt: skip
            return self._add_item(
                study, "connector", "bolt", "Counterbore with Nut", 2,
                shank_diameter_mm=shank_diameter_mm, head_diameter_mm=head_diameter_mm,
                preload_n=preload_n, preload_type="axial", material=material,
            )  # fmt: skip

        return self._study_reply(build)

    async def add_pin_connector(
        self, faces_a: Any, faces_b: Any, keyed: bool = False, study: str | None = None
    ) -> _Reply:
        """Mock: keep a pin."""

        def build() -> dict[str, Any]:
            a, b = self._faces(faces_a), self._faces(faces_b)
            return self._add_item(
                study, "connector", "pin", "Pin Connector", len(a) + len(b),
                keyed=keyed, faces_a=a, faces_b=b,
            )  # fmt: skip

        return self._study_reply(build)

    async def add_mesh_control(
        self,
        faces: Any = None,
        edges: Any = None,
        element_size_mm: float = 0.0,
        ratio: float | None = None,
        study: str | None = None,
    ) -> _Reply:
        """Mock: keep a mesh control."""

        def build() -> dict[str, Any]:
            where, held, size, growth = setup.normalize_mesh_control(
                faces, edges, element_size_mm, ratio
            )
            return self._add_item(
                study, "mesh_control", "mesh_control", "Control", len(held),
                element_size_mm=size, ratio=growth, entity_count=len(held),
                **{where: held},
            )  # fmt: skip

        return self._study_reply(build)

    async def create_study_mesh(
        self,
        quality: str = "high",
        element_size_mm: float | None = None,
        study: str | None = None,
        mesher: str | None = None,
    ) -> _Reply:
        """Mock: mark the study meshed."""

        def build() -> dict[str, Any]:
            target = self._stress_study(study)
            target["meshed"] = True
            return {
                "study": target["name"],
                "quality": quality,
                "mesher": mesher or "blended_curvature",
                "element_size_mm": sim.validate_element_size(element_size_mm) or 5.0,
                "node_count": _NODES,
                "element_count": _ELEMENTS,
            }

        return self._study_reply(build)

    async def run_study(self, study: str | None = None) -> _Reply:
        """Mock: refuse what the real one would, else mark the study solved."""

        def build() -> dict[str, Any]:
            target = self._stress_study(study)
            missing = _missing(target)
            if missing:
                raise ValueError(
                    f"Study {target['name']!r} needs {', '.join(missing)} before it "
                    "can run."
                )
            defaulted = not target["meshed"]
            target["meshed"] = target["solved"] = True
            return {
                "study": target["name"],
                "solve_seconds": 0.0,
                "meshed_with_defaults": defaulted,
                "remeshed_for_new_geometry": False,
                "mesh_settings_kept": not defaulted,
                "adaptive": target["adaptive"],
            }

        return self._study_reply(build)

    def _solved(self, study: str | None) -> dict[str, Any]:
        """A study with results."""
        target = self._stress_study(study)
        if not target["solved"]:
            raise LookupError(
                f"Study {target['name']!r} has no results; call run_study first."
            )
        return target

    async def get_study_results(
        self, study: str | None = None, reactions: bool = True
    ) -> _Reply:
        """Mock: made-up results of the study's kind."""

        def build() -> dict[str, Any]:
            target = self._solved(study)
            found = _results(target, reactions)
            return {"study": target["name"], "study_type": target["kind"], **found}

        return self._study_reply(build)

    async def measure_study_points(
        self, points: Any, study: str | None = None
    ) -> _Reply:
        """Mock: the made-up maximum at every point."""

        def build() -> dict[str, Any]:
            asked = probe.validate_probe_points(points)
            target = self._solved(study)
            stress = target["force_n"] / 100
            values = {"ux": 0.0, "uy": 0.0, "uz": 0.0, "resultant": stress / 1000}
            rows = [
                probe.probe_entry(
                    point,
                    node,
                    point if isinstance(point, list) else point["point_mm"],
                    0.0,
                    {**values, "von_mises": stress},
                )
                for node, point in enumerate(asked, 1)
            ]
            return {"study": target["name"], "points": rows}

        return self._study_reply(build)

    async def add_thermal_load(
        self,
        faces: Any,
        load_type: str,
        value: float,
        ambient_c: float | None = None,
        study: str | None = None,
    ) -> _Reply:
        """Mock: keep a thermal load."""

        def build() -> dict[str, Any]:
            request = thermal.thermal_request(load_type, value, ambient_c)
            target = self._of_kind(study, "thermal")
            held = self._faces(faces)
            target["thermal"].append(request["load_type"])
            return self._add_item(
                study, "load", request["load_type"], "Thermal", len(held),
                **request, faces=held, thermal_loads=list(target["thermal"]),
            )  # fmt: skip

        return self._study_reply(build)

    async def set_thermal_transient(
        self,
        total_time_s: float,
        time_step_s: float,
        initial_temperature_c: float,
        study: str | None = None,
    ) -> _Reply:
        """Mock: keep the study's times."""

        def build() -> dict[str, Any]:
            request = transient.transient_request(
                total_time_s, time_step_s, initial_temperature_c
            )
            target = self._of_kind(study, "thermal")
            target["transient"] = request
            return {"study": target["name"], "solution": "transient", **request}

        return self._study_reply(build)

    async def add_fatigue_event(
        self,
        static_study: str,
        cycles: int,
        loading: str = "fully_reversed",
        loading_ratio: float | None = None,
        scale: float = 1.0,
        strength_reduction_factor: float | None = None,
        study: str | None = None,
    ) -> _Reply:
        """Mock: count an event."""

        def build() -> dict[str, Any]:
            request = fatigue.fatigue_request(
                static_study, cycles, loading, loading_ratio, scale,
                strength_reduction_factor,
            )  # fmt: skip
            target = self._of_kind(study, "fatigue")
            self._stress_study(static_study)
            target["events"] += 1
            return {
                "study": target["name"],
                "event": f"Event-{target['events']}",
                **request,
                "events": target["events"],
            }

        return self._study_reply(build)

    def _of_kind(self, study: str | None, kind: str) -> dict[str, Any]:
        """A study of one analysis type."""
        target = self._stress_study(study)
        if target["kind"] != kind:
            raise ValueError(f"Study {target['name']!r} is not a {kind} study.")
        return target

    async def create_solid_copy(self, output_path: str | None = None) -> _Reply:
        """Mock: the paths a copy would have; nothing is written."""

        def build() -> dict[str, Any]:
            adapter: Any = self
            if adapter._current_model.type != "Part":
                raise ValueError("create_solid_copy needs an open part.")
            path = output_path or f"{adapter._current_model.name}_solid.sldprt"
            return {
                "path": path,
                "parasolid_path": f"{path.rpartition('.')[0]}.x_t",
                "material": None,
                "volume_mm3": {"original": 1000.0, "copy": 1000.0},
            }

        return self._study_reply(build)

    def _motion_feature(self, study: str, names: list[str], **reply: Any) -> _Reply:
        """Mock: accept a Motion Analysis feature on known components."""

        def build() -> dict[str, Any]:
            adapter: Any = self
            if not adapter._mock_study(study, names)["params"].analysis:
                raise ValueError(
                    f"'{study}' is Basic Motion. Make the study with "
                    "create_motion_study, 'analysis' on."
                )
            if len(set(names)) < len(names):
                raise ValueError("component_a and component_b must differ.")
            who = {"components": names} if len(names) > 1 else {"component": names[0]}
            return {"study": study, **who, **reply}

        return self._study_reply(build)

    async def add_motion_spring(
        self,
        study: str,
        component_a: str,
        face_point_a: list[float],
        component_b: str,
        face_point_b: list[float],
        stiffness_n_mm: float,
        free_length_mm: float,
    ) -> _Reply:
        """Mock: accept a spring."""
        return self._motion_feature(
            study,
            [component_a, component_b],
            stiffness_n_mm=stiffness_n_mm,
            free_length_mm=free_length_mm,
        )

    async def add_motion_force(
        self, study: str, component: str, face_point: list[float], force_n: float
    ) -> _Reply:
        """Mock: accept a force."""
        return self._motion_feature(study, [component], force_n=force_n)

    async def add_motion_torque(
        self, study: str, component: str, face_point: list[float], torque_n_m: float
    ) -> _Reply:
        """Mock: accept a torque."""
        return self._motion_feature(study, [component], torque_n_m=torque_n_m)

    async def add_motion_damper(
        self,
        study: str,
        component_a: str,
        face_point_a: list[float],
        component_b: str,
        face_point_b: list[float],
        damping_n_s_mm: float,
    ) -> _Reply:
        """Mock: accept a damper."""
        return self._motion_feature(
            study, [component_a, component_b], damping_n_s_mm=damping_n_s_mm
        )


def _count(study: dict[str, Any], kind: str) -> int:
    """How many items of a kind a study has."""
    return int(setup.kind_counts(study["items"])[kind])


def _missing(study: dict[str, Any]) -> list[str]:
    """What a study needs before it can run, by the real adapter's rules."""
    material = study["material"]
    if study["kind"] == "fatigue":
        return fatigue.missing_for_fatigue(study["events"])
    if study["kind"] == "thermal":
        over_time = study["transient"] is not None
        kinds = study["thermal"] + ["initial_temperature"] * over_time
        return thermal.missing_for_thermal(material, kinds, over_time)
    fixtures, loads = _count(study, "fixture"), _count(study, "load")
    return sim.missing_for_run(material, fixtures, loads, study["kind"])


def _results(study: dict[str, Any], reactions: bool) -> dict[str, Any]:
    """Made-up results of the study's kind."""
    mesh = {"adaptive": "none", "node_count": _NODES, "element_count": _ELEMENTS}
    count = study["modes"] or 0
    if study["kind"] == "frequency":
        rows = [v for n in range(1, count + 1) for v in (n, n * 628.3, n * 100.0, 0.01)]
        shares = [v for n in range(1, count + 1) for v in (n, 0.1, 0.1, 0.1)]
        return {**modes.frequency_payload(rows, shares), "mesh": mesh}
    if study["kind"] == "buckling":
        rows = [v for n in range(1, count + 1) for v in (n, n * 10.0)]
        return {**modes.buckling_payload(rows), "mesh": mesh}
    if study["kind"] == "thermal":
        return {"temperature_c": {"min": 20.0, "max": 60.0}, "mesh": mesh}
    if study["kind"] == "fatigue":
        spread = (1, 1e5, 1, 1e6), (1, 1.0, 1, 10.0), (1, 2.0, 1, 5.0)
        return fatigue.fatigue_payload(*spread) or {}
    force = study["force_n"]
    stress, moved = force / 100, force / 100000
    pushed = [1, -force, 0.0, 0.0, 0, 0, 0, 0, 0] if reactions else None
    return sim.results_payload(
        dict.fromkeys(("ux", "uy", "uz", "ures"), (1, 0.0, 2, moved)),
        (1, 0.0, 2, stress),
        [250 / stress, 1000.0] if stress else None,
        reactions=pushed,
        mesh=mesh,
    )
