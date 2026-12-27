"""Beam treatment of study bodies: the pure helpers and the COM side over fakes.

The fakes follow the 2026-12-02 probe (the author's pitfall #54): a study lists
every body in its SolidManager whatever its treatment, weldment members start
as beams, ``BeamManager.GetBeamBodyByName(<study body name>)`` returns a beam
or None, ``ConvertToBeamBody`` returns 0 and ``ConvertToSolidBody`` None.

From Anoymoboy's SolidworksMCP-python (MIT), with thanks:
https://github.com/Anoymoboy/SolidworksMCP-python,
``tests/solidworks_mcp/adapters/solidworks/test_simulation_beams.py`` @ 1671cee5.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from solidworks_mcp.adapters.base import AdapterResult, AdapterResultStatus
from solidworks_mcp.adapters.solidworks import simulation as sim
from solidworks_mcp.adapters.solidworks import simulation_beams as beams

# ---- pure helpers ----------------------------------------------------------


def test_normalize_element() -> None:
    assert beams.normalize_element(" Truss ") == "truss"
    with pytest.raises(ValueError, match="element must be"):
        beams.normalize_element("shell")


@pytest.mark.parametrize("value", [None, "all", " ALL "])
def test_validate_bodies_all(value: Any) -> None:
    assert beams.validate_bodies(value) == "all"


def test_validate_bodies_names_and_points() -> None:
    assert beams.validate_bodies([" pipe[1] ", (1, 2, 3)]) == [
        "pipe[1]",
        [1.0, 2.0, 3.0],
    ]


@pytest.mark.parametrize("value", ["pipe", [], {"a": 1}])
def test_validate_bodies_needs_a_list(value: Any) -> None:
    with pytest.raises(ValueError, match="'all' or a list"):
        beams.validate_bodies(value)


@pytest.mark.parametrize("item", ["  ", [1, 2], [1, 2, float("nan")], 5, ["a", 1, 2]])
def test_validate_bodies_bad_items(item: Any) -> None:
    with pytest.raises(ValueError, match="must be a body name or a point"):
        beams.validate_bodies([item])


def test_validate_section() -> None:
    assert beams.validate_section("beam") == {}
    assert beams.validate_section("truss", 27800, None, "1") == {
        "torsional_constant_mm4": 27800.0,
        "shear_factor_z": 1.0,
    }
    with pytest.raises(ValueError, match="not to element 'solid'"):
        beams.validate_section("solid", shear_factor_y=1)
    for bad in (-1, 0, "x", float("inf")):
        with pytest.raises(ValueError, match="must be a positive number"):
            beams.validate_section("beam", bad)


def test_units_and_names() -> None:
    assert beams.mm4_to_m4(27800) == pytest.approx(2.78e-8)
    assert beams.m4_to_mm4(2.78e-8) == 27800.0
    assert beams.m4_to_mm4("x") is None
    assert beams.part_body_name("SolidBody 1(pipe 1.5 sch 40(1)[2])") == (
        "pipe 1.5 sch 40(1)[2]"
    )
    assert beams.part_body_name("Plate") == "Plate"
    names = ["SolidBody 1(pipe[1])", "SolidBody 2(Boss-Extrude1)"]
    assert beams.find_body("PIPE[1]", names) == 0
    assert beams.find_body("SolidBody 2(Boss-Extrude1)", names) == 1
    assert beams.find_body("nothing", names) is None


def test_element_and_treatment_names() -> None:
    assert beams.element_name(0) == "beam"
    assert beams.element_name(1) == "truss"
    assert beams.element_name(7) == "beam"
    assert beams.element_name(None) == "beam"
    assert beams.treatment_of(["solid"]) == "solid"
    assert beams.treatment_of(["beam", "truss"]) == "beam"
    assert beams.treatment_of(["beam", "solid"]) == "mixed"


def test_rows_and_payload() -> None:
    solid = beams.body_row("SolidBody 2(Plate)", "solid")
    assert solid == {
        "name": "Plate",
        "study_body": "SolidBody 2(Plate)",
        "element": "solid",
    }
    beam = beams.body_row("SolidBody 1(pipe[1])", "truss", 2.78e-8, 1, "x")
    assert beam["torsional_constant_mm4"] == 27800.0
    assert (beam["shear_factor_y"], beam["shear_factor_z"]) == (1.0, None)
    payload = beams.beams_payload("S", [beam, solid], ["pipe[1]"], 0)
    assert payload["beam_count"] == 1
    assert payload["body_treatment"] == "mixed"
    assert payload["joints_recalculated"] is True
    assert beams.beams_payload("S", [solid], [], None)["joints_recalculated"] is False


def test_no_body_messages() -> None:
    assert "'gone' is not a body" in beams.no_body_message("gone")
    assert "is on no body" in beams.no_body_message([1.0, 2.0, 3.0])


# ---- fakes -----------------------------------------------------------------


class _Out:
    def __init__(self, value: Any) -> None:
        self.value = value


class _Beam:
    def __init__(self, manager: _BeamManager, name: str, end_code: int = 0) -> None:
        self.manager, self.name = manager, name
        self.BeamType = 0
        self.BeamTorsionalConstant = 2.57975586e-7
        self.BeamShearY = self.BeamShearZ = 1.0
        self.end_code = end_code
        self.edits: list[str] = []

    def BeamBeginEdit(self) -> None:  # noqa: N802
        self.edits.append("begin")

    def BeamEndEdit(self) -> int:  # noqa: N802
        self.edits.append("end")
        return self.end_code

    def ConvertToSolidBody(self) -> None:  # noqa: N802
        del self.manager.beams[self.name]


class _JointGroup:
    def __init__(self) -> None:
        self.calls: list[str] = []
        self.IncludeAllSelectedBeam = False
        self.IncludeTreatAsJointForClearanceLessThan = False

    def JointsBeginEdit(self) -> None:  # noqa: N802
        self.calls.append("begin")

    def CalculateJoints(self) -> None:  # noqa: N802
        self.calls.append("calculate")

    def JointsEndEdit(self) -> int:  # noqa: N802
        self.calls.append("end")
        return 0


class _BeamManager:
    def __init__(self) -> None:
        self.beams: dict[str, _Beam] = {}
        self.joints = _JointGroup()

    @property
    def BeamCount(self) -> int:  # noqa: N802
        return len(self.beams)

    def GetBeamBodyByName(self, name: str, err: Any) -> Any:  # noqa: N802
        return self.beams.get(name)

    def GetJointGroup(self, err: Any) -> _JointGroup:  # noqa: N802
        return self.joints


class _Solid:
    def __init__(
        self, manager: _BeamManager, name: str, convertible: bool = True
    ) -> None:
        self.manager, self.SolidBodyName = manager, name
        self.convertible = convertible

    def ConvertToBeamBody(self) -> int:  # noqa: N802
        if not self.convertible:
            return 3
        if self.SolidBodyName in self.manager.beams:
            return 1
        self.manager.beams[self.SolidBodyName] = _Beam(self.manager, self.SolidBodyName)
        return 0


class _Study:
    def __init__(self, names: list[str], members: int, analysis: int = 0) -> None:
        self.Name = "Frame"
        self.AnalysisType = analysis
        self.BeamManager = _BeamManager()
        self.solids = [_Solid(self.BeamManager, n) for n in names]
        for solid in self.solids[:members]:  # a new study: members are beams
            solid.ConvertToBeamBody()
        comp = SimpleNamespace(  # one index past the bodies returns nothing
            SolidBodyCount=len(self.solids) + 1,
            GetSolidBodyAt=lambda j, err: (
                self.solids[j] if j < len(self.solids) else None
            ),
        )
        self.SolidManager = SimpleNamespace(
            ComponentCount=1, GetComponentAt=lambda i, err: comp
        )


class _Feature:
    def __init__(self, kind: str) -> None:
        self.kind = kind

    def GetTypeName2(self) -> str:  # noqa: N802
        return self.kind


class _PartBody:
    def __init__(self, name: str, kinds: list[str]) -> None:
        self.Name = name
        self.features = [_Feature(k) for k in kinds]

    def GetFeatures(self) -> list[_Feature]:  # noqa: N802
        return self.features


class _Model:
    def __init__(self, bodies: list[_PartBody]) -> None:
        self.bodies = bodies

    def GetType(self) -> int:  # noqa: N802
        return 1

    def GetBodies2(self, kind: int, visible_only: bool) -> list[_PartBody]:  # noqa: N802
        return self.bodies


class _Adapter(beams.SolidWorksSimulationBeamMixin, sim.SolidWorksSimulationMixin):
    def __init__(self, study: _Study | None, model: Any) -> None:
        manager = SimpleNamespace(
            StudyCount=1 if study else 0,
            ActiveStudy=0 if study else -1,
            GetStudy=lambda i: study,
        )
        cosmos = SimpleNamespace(ActiveDoc=SimpleNamespace(StudyManager=manager))
        addin = SimpleNamespace(CosmosWorks=cosmos)
        self.swApp = SimpleNamespace(GetAddInObject=lambda progid: addin)
        self.currentModel = model

    def _handle_com_operation(self, name, operation, *args):  # noqa: ANN001, ANN202
        try:
            return AdapterResult(
                status=AdapterResultStatus.SUCCESS, data=operation(*args)
            )
        except Exception as e:  # noqa: BLE001 - mirror the real adapter
            return AdapterResult(
                status=AdapterResultStatus.ERROR, error=f"Error in {name}: {e}"
            )

    def _attempt(self, operation, default=None):  # noqa: ANN001, ANN202
        try:
            return operation()
        except Exception:  # noqa: BLE001
            return default


_NAMES = [
    "SolidBody 1(pipe(1)[2])",
    "SolidBody 2(pipe(1)[1])",
    "SolidBody 3(Boss-Extrude1)",
]
_PART = [
    _PartBody("pipe(1)[2]", ["WeldMemberFeat"]),
    _PartBody("pipe(1)[1]", ["Sketch", "WeldMemberFeat"]),
    _PartBody("Boss-Extrude1", ["ICE"]),
]


def _frame(members: int = 2, analysis: int = 0) -> tuple[_Adapter, _Study]:
    study = _Study(list(_NAMES), members, analysis)
    return _Adapter(study, _Model(list(_PART))), study


@pytest.fixture(autouse=True)
def _plain(monkeypatch: pytest.MonkeyPatch) -> None:
    """Plain stand-ins for VARIANTs and face resolution (points by x)."""

    def variant(kind: str, value: Any) -> Any:
        return _Out(value) if kind.startswith("out") else value

    monkeypatch.setattr(sim, "_variant", variant)

    def resolve(self: sim.SimulationSession, items: list[Any]) -> Any:
        x = items[0][0]
        if x < 0:
            raise LookupError("no face")
        body = {
            1: SimpleNamespace(Name="pipe(1)[1]"),
            2: SimpleNamespace(Name="Boss-Extrude1"),
            3: SimpleNamespace(Name=None),
        }.get(int(x))
        face = SimpleNamespace(GetBody=lambda: body)
        return [face], [{}]

    monkeypatch.setattr(sim.SimulationSession, "resolve_faces", resolve)


def _elements(data: dict[str, Any]) -> dict[str, str]:
    return {row["name"]: row["element"] for row in data["bodies"]}


# ---- set_study_beams -------------------------------------------------------


@pytest.mark.asyncio
async def test_all_reads_members_as_beams_and_leaves_the_plate_solid() -> None:
    adapter, study = _frame()
    result = await adapter.set_study_beams()
    assert result.is_success, result.error
    data = result.data
    assert _elements(data) == {
        "pipe(1)[2]": "beam",
        "pipe(1)[1]": "beam",
        "Boss-Extrude1": "solid",
    }
    assert data["changed"] == []  # already beams: nothing converted again
    assert data["beam_count"] == 2 and data["body_treatment"] == "mixed"
    beam = data["bodies"][0]
    assert beam["study_body"] == _NAMES[0]
    assert beam["torsional_constant_mm4"] == pytest.approx(257975.586)
    assert (beam["shear_factor_y"], beam["shear_factor_z"]) == (1.0, 1.0)
    joints = study.BeamManager.joints
    assert joints.calls == ["begin", "calculate", "end"]
    assert joints.IncludeAllSelectedBeam is True
    assert joints.IncludeTreatAsJointForClearanceLessThan is True
    assert data["joints_recalculated"] is True


@pytest.mark.asyncio
async def test_all_converts_a_member_that_was_made_solid() -> None:
    adapter, study = _frame(members=1)  # pipe(1)[1] is a solid now
    data = (await adapter.set_study_beams("all")).data
    assert data["changed"] == ["pipe(1)[1]"]
    assert _elements(data)["pipe(1)[1]"] == "beam"


@pytest.mark.asyncio
async def test_a_named_body_becomes_a_truss_with_section_values() -> None:
    adapter, study = _frame()
    result = await adapter.set_study_beams(
        ["pipe(1)[1]", "SolidBody 2(pipe(1)[1])"], "truss", 27800, 1, 1
    )
    data = result.data
    assert data["changed"] == ["pipe(1)[1]"]
    assert _elements(data) == {
        "pipe(1)[2]": "beam",
        "pipe(1)[1]": "truss",
        "Boss-Extrude1": "solid",
    }
    truss = study.BeamManager.beams[_NAMES[1]]
    assert truss.BeamType == 1
    assert truss.BeamTorsionalConstant == pytest.approx(2.78e-8)
    assert truss.edits == ["begin", "end"]  # once, though named twice
    assert data["bodies"][1]["torsional_constant_mm4"] == 27800.0


@pytest.mark.asyncio
async def test_a_point_names_a_body_and_the_plate_can_become_a_beam() -> None:
    adapter, study = _frame()
    data = (await adapter.set_study_beams([[2.0, 0.0, 0.0]])).data
    assert data["changed"] == ["Boss-Extrude1"]
    assert data["body_treatment"] == "beam"
    same = (await adapter.set_study_beams([[1.0, 0.0, 0.0]], "beam")).data
    assert same["changed"] == []  # already a beam of that type


@pytest.mark.asyncio
async def test_solid_turns_beams_back_and_leaves_solids_alone() -> None:
    adapter, study = _frame()
    data = (
        await adapter.set_study_beams(["pipe(1)[2]", "Boss-Extrude1"], "solid")
    ).data
    assert data["changed"] == ["pipe(1)[2]"]
    assert _elements(data)["pipe(1)[2]"] == "solid"
    data = (await adapter.set_study_beams(["pipe(1)[1]"], "solid")).data
    assert data["body_treatment"] == "solid"
    assert data["joints_recalculated"] is False  # no beams left to join
    assert study.BeamManager.joints.calls == ["begin", "calculate", "end"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("bodies", "message"),
    [
        (["gone"], "'gone' is not a body of the study"),
        ([[-1.0, 0.0, 0.0]], "is on no body"),
        ([[3.0, 0.0, 0.0]], "is on no body"),
        ([[9.0, 0.0, 0.0]], "is on no body"),
    ],
)
async def test_unknown_bodies_change_nothing(bodies: Any, message: str) -> None:
    adapter, study = _frame()
    result = await adapter.set_study_beams(["pipe(1)[1]", *bodies], "truss")
    assert not result.is_success
    assert message in result.error
    assert study.BeamManager.beams[_NAMES[1]].BeamType == 0


@pytest.mark.asyncio
async def test_refusals() -> None:
    adapter, study = _frame()
    for args, message in (
        (("all", "shell"), "element must be"),
        ((["  "],), "must be a body name"),
        (("all", "solid", 5), "not to element 'solid'"),
    ):
        result = await adapter.set_study_beams(*args)
        assert message in result.error
    thermal, _ = _frame(analysis=3)
    result = await thermal.set_study_beams()
    assert "needs a static, frequency or buckling study; 'Frame' is thermal" in (
        result.error
    )
    for modal in (1, 2):  # frequency and buckling studies take beams
        study, _ = _frame(analysis=modal)
        assert (await study.set_study_beams()).is_success
    empty = _Adapter(_Study([], 0), _Model([]))
    assert "no bodies" in (await empty.set_study_beams()).error
    no_part = _Adapter(None, None)
    assert (await no_part.set_study_beams()).error == "No active model"


@pytest.mark.asyncio
async def test_solidworks_failures_are_reported() -> None:
    adapter, study = _frame()
    study.solids[2].convertible = False
    result = await adapter.set_study_beams(["Boss-Extrude1"])
    assert "did not make 'Boss-Extrude1' a beam (error 3)" in result.error
    adapter, study = _frame()
    study.BeamManager.beams[_NAMES[0]].end_code = 2
    result = await adapter.set_study_beams(["pipe(1)[2]"], "truss")
    assert "did not edit beam 'pipe(1)[2]' (error 2)" in result.error


@pytest.mark.asyncio
async def test_a_part_with_no_member_features_keeps_every_body_as_is() -> None:
    study = _Study(list(_NAMES), 0)
    adapter = _Adapter(study, _Model([_PartBody("Imported1", ["BaseBody"])]))
    data = (await adapter.set_study_beams()).data
    assert data["body_treatment"] == "solid" and data["changed"] == []
