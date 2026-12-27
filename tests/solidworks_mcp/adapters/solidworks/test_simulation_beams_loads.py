"""Beam loads, gravity and the beam-face refusal: pure helpers and fake COM.

The fakes follow the 2026-12-02 probe (the author's pitfall #54): a force on
beams is ``AddForce3`` with selection type 2 on the part body, the
per-length flag is never set (the adapter multiplies N/m by the length), and
gravity values are in the reference plane's axes.

From Anoymoboy's SolidworksMCP-python (MIT), with thanks:
https://github.com/Anoymoboy/SolidworksMCP-python,
``tests/solidworks_mcp/adapters/solidworks/test_simulation_beams_loads.py`` @ 1671cee5.
"""

from __future__ import annotations

import math
from types import SimpleNamespace
from typing import Any

import pytest

from solidworks_mcp.adapters.solidworks import io as sw_io
from solidworks_mcp.adapters.solidworks import simulation as sim
from solidworks_mcp.adapters.solidworks import simulation_beams as beams
from tests.solidworks_mcp.adapters.solidworks.test_simulation_beams import (
    _NAMES,
    _Adapter,
    _Model,
    _Out,
    _PartBody,
    _Study,
)

# ---- pure helpers ----------------------------------------------------------


def test_validate_beam_load() -> None:
    assert beams.validate_beam_load(["a"], None, "force", "normal", False) is None
    assert beams.validate_beam_load(None, "all", "force", "Top Plane", True) == "all"
    assert beams.validate_beam_load(None, ["p[1]"], "force", "Top Plane", False) == [
        "p[1]"
    ]
    for args, message in (
        ((["a"], None, "force", "normal", True), "per_length applies"),
        ((None, None, "force", "normal", False), "needs faces"),
        ((["a"], "all", "force", "Top Plane", False), "not both"),
        ((None, "all", "pressure", "normal", False), "must be a force"),
        ((None, "all", "force", "normal", False), "plane's normal"),
        ((None, "p", "force", "Top Plane", False), "beams must be 'all'"),
    ):
        with pytest.raises(ValueError, match=message):
            beams.validate_beam_load(*args)


def test_gravity_helpers() -> None:
    assert beams.normalize_gravity(None) == 9.81
    assert beams.normalize_gravity("1.62") == 1.62
    for bad in (0, -9.81, "x", True, float("nan")):
        with pytest.raises(ValueError, match="acceleration_m_s2 must be"):
            beams.normalize_gravity(bad)
    assert beams.gravity_values(9.81, False) == (0.0, 0.0, -9.81)
    assert beams.gravity_values(9.81, True) == (0.0, 0.0, 9.81)
    payload = beams.gravity_payload(
        "S", "G", "Top Plane", False, 9.81, (0, 0, -9.81), True
    )
    assert payload["vector_m_s2"] == [0.0, 0.0, -9.81]
    assert payload["replaced"] is True
    for stored in (None, ["x", 1, 2], [1.0]):
        assert (
            beams.gravity_payload("S", "G", "P", False, 1, stored, False)["vector_m_s2"]
            is None
        )


def test_beam_total_and_payload() -> None:
    assert beams.beam_total_n(2000, 1500, True) == 3000
    assert beams.beam_total_n(2000, 1500, False) == 2000
    rows = [
        {"name": "a", "length_mm": 1000.0, "applied_total_n": 2000.0, "load": "F-1"},
        {"name": "b", "length_mm": 500.0, "applied_total_n": 1000.0, "load": "F-2"},
    ]
    many = beams.beam_load_payload(
        "S", ["F-1", "F-2"], rows, 2000, "Top Plane", True, True
    )
    assert many["name"] == ["F-1", "F-2"]
    assert (many["units"], many["applied_total_n"]) == ("N/m", 3000.0)
    one = beams.beam_load_payload("S", ["F-1"], rows[:1], 5, "Top Plane", False, False)
    assert (one["name"], one["units"]) == ("F-1", "N")


def _rod(start: list[float], end: list[float], mass: float = 1.0) -> list[float]:
    """GetMassProperties of a thin rod, products as +integral(x y dm)."""
    u = [end[k] - start[k] for k in range(3)]
    length = math.sqrt(sum(v * v for v in u))
    u = [v / length for v in u]
    k = mass * length**2 / 12
    tensor = [[k * ((r == c) - u[r] * u[c]) for c in range(3)] for r in range(3)]
    return [0, 0, 0, 0, 0, mass, tensor[0][0], tensor[1][1], tensor[2][2],
            -tensor[0][1], -tensor[2][0], -tensor[1][2]]  # fmt: skip


def test_principal_axes() -> None:
    along_x = beams.principal_axes(_rod([0, 0, 0], [1.5, 0, 0]))
    assert len(along_x) == 1  # no products: both signs agree
    assert [abs(v) for v in along_x[0]] == pytest.approx([1, 0, 0], abs=1e-9)
    diagonal = beams.principal_axes(_rod([0, 0, 0], [0.6, 0.8, 0]))
    assert len(diagonal) == 2
    assert any(
        abs(a[0] * 0.6 + a[1] * 0.8) == pytest.approx(1, abs=1e-9) for a in diagonal
    )
    assert beams.principal_axes(None) == []
    assert beams.principal_axes([0] * 5) == []
    assert beams.principal_axes([0] * 12) == [(1.0, 0.7, 0.4)]  # no moments


def test_messages() -> None:
    assert "which the study treats as a beam" in beams.beam_face_message([1, 2, 3], "p")
    assert "has no beams; call set_study_beams" in beams.no_beams_message("S")
    assert "is not a beam in study 'S'" in beams.not_beam_message("b", "S")


# ---- fakes -----------------------------------------------------------------


class _RodBody(_PartBody):
    """A part body that is a straight rod between two points (metres)."""

    def __init__(self, name: str, start: list[float], end: list[float]) -> None:
        super().__init__(name, ["WeldMemberFeat"])
        self.ends = (start, end)
        self.extreme_ok = True

    def GetMassProperties(self, density: float) -> list[float]:  # noqa: N802
        return _rod(*self.ends)

    def GetExtremePoint(self, x, y, z, ox, oy, oz) -> bool:  # noqa: ANN001, N802
        point = max(self.ends, key=lambda p: x * p[0] + y * p[1] + z * p[2])
        ox.value, oy.value, oz.value = point
        return self.extreme_ok


class _Load:
    def __init__(self, name: str | None, kind: int = 3) -> None:
        self.Name, self.Type = name, kind


class _Gravity(_Load):
    def __init__(self, name: str | None = "Gravity-1", end_code: int = 0) -> None:
        super().__init__(name, 4)
        self.calls: list[Any] = []
        self.end_code = end_code
        self.values: tuple[float, ...] = ()
        self.Unit = None
        self.readback = "tuple"

    def GravityBeginEdit(self) -> None:  # noqa: N802
        self.calls.append("begin")

    def SetGravitationalAcclerationValues(self, *values: float) -> None:  # noqa: N802
        self.values = values

    def GravityEndEdit(self) -> int:  # noqa: N802
        self.calls.append("end")
        return self.end_code

    def GetGravitationalAcclerationValues(self, *outs: Any) -> Any:  # noqa: N802
        if self.readback == "tuple":
            return self.values
        for out, value in zip(outs, self.values, strict=True):
            out.value = value
        return None


class _Lbc:
    def __init__(self, items: list[Any] | None = None) -> None:
        self.items: list[Any] = list(items or [])
        self.forces: list[tuple[Any, ...]] = []
        self.force_fails = False
        self.gravity: _Gravity | None = _Gravity()
        self.deleted: list[str] = []
        self.planes: list[Any] = []

    @property
    def Count(self) -> int:  # noqa: N802
        return len(self.items)

    def GetLoadsAndRestraints(self, i: int, err: Any) -> Any:  # noqa: N802
        return self.items[i]

    def AddForce3(self, *args: Any) -> Any:  # noqa: N802
        self.forces.append(args)
        args[-1].value = 5 if self.force_fails else 0
        if self.force_fails:
            return None
        load = _Load(f"Force-{len(self.forces)}" if len(self.forces) == 1 else None)
        self.items.append(load)
        return load

    def AddGravity(self, plane: Any, err: Any) -> Any:  # noqa: N802
        err.value = 0
        self.planes.append(plane)
        if self.gravity is not None:
            self.items.append(self.gravity)
        return self.gravity

    def DeleteLoadsAndRestraints(self, name: str) -> int:  # noqa: N802
        self.deleted.append(name)
        self.items = [i for i in self.items if i is None or i.Name != name]
        return 0

    def AddRestraint(self, kind: int, ents: Any, ref: Any, err: Any) -> Any:  # noqa: N802
        err.value = 0
        restraint = SimpleNamespace(RestraintType=kind, Name="Fixed-1", Type=2)
        self.items.append(restraint)
        return restraint


class _BeamModel(_Model):
    def __init__(self, bodies: list[_PartBody], planes: tuple[str, ...]) -> None:
        super().__init__(bodies)
        self.planes = {name: SimpleNamespace(Name=name) for name in planes}

    def FeatureByName(self, name: str) -> Any:  # noqa: N802
        return self.planes.get(name)


_RODS = [
    ("pipe(1)[2]", [1.0, 0.0, 0.0], [1.0, 0.8, 0.0]),
    ("pipe(1)[1]", [0.0, 0.0, 0.0], [1.5, 0.0, 0.0]),
]


def _setup(members: int = 2) -> tuple[_Adapter, _Study, _Lbc, _BeamModel]:
    study = _Study(list(_NAMES), members)
    lbc = _Lbc()
    study.LoadsAndRestraintsManager = lbc
    bodies: list[_PartBody] = [_RodBody(n, s, e) for n, s, e in _RODS]
    bodies.append(_PartBody("Boss-Extrude1", ["ICE"]))
    model = _BeamModel(bodies, ("Top Plane", "Front Plane"))
    return _Adapter(study, model), study, lbc, model


@pytest.fixture(autouse=True)
def _plain(monkeypatch: pytest.MonkeyPatch) -> None:
    """Plain VARIANTs, byref doubles and face resolution (points by x)."""

    def variant(kind: str, value: Any) -> Any:
        return _Out(value) if kind.startswith("out") else value

    monkeypatch.setattr(sim, "_variant", variant)
    monkeypatch.setattr(sw_io, "_byref_double", lambda: _Out(0.0))

    def resolve(self: sim.SimulationSession, items: list[Any]) -> Any:
        faces = []
        for item in items:
            x = item[0] if not isinstance(item, str) else 0
            if x < 0:
                raise LookupError("no face")
            body = {
                1: SimpleNamespace(Name="pipe(1)[1]"),
                2: SimpleNamespace(Name="Boss-Extrude1"),
                3: SimpleNamespace(Name=None),
                4: SimpleNamespace(Name="Imported"),
                5: None,
            }.get(int(x))
            faces.append(SimpleNamespace(GetBody=lambda b=body: b))
        return faces, [{} for _ in faces]

    monkeypatch.setattr(sim.SimulationSession, "resolve_faces", resolve)


# ---- add_load on beams -----------------------------------------------------


@pytest.mark.asyncio
async def test_a_per_length_force_on_every_beam() -> None:
    adapter, study, lbc, model = _setup()
    result = await adapter.add_load(
        None, "force", 2000, "Top Plane", True, None, "all", True
    )
    assert result.is_success, result.error
    data = result.data
    assert [r["name"] for r in data["beams"]] == ["pipe(1)[2]", "pipe(1)[1]"]
    assert [r["length_mm"] for r in data["beams"]] == pytest.approx([800.0, 1500.0])
    assert data["applied_total_n"] == pytest.approx(4600.0)
    assert data["name"] == ["Force-1", "Force on pipe(1)[1]"]
    assert (data["units"], data["per_length"]) == ("N/m", True)
    first = lbc.forces[0]
    assert first[:3] == (sim._FORCE_DIRECTIONAL, 2, sim._REF_PLANE)
    assert first[12] == sim._UCODE_NORMAL_TO_PLANE
    assert first[14] == pytest.approx([0.0, 0.0, -1600.0, 0.0, 0.0, 0.0])
    assert first[17] == [model.bodies[0]]
    assert first[18] is model.planes["Top Plane"]
    assert first[19] is False  # the flag applies a total; the adapter multiplies
    assert study.BeamManager.joints.calls == ["begin", "calculate", "end"]


@pytest.mark.asyncio
async def test_a_total_force_on_named_and_pointed_beams() -> None:
    adapter, study, lbc, _model = _setup()
    result = await adapter.add_load(
        None, "force", 500, "Front Plane", False, None,
        ["pipe(1)[1]", [1.0, 0.0, 0.0], "SolidBody 2(pipe(1)[1])"],
    )  # fmt: skip
    assert result.is_success, result.error
    assert result.data["name"] == "Force-1"
    assert result.data["applied_total_n"] == 500.0
    assert lbc.forces[0][14][2] == 500.0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("setup", "beams_arg", "message"),
    [
        ("no beams", "all", "has no beams; call set_study_beams"),
        ("", ["gone"], "'gone' is not a body of the study"),
        ("", [[-1.0, 0, 0]], "is on no body"),
        ("", ["Boss-Extrude1"], "'Boss-Extrude1' is not a beam in study 'Frame'"),
        ("no part body", ["pipe(1)[1]"], "Could not measure the length"),
        ("no extremes", ["pipe(1)[1]"], "Could not measure the length"),
        (
            "refused",
            ["pipe(1)[1]"],
            "did not add the force on beam 'pipe(1)[1]' (error 5)",
        ),
        ("plane", ["pipe(1)[1]"], "No reference plane named 'Side Plane'"),
    ],
)
async def test_beam_load_failures(setup: str, beams_arg: Any, message: str) -> None:
    adapter, study, lbc, model = _setup(0 if setup == "no beams" else 2)
    plane = "Side Plane" if setup == "plane" else "Top Plane"
    if setup == "no part body":
        model.bodies = model.bodies[:1]
    if setup == "no extremes":
        model.bodies[1].extreme_ok = False
    lbc.force_fails = setup == "refused"
    result = await adapter.add_load(None, "force", 1, plane, False, None, beams_arg)
    assert not result.is_success
    assert message in result.error


@pytest.mark.asyncio
async def test_add_load_refuses_bad_targets_before_any_com() -> None:
    adapter = _Adapter(None, None)
    result = await adapter.add_load(["a"], "force", 1, "Top Plane", False, None, "all")
    assert "not both" in result.error
    result = await adapter.add_load(None, "force", 1, "Top Plane", False, None, "all")
    assert result.error == "No active model"


# ---- beam faces and joints --------------------------------------------------


@pytest.mark.asyncio
async def test_a_fixture_on_a_beam_face_is_refused() -> None:
    adapter, study, lbc, _model = _setup()
    result = await adapter.add_fixture([[1.0, 0.0, 0.0]])
    assert "[1.0, 0.0, 0.0] is on 'pipe(1)[1]', which the study treats" in result.error
    assert lbc.items == []
    result = await adapter.add_load([[1.0, 5.0, 0.0]], "force", 5, "Top Plane")
    assert "which the study treats as a beam" in result.error


@pytest.mark.asyncio
async def test_a_fixture_on_the_block_recalculates_joints() -> None:
    adapter, study, lbc, _model = _setup()
    faces = [[2.0, 0, 0], [3.0, 0, 0], [4.0, 0, 0], [5.0, 0, 0]]
    result = await adapter.add_fixture(faces)
    assert result.is_success, result.error
    assert study.BeamManager.joints.calls == ["begin", "calculate", "end"]
    load = await adapter.add_load([[2.0, 0, 0]], "force", 5, "Top Plane")
    assert load.is_success, load.error
    assert study.BeamManager.joints.calls.count("calculate") == 2


@pytest.mark.asyncio
async def test_a_study_without_beams_skips_the_beam_steps() -> None:
    adapter, study, lbc, _model = _setup(members=0)
    result = await adapter.add_fixture([[1.0, 0.0, 0.0]])
    assert result.is_success, result.error
    assert study.BeamManager.joints.calls == []


# ---- add_gravity -----------------------------------------------------------


@pytest.mark.asyncio
async def test_gravity_is_added_then_replaced() -> None:
    adapter, study, lbc, model = _setup()
    lbc.items = [None, _Load("Force-1")]
    first = await adapter.add_gravity()
    assert first.is_success, first.error
    gravity = lbc.gravity
    assert gravity is not None
    assert gravity.values == (0.0, 0.0, -9.81)
    assert gravity.Unit == 0
    assert gravity.calls == ["begin", "end"]
    assert lbc.planes == [model.planes["Top Plane"]]
    assert first.data["vector_m_s2"] == [0.0, 0.0, -9.81]
    assert first.data["replaced"] is False and first.data["name"] == "Gravity-1"

    lbc.gravity = second_gravity = _Gravity(name=None)
    second_gravity.readback = "outs"
    second = await adapter.add_gravity("Front Plane", True, 1.62, "Frame")
    assert second.is_success, second.error
    assert lbc.deleted == ["Gravity-1"]  # live: editing it in place throws
    assert lbc.planes[-1] is model.planes["Front Plane"]
    assert second_gravity.values == (0.0, 0.0, 1.62)
    assert second.data["vector_m_s2"] == [0.0, 0.0, 1.62]
    assert second.data["replaced"] is True and second.data["name"] == "Gravity-1"
    assert [i.Name for i in lbc.items if i is not None] == ["Force-1", None]


@pytest.mark.asyncio
async def test_a_nameless_gravity_is_not_deleted() -> None:
    adapter, _study, lbc, _model = _setup()
    lbc.items = [_Gravity(name=None)]
    result = await adapter.add_gravity()
    assert result.data["replaced"] is True
    assert lbc.deleted == []


@pytest.mark.asyncio
async def test_gravity_failures() -> None:
    adapter, _study, lbc, _model = _setup()
    lbc.gravity = None
    assert "did not add gravity" in (await adapter.add_gravity()).error
    adapter, _study, lbc, _model = _setup()
    lbc.gravity = _Gravity(end_code=3)
    assert (
        "refused the gravity settings (error 3)" in (await adapter.add_gravity()).error
    )
    assert "No reference plane named 'X'" in (await adapter.add_gravity("X")).error
    assert (
        "acceleration_m_s2 must be"
        in (await adapter.add_gravity(acceleration_m_s2=0)).error
    )
    assert "plane's name" in (await adapter.add_gravity("normal")).error
    assert "plane's name" in (await adapter.add_gravity("")).error
    assert (await _Adapter(None, None).add_gravity()).error == "No active model"


# ---- beam results and listing ---------------------------------------------


def test_beam_stress_payload() -> None:
    raw = {"axial": (4, -1.5, 9, 2.25), "worst_case": (4, -3.0, 9, 3.0)}
    out = beams.beam_stress_payload(raw)
    assert out is not None
    assert out["axial"] == {
        "min": {"value": -1.5, "element": 4},
        "max": {"value": 2.25, "element": 9},
    }
    assert out["bending_dir1"] is None
    assert beams.beam_stress_payload({}) is None


def test_with_beam_results() -> None:
    payload = {"von_mises_mpa": {"max": 1}, "factor_of_safety": {"min": 2}}
    assert beams.with_beam_results(payload, None, 0, None) is payload
    only = beams.with_beam_results(payload, "beam", 2, {"worst_case": None})
    assert "von_mises_mpa" not in only and "factor_of_safety" not in only
    assert (only["beam_count"], only["body_treatment"]) == (2, "beam")
    mixed = beams.with_beam_results(payload, "mixed", 1, None)
    assert mixed["von_mises_scope"] == "solid bodies"
    assert mixed["von_mises_mpa"] == {"max": 1}


class _Results:
    def __init__(self) -> None:
        self.beam_calls: list[tuple[Any, ...]] = []

    def GetMinMaxDisplacement(self, c, step, ref, units, err):  # noqa: ANN001, ANN201, N802
        return (1, 0.0, 2, 1.5)

    def GetMinMaxStress(self, *args: Any) -> Any:  # noqa: N802
        return (1, 0.1, 2, 7.0)

    def GetMinMaxFactorOfSafety(self, *args: Any) -> Any:  # noqa: N802
        return [3.0, 9.0]

    def GetReactionForcesAndMoments(self, *args: Any) -> Any:  # noqa: N802
        return [1, 0.0, 1000.0, 0.0, 0, 0, 0]

    def GetBeamMinMaxStress(self, c: int, step: int, units: int, err: Any) -> Any:  # noqa: N802
        self.beam_calls.append((c, step, units))
        if c == 2:
            raise RuntimeError("unreadable")
        return (10 + c, -100.0 * (c + 1), 20 + c, 100.0 * (c + 1))


def _solved(members: int) -> tuple[_Adapter, _Study]:
    adapter, study, _lbc, _model = _setup(members)
    study.Results = _Results()
    study.Mesh = SimpleNamespace(NodeCount=10, ElementCount=5, MeshState=1)
    return adapter, study


@pytest.mark.asyncio
async def test_a_mixed_study_reports_beam_stress_and_solid_von_mises() -> None:
    adapter, study = _solved(2)
    data = (await adapter.get_study_results()).data
    assert (data["body_treatment"], data["beam_count"]) == ("mixed", 2)
    assert data["von_mises_scope"] == "solid bodies"
    assert data["von_mises_mpa"]["max"]["value"] == 7.0
    stress = data["beam_stress_mpa"]
    assert stress["worst_case"]["max"] == {"value": 400.0, "element": 23}
    assert stress["bending_dir2"] is None
    assert study.Results.beam_calls[0] == (0, 1, sim._N_PER_MM2)


@pytest.mark.asyncio
async def test_a_beams_only_study_drops_von_mises_and_a_solid_study_is_unchanged() -> (
    None
):
    adapter, study = _solved(2)
    study.solids = study.solids[:2]  # no plate: every body a beam
    data = (await adapter.get_study_results()).data
    assert data["body_treatment"] == "beam"
    assert "von_mises_mpa" not in data and "factor_of_safety" not in data
    solid, _study = _solved(0)
    plain = (await solid.get_study_results()).data
    assert "beam_stress_mpa" not in plain and "body_treatment" not in plain
    assert plain["von_mises_mpa"]["max"]["value"] == 7.0


@pytest.mark.asyncio
async def test_list_studies_shows_beams() -> None:
    adapter, study = _solved(2)
    study.ShellManager = SimpleNamespace(ShellCount=0)
    entry = (await adapter.list_studies()).data["studies"][0]
    assert (entry["body_treatment"], entry["beam_count"]) == ("mixed", 2)
    solid, solid_study = _solved(0)
    solid_study.ShellManager = SimpleNamespace(ShellCount=0)
    plain = (await solid.list_studies()).data["studies"][0]
    assert plain["body_treatment"] == "solid" and "beam_count" not in plain
