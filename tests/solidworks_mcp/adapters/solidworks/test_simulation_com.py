"""The COM side of the static simulation module, over fake Simulation objects.

The fakes follow what the task 1.1 probe measured on SOLIDWORKS 2025
(the author's pitfall #38): ``ActiveStudy`` is an index (-1 for none), a fixture
exposes ``RestraintType`` and a load does not, ``MeshState`` goes 0 -> 1 on
meshing, ``Results`` is None until a run, and Simulation's ByRef outs are
VARIANTs read through ``.value``.

From Anoymoboy's SolidworksMCP-python (MIT), with thanks:
https://github.com/Anoymoboy/SolidworksMCP-python,
``tests/solidworks_mcp/adapters/solidworks/test_simulation_com.py`` @ 1671cee5.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from solidworks_mcp.adapters.base import AdapterResult, AdapterResultStatus
from solidworks_mcp.adapters.solidworks import face_selection as fs
from solidworks_mcp.adapters.solidworks import simulation as sim
from solidworks_mcp.adapters.solidworks import simulation_support as support

# ---- fakes -----------------------------------------------------------------


class _Out:
    def __init__(self, value: Any) -> None:
        self.value = value


class _Restraint:
    RestraintType = 0


class _Force:
    ForceType = 1


class _Pressure:
    PressureType = 0

    def __init__(self, end_code: int = 0) -> None:
        self.Value = 0.0
        self.edits: list[str] = []
        self._end = end_code

    def PressureBeginEdit(self) -> None:  # noqa: N802
        self.edits.append("begin")

    def PressureEndEdit(self) -> int:  # noqa: N802
        self.edits.append("end")
        return self._end


class _RemoteLoad:
    """Records the edit calls; live, its Get* readbacks return None."""

    def __init__(self, end_code: int = 0) -> None:
        self.edits: list[tuple[str, tuple[Any, ...]]] = []
        self._end = end_code
        self.ConnectionType = 0
        self.LocationUnit = -1
        self.ForceUnit = -1

    def __getattr__(self, name: str) -> Any:
        if not name.startswith(("RemoteLoad", "Set")):
            raise AttributeError(name)  # e.g. RestraintType: a load has none

        def call(*args: Any) -> Any:
            self.edits.append((name, args))
            return self._end if name == "RemoteLoadEndEdit" else None

        return call


class _Lbc:
    def __init__(self) -> None:
        self.items: list[Any] = []
        self.calls: list[tuple[str, tuple[Any, ...]]] = []
        self.err = 0
        self.refuse = False
        self.pressure_end = 0
        self.remote_end = 0

    @property
    def Count(self) -> int:  # noqa: N802
        return len(self.items)

    def GetLoadsAndRestraints(self, i: int, err: Any) -> Any:  # noqa: N802
        return self.items[i] if i != 99 else None

    def _add(self, name: str, item: Any, args: tuple[Any, ...]) -> Any:
        self.calls.append((name, args))
        args[-1].value = self.err
        if self.refuse:
            return None
        self.items.append(item)
        return item

    def AddRestraint(self, *args: Any) -> Any:  # noqa: N802
        return self._add("AddRestraint", _Restraint(), args)

    def AddForce3(self, *args: Any) -> Any:  # noqa: N802
        return self._add("AddForce3", _Force(), args)

    def AddPressure(self, *args: Any) -> Any:  # noqa: N802
        return self._add("AddPressure", _Pressure(self.pressure_end), args)

    def AddRemoteLoad(self, *args: Any) -> Any:  # noqa: N802
        return self._add("AddRemoteLoad", _RemoteLoad(self.remote_end), args)


class _Mesh:
    def __init__(self) -> None:
        self.MesherType = 2  # SOLIDWORKS' default: blended curvature-based
        self.Quality = 1
        self.MeshState = 0
        self.NodeCount = 0
        self.ElementCount = 0

    def GetDefaultElementSizeAndTolerance(self, unit: int, el: Any, tol: Any) -> None:  # noqa: N802
        el.value, tol.value = 2.155, 0.1078


class _Results:
    def __init__(self, broken: bool = False, fos: bool = True) -> None:
        self.broken, self.fos = broken, fos

    def GetMinMaxDisplacement(self, comp: int, *_a: Any) -> Any:  # noqa: N802
        if self.broken:
            raise RuntimeError("no results")
        return (4, -0.0047488, 1, 0.0) if comp == 0 else (1, 0.0, 4, 0.0047498)

    def GetMinMaxStress(self, *_a: Any) -> Any:  # noqa: N802
        return (8601, 5.3862, 7, 14.1954)

    def GetReactionForcesAndMoments(self, step: int, *_a: Any) -> Any:  # noqa: N802
        assert step == 0
        return [1, -4.0, -6.0, -1.0, 0, 0, 0, 0, 0, 2, -6.0, -4.0, -9.0, 0, 0, 0, 0, 0]

    def GetMinMaxFactorOfSafety(self, *args: Any) -> Any:  # noqa: N802
        if not self.fos:
            raise RuntimeError("fos")
        assert args[2] == sim.FOS_CRITERION_AUTOMATIC
        return [15.5398, 40.9557]

    # Frequency and buckling results, flat as measured live (the author's pitfall #55).
    def GetResonantFrequencies(self, err: Any) -> Any:  # noqa: N802
        return (1, 658.496, 104.8029, 0.0095417, 2, 4079.57, 649.2832, 0.0015402)

    def GetMassParticipation(self, err: Any) -> Any:  # noqa: N802
        return (1, 0.0, 0.4769, 0.1355, 2, 0.0, 0.1347, 0.0545)

    def GetBucklingLoadFactors(self, err: Any) -> Any:  # noqa: N802
        return (1, 43.1899, 2, 382.5224)


class _Body:
    def __init__(self, ok: bool = True) -> None:
        self.ok = ok
        self.applied: list[tuple[str, str]] = []

    def SetLibraryMaterial(self, path: str, name: str) -> bool:  # noqa: N802
        self.applied.append((path, name))
        return self.ok


class _Component:
    def __init__(self, bodies: list[_Body]) -> None:
        self.bodies = bodies

    @property
    def SolidBodyCount(self) -> int:  # noqa: N802
        return len(self.bodies) + 1  # one index that returns nothing

    def GetSolidBodyAt(self, j: int, err: Any) -> Any:  # noqa: N802
        return self.bodies[j] if j < len(self.bodies) else None


class _SolidManager:
    def __init__(self, bodies: list[_Body]) -> None:
        self.ComponentCount = 2  # the second returns nothing
        self.comp = _Component(bodies)

    def GetComponentAt(self, i: int, err: Any) -> Any:  # noqa: N802
        return self.comp if i == 0 else None


class _Options:
    """ICWStaticStudyOptions with SOLIDWORKS' H-adaptive defaults."""

    def __init__(self) -> None:
        self.AdaptiveMethodType = 0
        self.HAdaptiveTargetAccuracy = 2
        self.HAdaptiveAccuracyBias = 0.5
        self.HAdaptiveMaxNoIterations = 3
        self.ignore = False

    def __setattr__(self, name: str, value: Any) -> None:
        if name == "AdaptiveMethodType" and getattr(self, "ignore", False):
            return
        super().__setattr__(name, value)


class _Study:
    def __init__(self, name: str, analysis: int = 0, shells: int = 0) -> None:
        self.Name = name
        self.AnalysisType = analysis
        self.StaticStudyOptions = _Options()
        self.FrequencyStudyOptions = SimpleNamespace(NoOfFrequencies=5, Options=0)
        self.BucklingStudyOptions = SimpleNamespace(BucklingModes=1)
        self.ShellManager = SimpleNamespace(ShellCount=shells)
        self.LoadsAndRestraintsManager = _Lbc()
        self.Mesh = _Mesh()
        self.Results: Any = None
        self.SolidManager = _SolidManager([_Body()])
        self.mesh_code = 0
        self.run_code = 0
        self.mesh_calls: list[tuple[Any, ...]] = []

    def CreateMesh(self, unit: int, size: float, tol: float) -> int:  # noqa: N802
        self.mesh_calls.append((unit, size, tol))
        if self.mesh_code == 0:
            self.Mesh.MeshState = 1
            self.Mesh.NodeCount, self.Mesh.ElementCount = 11769, 7294
        return self.mesh_code

    def RunAnalysis(self) -> int:  # noqa: N802
        if self.run_code == 0 and not getattr(self, "no_results", False):
            self.Results = _Results()
            if self.StaticStudyOptions.AdaptiveMethodType == 1:  # refined
                self.Mesh.NodeCount, self.Mesh.ElementCount = 39807, 23084
        return self.run_code


class _Manager:
    def __init__(self) -> None:
        self.studies: list[_Study] = []
        self.ActiveStudy = -1
        self.create_err = 0
        self.refuse = False

    @property
    def StudyCount(self) -> int:  # noqa: N802
        return len(self.studies)

    def GetStudy(self, i: int) -> _Study:  # noqa: N802
        self.current = i  # live: fetching a study leaves the others stale
        return self.studies[i]

    def DeleteStudy(self, name: str) -> int:  # noqa: N802
        self.deleted = [*getattr(self, "deleted", []), name]
        self.studies = [s for s in self.studies if s.Name != name]
        self.ActiveStudy = -1  # the adapter re-activates whatever it creates
        return 0

    def CreateNewStudy3(self, name: str, kind: int, mesh: int, err: Any) -> Any:  # noqa: N802
        err.value = self.create_err
        if self.refuse:
            return None
        self.created = [*getattr(self, "created", []), (name, kind)]
        self.studies.append(_Study(name, analysis=kind))
        return self.studies[-1]


class _App:
    def __init__(
        self, loaded: bool = True, loadable: bool = True, doc: bool = True
    ) -> None:
        self.manager = _Manager()
        cosmos = SimpleNamespace(
            ActiveDoc=SimpleNamespace(StudyManager=self.manager) if doc else None
        )
        self.addin = SimpleNamespace(CosmosWorks=cosmos)
        self.loaded, self.loadable = loaded, loadable
        self.load_calls: list[str] = []

    def GetAddInObject(self, progid: str) -> Any:  # noqa: N802
        assert progid == "SldWorks.Simulation"
        return self.addin if self.loaded else None

    def LoadAddIn(self, path: str) -> int:  # noqa: N802
        self.load_calls.append(path)
        self.loaded = self.loadable
        return 0 if self.loadable else 1

    def GetExecutablePath(self) -> str:  # noqa: N802
        return r"C:\SW\SLDWORKS.exe"

    def GetProcessID(self) -> int:  # noqa: N802
        return 42


class _Model:
    def __init__(self, doc_type: int = 1) -> None:
        self.doc_type = doc_type
        self.material = ""
        self.set_calls: list[tuple[str, str, str]] = []
        self.planes = {"Top Plane": SimpleNamespace(Name="Top Plane")}

    def GetType(self) -> int:  # noqa: N802
        return self.doc_type

    def ForceRebuild3(self, top_only: bool) -> bool:  # noqa: N802
        self.rebuilds = getattr(self, "rebuilds", 0) + 1
        return True

    def GetMaterialPropertyName2(self, config: str, database: Any) -> str:  # noqa: N802
        return self.material

    def SetMaterialPropertyName2(self, config: str, db: str, name: str) -> None:  # noqa: N802
        self.set_calls.append((config, db, name))
        if name != "Ignored":  # SolidWorks ignores names its library lacks
            self.material = name

    def FeatureByName(self, name: str) -> Any:  # noqa: N802
        return self.planes.get(name)


class _Adapter(sim.SolidWorksSimulationMixin):
    def __init__(self, app: _App | None = None, model: Any = "default") -> None:
        self.swApp = app or _App()
        self.currentModel = _Model() if model == "default" else model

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

    def _get_attr_or_call(self, obj, name):  # noqa: ANN001, ANN202
        value = getattr(obj, name)
        return value() if callable(value) else value


_FACES = [SimpleNamespace(name="end0"), SimpleNamespace(name="end1")]


@pytest.fixture(autouse=True)
def _plain(monkeypatch: pytest.MonkeyPatch) -> None:
    """Plain stand-ins for VARIANTs, the material library and face resolution."""

    def variant(kind: str, value: Any) -> Any:
        return _Out(value) if kind.startswith("out") else value

    monkeypatch.setattr(sim, "_variant", variant)
    monkeypatch.setattr(
        support, "material_library_folders", lambda adapter, app: ["lib"]
    )
    monkeypatch.setattr(
        support, "library_files", lambda folders: ["lib/solidworks materials.sldmat"]
    )
    monkeypatch.setattr(
        support,
        "find_library_material",
        lambda files, name, database=None: (
            (files[0], "solidworks materials") if name != "Unobtainium" else None
        ),
    )
    monkeypatch.setattr(
        support,
        "material_properties",
        lambda path, name: {
            "elastic_modulus_mpa": 210000.0,
            "poisson_ratio": 0.28,
            "yield_strength_mpa": 220.594,
        },
    )

    def resolve(self: sim.SimulationSession, items: list[Any]) -> Any:
        if any(i == "pr1:gone" for i in items):
            raise LookupError("That face no longer exists in the active part.")
        handles = [_FACES[0] if i == "pr1:a" else _FACES[1] for i in items]
        return handles, [
            {"face_id": str(i), "surface": "plane", "area_mm2": 100.0} for i in items
        ]

    monkeypatch.setattr(sim.SimulationSession, "resolve_faces", resolve)


async def _ready(adapter: _Adapter) -> _Study:
    assert (await adapter.create_study("S")).is_success
    assert (await adapter.set_study_material("Plain Carbon Steel")).is_success
    assert (await adapter.add_fixture(["pr1:a"])).is_success
    assert (await adapter.add_load(["pr1:b"], "force", 1000)).is_success
    return adapter.swApp.manager.studies[0]


# ---- create_study / list_studies -------------------------------------------


@pytest.mark.asyncio
async def test_create_study_loads_the_add_in_on_demand() -> None:
    app = _App(loaded=False)
    adapter = _Adapter(app)

    result = await adapter.create_study(" S ")

    assert result.is_success, result.error
    assert result.data == {
        "name": "S",
        "study_type": "static",
        "material": None,
        "adaptive": {"method": "none"},
        "body_treatment": "solid",
        "shell_count": 0,
    }
    assert app.load_calls == [r"C:\SW\Simulation\cosworks.dll"]
    assert app.manager.ActiveStudy == 0
    assert adapter.currentModel.rebuilds == 1  # Simulation needs a rebuilt body


@pytest.mark.asyncio
async def test_create_study_errors() -> None:
    adapter = _Adapter()
    await adapter.create_study("S")
    assert "already exists" in ((await adapter.create_study("S")).error or "")
    assert "study name is required" in ((await adapter.create_study("")).error or "")
    assert "study_type" in ((await adapter.create_study("T", "nonlinear")).error or "")

    adapter.swApp.manager.create_err = 3
    refused = await adapter.create_study("T")
    assert "did not create the study (error 3)" in (refused.error or "")
    adapter.swApp.manager.create_err, adapter.swApp.manager.refuse = 0, True
    assert "did not create" in ((await adapter.create_study("U")).error or "")


@pytest.mark.asyncio
async def test_create_study_keeps_an_already_active_new_study() -> None:
    adapter = _Adapter()
    adapter.swApp.manager.ActiveStudy = 0  # SolidWorks already activated it
    assert (await adapter.create_study("S")).is_success
    assert adapter.swApp.manager.ActiveStudy == 0


@pytest.mark.asyncio
async def test_simulation_unavailable() -> None:
    no_doc = await _Adapter(_App(doc=False)).create_study("S")
    assert (no_doc.error or "").startswith(sim.UNAVAILABLE_PREFIX)
    silent = _App(loaded=False)
    silent.LoadAddIn = lambda _: 0  # type: ignore[method-assign]
    no_object = await _Adapter(silent).create_study("S")
    assert "the add-in could not be loaded from" in (no_object.error or "")


@pytest.mark.asyncio
async def test_a_refused_add_in_is_not_loaded_or_read_again() -> None:
    app = _App(loaded=False, loadable=False)
    adapter = _Adapter(app)

    first = await adapter.create_study("S")
    app.loaded = True  # SolidWorks 2027 hands out an object after refusing it
    second = await adapter.create_study("S")
    listed = await adapter.list_studies()

    for result in (first, second):
        assert (result.error or "").startswith(sim.UNAVAILABLE_PREFIX)
        assert "restart SolidWorks first" in (result.error or "")
    assert listed.data["simulation_loaded"] is False
    assert len(app.load_calls) == 1


@pytest.mark.asyncio
async def test_needs_a_part() -> None:
    assert (await _Adapter(model=None).create_study("S")).error == "No active model"
    drawing = _Adapter(model=_Model(doc_type=3))
    for method, args in (
        ("create_study", ("S",)),
        ("set_study_material", ("AISI 1020",)),
        ("add_fixture", (["pr1:a"],)),
        ("add_load", (["pr1:a"], "force", 1.0)),
        ("create_study_mesh", ()),
        ("run_study", ()),
        ("get_study_results", ()),
        ("list_studies", ()),
    ):
        result = await getattr(drawing, method)(*args)
        assert "requires an active part or assembly document" in (result.error or ""), (
            method
        )


@pytest.mark.asyncio
async def test_list_studies_without_the_add_in_does_not_load_it() -> None:
    app = _App(loaded=False)

    result = await _Adapter(app).list_studies()

    assert result.data == {
        "studies": [],
        "active_study": None,
        "simulation_loaded": False,
    }
    assert app.load_calls == []


@pytest.mark.asyncio
async def test_list_studies_reports_each_step() -> None:
    adapter = _Adapter()
    study = await _ready(adapter)
    adapter.swApp.manager.studies.append(_Study("Freq", analysis=1))

    data = (await adapter.list_studies()).data
    entry, other = data["studies"]
    assert data["active_study"] == "S" and data["simulation_loaded"]
    assert entry["material"] == "Plain Carbon Steel"
    assert (entry["fixture_count"], entry["load_count"]) == (1, 1)
    assert not entry["meshed"] and not entry["has_results"]
    assert other["study_type"] == "frequency" and not other["active"]

    await adapter.run_study()
    after = (await adapter.list_studies()).data["studies"][0]
    assert after["meshed"] and after["has_results"] and after["node_count"] == 11769
    assert study.Mesh.MeshState == 1


# ---- frequency and buckling studies (add-frequency-buckling-studies) ----------


@pytest.mark.asyncio
async def test_create_frequency_and_buckling_studies_with_modes() -> None:
    adapter = _Adapter()
    manager = adapter.swApp.manager

    freq = await adapter.create_study("F", "frequency", modes=6)
    buck = await adapter.create_study("B", "buckling")

    assert freq.data["study_type"] == "frequency" and freq.data["modes"] == 6
    assert buck.data["study_type"] == "buckling" and buck.data["modes"] == 1
    assert manager.created == [("F", 1), ("B", 2)]
    assert manager.studies[0].FrequencyStudyOptions.Options == 0  # by count
    listed = {s["name"]: s for s in (await adapter.list_studies()).data["studies"]}
    assert (listed["F"]["study_type"], listed["F"]["modes"]) == ("frequency", 6)
    assert (listed["B"]["adaptive"], listed["B"]["modes"]) == ("none", 1)
    static = await adapter.create_study("S")
    assert "modes" not in static.data
    assert "modes" not in (await adapter.list_studies()).data["studies"][2]


@pytest.mark.asyncio
async def test_an_unreadable_adaptive_method_lists_as_none() -> None:
    adapter = _Adapter()
    await adapter.create_study("S")
    adapter.swApp.manager.studies[0].StaticStudyOptions = SimpleNamespace()

    assert (await adapter.list_studies()).data["studies"][0]["adaptive"] is None


@pytest.mark.asyncio
async def test_create_study_refuses_modes_and_adaptive_mismatches() -> None:
    adapter = _Adapter()
    for args, kwargs, fragment in (
        (("S", "static"), {"modes": 3}, "modes applies to frequency and buckling"),
        (("S", "frequency"), {"modes": 51}, "modes must be a whole number"),
        (("S", "buckling", "h"), {}, "adaptive applies to static studies only"),
    ):
        result = await adapter.create_study(*args, **kwargs)
        assert fragment in (result.error or "")
    assert adapter.swApp.manager.studies == []


@pytest.mark.asyncio
async def test_set_study_material_keeps_a_frequency_study() -> None:
    adapter = _Adapter()
    await adapter.create_study("F", "frequency", modes=4)

    assert (await adapter.set_study_material("Plain Carbon Steel")).is_success

    manager = adapter.swApp.manager
    assert manager.deleted == ["F"]
    assert manager.created == [("F", 1), ("F", 1)]
    assert manager.studies[0].FrequencyStudyOptions.NoOfFrequencies == 4
    entry = (await adapter.list_studies()).data["studies"][0]
    assert (entry["study_type"], entry["modes"]) == ("frequency", 4)


@pytest.mark.asyncio
async def test_a_frequency_study_runs_without_a_load_and_notes_one() -> None:
    adapter = _Adapter()
    await adapter.create_study("F", "frequency")
    await adapter.set_study_material("Plain Carbon Steel")
    await adapter.add_fixture(["pr1:a"])

    assert (await adapter.run_study()).is_success
    load = await adapter.add_load(["pr1:b"], "force", 1000)
    assert "pre-stresses the part" in load.data["note"]

    await adapter.create_study("B", "buckling")
    await adapter.set_study_material("Plain Carbon Steel")
    await adapter.add_fixture(["pr1:a"])
    refused = await adapter.run_study()
    assert "needs a load (add_load)" in (refused.error or "")
    plain = await adapter.add_load(["pr1:b"], "force", 1000)
    assert "note" not in plain.data


@pytest.mark.asyncio
async def test_frequency_and_buckling_results() -> None:
    adapter = _Adapter()
    await adapter.create_study("F", "frequency", modes=2)
    await adapter.set_study_material("Plain Carbon Steel")
    await adapter.add_fixture(["pr1:a"])
    assert "has no results" in ((await adapter.get_study_results()).error or "")
    await adapter.run_study()

    freq = (await adapter.get_study_results()).data

    assert freq["study_type"] == "frequency"
    assert freq["modes"][0] == {
        "mode": 1,
        "frequency_hz": 104.8029,
        "angular_rad_s": 658.496,
        "period_s": 0.00954172,
        "mass_participation": {"x": 0.0, "y": 0.4769, "z": 0.1355},
    }
    assert freq["cumulative_mass_participation"] == {"x": 0.0, "y": 0.6116, "z": 0.19}
    assert freq["mesh"] == {
        "adaptive": "none",
        "node_count": 11769,
        "element_count": 7294,
    }
    assert "displacement_mm" not in freq and "von_mises_mpa" not in freq

    await adapter.create_study("B", "buckling", modes=2)
    await adapter.set_study_material("Plain Carbon Steel")
    await adapter.add_fixture(["pr1:a"])
    await adapter.add_load(["pr1:b"], "force", 1000)
    await adapter.run_study()
    buck = (await adapter.get_study_results()).data
    assert buck["modes"] == [
        {"mode": 1, "load_factor": 43.1899},
        {"mode": 2, "load_factor": 382.5224},
    ]
    assert buck["critical_load_factor"] == 43.1899 and buck["study_type"] == "buckling"

    await adapter.create_study("S")
    await adapter.set_study_material("Plain Carbon Steel")
    await adapter.add_fixture(["pr1:a"])
    await adapter.add_load(["pr1:b"], "force", 1000)
    await adapter.run_study()
    assert (await adapter.get_study_results()).data["study_type"] == "static"


# ---- assemblies (add-assembly-simulation) ---------------------------------------


@pytest.mark.asyncio
async def test_set_study_material_on_an_assembly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[Any, ...]] = []

    def components(sess: Any, study: Any, component: Any, lib: str, name: str) -> Any:
        calls.append((component, lib, name))
        return [component] if component else ["A-1", "B-1"]

    monkeypatch.setattr(sim, "set_component_materials", components)
    assembly = _Adapter(model=_Model(doc_type=2))
    assert (await assembly.create_study("S")).data["material"] == "per component"

    every = await assembly.set_study_material("AISI 1020")
    one = await assembly.set_study_material("6061 Alloy", component="B-1")

    assert every.data["components"] == ["A-1", "B-1"]
    assert one.data["components"] == ["B-1"]
    assert calls == [
        (None, "SOLIDWORKS Materials", "AISI 1020"),
        ("B-1", "SOLIDWORKS Materials", "6061 Alloy"),
    ]
    assert assembly.currentModel.set_calls == []  # the part files are left alone
    blank = await assembly.set_study_material("AISI 1020", component=" ")
    assert "component must be a component instance name" in (blank.error or "")
    part = _Adapter()
    await part.create_study("S")
    on_part = await part.set_study_material("AISI 1020", component="A-1")
    assert "component applies to an assembly" in (on_part.error or "")


@pytest.mark.asyncio
async def test_a_solve_without_results_is_an_error() -> None:
    adapter = _Adapter()
    study = await _ready(adapter)
    study.no_results = True  # a dismissed solver dialog, RunAnalysis still 0

    result = await adapter.run_study()

    assert "finished the solve without results" in (result.error or "")


@pytest.mark.asyncio
async def test_add_remote_load_refuses_a_drawing() -> None:
    drawing = _Adapter(model=_Model(doc_type=3))
    refused = await drawing.add_remote_load(["pr1:a"], [1, 0, 0], [0, 0, 0], "rigid")
    assert "requires an active part or assembly document" in (refused.error or "")


# ---- material, fixtures, loads -------------------------------------------------


@pytest.mark.asyncio
async def test_an_empty_study_is_recreated_to_inherit_the_part_material() -> None:
    adapter = _Adapter()
    await adapter.create_study("Other")
    await adapter.create_study("S")
    old = adapter.swApp.manager.studies[1]

    result = await adapter.set_study_material("Plain Carbon Steel")

    assert result.data == {
        "study": "S",
        "material": "Plain Carbon Steel",
        "database": "SOLIDWORKS Materials",
        "elastic_modulus_mpa": 210000.0,
        "poisson_ratio": 0.28,
        "yield_strength_mpa": 220.594,
    }
    manager = adapter.swApp.manager
    assert manager.deleted == ["S"]
    assert [s.Name for s in manager.studies] == ["Other", "S"]
    assert manager.studies[1] is not old and manager.ActiveStudy == 1
    assert old.SolidManager.comp.bodies[0].applied == []  # never called
    assert adapter.currentModel.set_calls == [
        ("", "SOLIDWORKS Materials", "Plain Carbon Steel")
    ]


@pytest.mark.asyncio
async def test_a_set_up_study_gets_the_material_on_its_bodies() -> None:
    adapter = _Adapter()
    await adapter.create_study("S")
    await adapter.add_fixture(["pr1:a"])

    result = await adapter.set_study_material("AISI 1020")

    study = adapter.swApp.manager.studies[0]
    assert result.is_success and not getattr(adapter.swApp.manager, "deleted", [])
    assert study.SolidManager.comp.bodies[0].applied == [
        ("lib/solidworks materials.sldmat", "AISI 1020")
    ]


@pytest.mark.asyncio
async def test_recreating_an_earlier_study_makes_it_active() -> None:
    adapter = _Adapter()
    await adapter.create_study("S")
    await adapter.create_study("Other")  # now active (index 1)

    assert (await adapter.set_study_material("AISI 1020", study="S")).is_success

    manager = adapter.swApp.manager
    assert [s.Name for s in manager.studies] == ["Other", "S"]
    assert manager.ActiveStudy == 1  # the re-created S


@pytest.mark.asyncio
async def test_recreate_failure_is_reported() -> None:
    adapter = _Adapter()
    await adapter.create_study("S")
    adapter.swApp.manager.refuse = True
    failed = await adapter.set_study_material("AISI 1020")
    assert "did not re-create study 'S'" in (failed.error or "")


@pytest.mark.asyncio
async def test_set_study_material_custom_library_and_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    adapter = _Adapter()
    await adapter.create_study("S")
    monkeypatch.setattr(
        support,
        "find_library_material",
        lambda files, name, database=None: ("c.sldmat", "Custom"),
    )
    monkeypatch.setattr(support, "material_properties", lambda path, name: None)
    custom = await adapter.set_study_material("Mine")
    assert (
        custom.data["database"] == "Custom"
        and custom.data["elastic_modulus_mpa"] is None
    )

    assert "material_name is required" in (
        (await adapter.set_study_material(" ")).error or ""
    )
    monkeypatch.setattr(
        support, "find_library_material", lambda files, name, database=None: None
    )
    missing = await adapter.set_study_material("Unobtainium", "Custom")
    assert "list_available_materials" in (missing.error or "")


@pytest.mark.asyncio
async def test_set_study_material_refusals() -> None:
    adapter = _Adapter()
    await adapter.create_study("S")
    ignored = await adapter.set_study_material("Ignored")
    assert "did not apply 'Ignored' to the part" in (ignored.error or "")

    await adapter.add_fixture(["pr1:a"])
    study = adapter.swApp.manager.studies[0]
    study.SolidManager.comp.bodies[0].ok = False
    refused = await adapter.set_study_material("AISI 1020")
    assert "Simulation refused to change study 'S'" in (refused.error or "")
    assert "Create a new study" in (refused.error or "")
    study.SolidManager.comp.bodies.clear()
    no_body = await adapter.set_study_material("AISI 1020")
    assert "refused to change study" in (no_body.error or "")


@pytest.mark.asyncio
async def test_add_fixture_sends_the_faces_as_one_restraint() -> None:
    adapter = _Adapter()
    await adapter.create_study("S")

    result = await adapter.add_fixture(["pr1:a", "pr1:b"])

    assert result.data["name"] == "Fixed-1" and result.data["fixture_type"] == "fixed"
    lbc = adapter.swApp.manager.studies[0].LoadsAndRestraintsManager
    name, args = lbc.calls[0]
    assert (
        name == "AddRestraint"
        and args[0] == 0
        and args[1] == _FACES
        and args[2] is None
    )


@pytest.mark.asyncio
async def test_add_fixture_immovable_sends_restraint_type_1() -> None:
    adapter = _Adapter()
    await adapter.create_study("S")
    await adapter.add_fixture(["pr1:a"])

    result = await adapter.add_fixture(["pr1:b"], "Immovable")

    assert result.data["fixture_type"] == "immovable"
    assert result.data["name"] == "Immovable-2"
    lbc = adapter.swApp.manager.studies[0].LoadsAndRestraintsManager
    assert [args[0] for _name, args in lbc.calls] == [0, 1]


@pytest.mark.asyncio
async def test_add_fixture_errors() -> None:
    adapter = _Adapter()
    assert "call create_study first" in (
        (await adapter.add_fixture(["pr1:a"])).error or ""
    )
    await adapter.create_study("S")
    assert "fixture_type" in (
        (await adapter.add_fixture(["pr1:a"], "cyclic")).error or ""
    )
    assert "non-empty list" in ((await adapter.add_fixture([])).error or "")
    gone = await adapter.add_fixture(["pr1:gone"])
    assert "no longer exists" in (gone.error or "")
    lbc = adapter.swApp.manager.studies[0].LoadsAndRestraintsManager
    assert lbc.calls == []  # nothing added for a bad face
    lbc.err = 2
    assert "did not add the fixture (error 2)" in (
        (await adapter.add_fixture(["pr1:a"])).error or ""
    )
    unknown = await adapter.add_fixture(["pr1:a"], study="Nope")
    assert "No study named 'Nope' (studies: S)" in (unknown.error or "")


@pytest.mark.asyncio
async def test_add_load_arguments_follow_the_live_conventions() -> None:
    adapter = _Adapter()
    await adapter.create_study("S")
    lbc = adapter.swApp.manager.studies[0].LoadsAndRestraintsManager

    normal = await adapter.add_load(["pr1:b"], "force", 1000)
    plane = await adapter.add_load(["pr1:b"], "force", 100, "Top Plane", True)
    pressure = await adapter.add_load(["pr1:b"], "pressure", 10, reverse=True)

    assert normal.data["units"] == "N" and normal.data["name"] == "Force-1"
    assert plane.data["direction"] == "Top Plane" and plane.data["reverse"] is True
    assert pressure.data["units"] == "MPa" and pressure.data["name"] == "Pressure-3"

    (_, n_args), (_, p_args), (_, pr_args) = lbc.calls
    assert n_args[0] == 1 and n_args[2] == -1 and n_args[13] == 1000.0
    assert n_args[14] == [1.0] * 6 and n_args[17] == _FACES[1:] and n_args[18] is None
    assert p_args[0] == 0 and p_args[2] == 2 and p_args[12] == 4
    assert p_args[14] == [0.0, 0.0, -100.0]  # reverse negates
    assert p_args[18] is adapter.currentModel.planes["Top Plane"]
    assert pr_args[0] == 0
    pressure_obj = lbc.items[2]
    assert pressure_obj.Value == -10e6 and pressure_obj.edits == ["begin", "end"]


@pytest.mark.asyncio
async def test_add_load_errors() -> None:
    adapter = _Adapter()
    await adapter.create_study("S")
    lbc = adapter.swApp.manager.studies[0].LoadsAndRestraintsManager
    assert "positive number" in (
        (await adapter.add_load(["pr1:a"], "force", -1)).error or ""
    )
    plane = await adapter.add_load(["pr1:a"], "force", 1, "Side Plane")
    assert "No reference plane named 'Side Plane'" in (plane.error or "")
    lbc.err = 5
    refused = await adapter.add_load(["pr1:a"], "force", 1)
    assert "did not add the force (error 5)" in (refused.error or "")
    lbc.err, lbc.refuse = 0, True
    assert "did not add the pressure" in (
        (await adapter.add_load(["pr1:a"], "pressure", 1)).error or ""
    )
    lbc.refuse, lbc.pressure_end = False, 7
    assert "refused the pressure value" in (
        (await adapter.add_load(["pr1:a"], "pressure", 1)).error or ""
    )


# ---- mesh, run, results ----------------------------------------------------------


@pytest.mark.asyncio
async def test_mesh_study_default_and_given_size() -> None:
    adapter = _Adapter()
    await adapter.create_study("S")
    study = adapter.swApp.manager.studies[0]

    default = await adapter.create_study_mesh()
    sized = await adapter.create_study_mesh("draft", 4.0)

    assert default.data == {
        "study": "S",
        "quality": "high",
        "mesher": "blended_curvature",  # the study's mesher is kept
        "element_size_mm": 2.155,
        "node_count": 11769,
        "element_count": 7294,
    }
    assert sized.data["quality"] == "draft" and study.Mesh.Quality == 0
    assert study.mesh_calls == [(0, 2.155, 0.1078), (0, 4.0, 0.2)]


@pytest.mark.asyncio
async def test_a_study_is_fetched_last_before_it_is_used() -> None:
    # Live: a study object goes stale once another study is fetched; meshing
    # A through one failed the run with MeshNotFound (23) and read no results.
    adapter = _Adapter()
    await adapter.create_study("A")
    assert (await adapter.set_study_material("Plain Carbon Steel", "A")).is_success
    assert (await adapter.add_fixture(["pr1:a"], study="A")).is_success
    assert (await adapter.add_load(["pr1:b"], "force", 1000, study="A")).is_success
    await adapter.create_study("B")
    manager = adapter.swApp.manager
    a = manager.studies[0]
    used: list[int] = []
    for method in ("CreateMesh", "RunAnalysis"):
        real = getattr(a, method)

        def spy(*args: Any, _real: Any = real) -> Any:
            used.append(manager.current)
            return _real(*args)

        setattr(a, method, spy)

    assert (await adapter.create_study_mesh(study="A")).data["study"] == "A"
    assert (await adapter.run_study("A")).data["study"] == "A"
    manager.ActiveStudy = 0
    assert (await adapter.create_study_mesh()).data["study"] == "A"  # the active one

    assert used == [0, 0, 0]
    assert manager.ActiveStudy == 0


@pytest.mark.asyncio
async def test_mesh_study_errors() -> None:
    adapter = _Adapter()
    await adapter.create_study("S")
    assert "quality" in ((await adapter.create_study_mesh("fine")).error or "")
    assert "element_size_mm" in (
        (await adapter.create_study_mesh("high", 0)).error or ""
    )
    adapter.swApp.manager.studies[0].mesh_code = 3
    failed = await adapter.create_study_mesh()
    assert "Meshing failed: ElementSizeTooSmall (3)" in (failed.error or "")


@pytest.mark.asyncio
async def test_strength_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    adapter = _Adapter()
    study = await _ready(adapter)
    await adapter.run_study()
    study.Results = _Results(fos=False)
    monkeypatch.setattr(
        support,
        "material_properties",
        lambda path, name: {"yield_strength_mpa": 0, "tensile_strength_mpa": 80},
    )
    fos = (await adapter.get_study_results()).data["factor_of_safety"]
    assert fos["min"] is None and "no yield strength" in fos["reason"]
    assert fos["against_ultimate"]["min"] == round(80 / 14.1954, 4)
    adapter.currentModel.material = ""
    unknown = (await adapter.get_study_results()).data["factor_of_safety"]
    assert "no yield strength" not in unknown["reason"]
    assert "strength_mpa" in unknown["reason"]


@pytest.mark.asyncio
async def test_run_and_results() -> None:
    adapter = _Adapter()
    study = await _ready(adapter)

    run = await adapter.run_study()
    assert run.data["meshed_with_defaults"] is True and run.data["study"] == "S"
    again = await adapter.run_study("S")
    assert again.data["meshed_with_defaults"] is False

    results = (await adapter.get_study_results()).data
    assert results["displacement_mm"]["max_resultant"] == {
        "value": 0.0047498,
        "node": 4,
    }
    assert results["von_mises_mpa"]["max"]["value"] == 14.1954
    assert results["factor_of_safety"] == {"min": 15.5398, "criterion": "automatic"}
    assert results["reaction_force_n"] == {"x": -10.0, "y": -10.0, "z": -10.0}
    assert results["mesh"] == {
        "adaptive": "none",
        "node_count": 11769,
        "element_count": 7294,
    }

    def no_reactions(*_a: Any) -> Any:
        raise AssertionError("reactions were read")

    study.Results.GetReactionForcesAndMoments = no_reactions
    skipped = (await adapter.get_study_results(reactions=False)).data
    assert skipped["reaction_force_n"] is None
    assert skipped["von_mises_mpa"]["max"]["value"] == 14.1954

    study.Results = _Results(fos=False)
    assert (await adapter.get_study_results()).data["factor_of_safety"]["min"] is None


@pytest.mark.asyncio
async def test_run_and_results_errors() -> None:
    adapter = _Adapter()
    await adapter.create_study("S")
    incomplete = await adapter.run_study()
    assert "needs a material" in (incomplete.error or "")
    assert "a fixture (add_fixture)" in (incomplete.error or "")
    no_results = await adapter.get_study_results()
    assert "call run_study first" in (no_results.error or "")

    study = adapter.swApp.manager.studies[0]
    study.Results = _Results(broken=True)
    assert "call run_study first" in ((await adapter.get_study_results()).error or "")

    adapter2 = _Adapter()
    study2 = await _ready(adapter2)
    study2.run_code = 22
    refused = await adapter2.run_study()
    assert (refused.error or "").startswith(sim.UNAVAILABLE_PREFIX)
    assert "AuthorizationFailed (22)" in (refused.error or "")
    study2.run_code = 24
    failed = await adapter2.run_study()
    assert "The solve failed: AnalysisFailed (24)" in (failed.error or "")
    study2.run_code = 19
    unset = await adapter2.run_study()
    assert "MaterialNotDefined (19)" in (unset.error or "")
    assert "call set_study_material" in (unset.error or "")


@pytest.mark.asyncio
async def test_studies_skip_missing_and_follow_the_active_index() -> None:
    adapter = _Adapter()
    await adapter.create_study("A")
    await adapter.create_study("B")  # now active (index 1)
    manager = adapter.swApp.manager
    real_get = manager.GetStudy
    manager.GetStudy = lambda i: None if i == 5 else real_get(i)  # type: ignore[method-assign]
    manager.studies.extend([_Study("pad")] * 4)  # index 5 comes back as nothing

    sess = sim.SimulationSession(adapter)
    # six studies (A, B and four pads); index 5 returns nothing and is skipped
    assert [i for i, _s in sess.studies()] == [0, 1, 2, 3, 4]
    assert sess.study(None).Name == "B"


@pytest.mark.asyncio
async def test_counts_skip_missing_items() -> None:
    adapter = _Adapter()
    study = await _ready(adapter)
    lbc = study.LoadsAndRestraintsManager
    lbc.items.extend([None] * 98)  # index 99 comes back as nothing
    lbc.items.append(_Force())
    fixtures, loads = sim.SimulationSession(adapter).counts(study)
    assert (fixtures, loads) == (1, 99 - 98 + 1)


# ---- SIM1 gaps: hinge/roller, remote load, H-adaptive, shells ----------------------


@pytest.mark.asyncio
async def test_hinge_and_roller_fixtures(monkeypatch: pytest.MonkeyPatch) -> None:
    def resolve(self: sim.SimulationSession, items: list[Any]) -> Any:
        kinds = {"pr1:cyl": "cylinder", "pr1:a": "plane"}
        return [_FACES[0]] * len(items), [
            {"face_id": i, "surface": kinds[i], "area_mm2": 1.0} for i in items
        ]

    monkeypatch.setattr(sim.SimulationSession, "resolve_faces", resolve)
    adapter = _Adapter()
    await adapter.create_study("S")
    lbc = adapter.swApp.manager.studies[0].LoadsAndRestraintsManager

    hinge = await adapter.add_fixture(["pr1:cyl", "pr1:cyl"], "hinge")
    roller = await adapter.add_fixture(["pr1:a"], "Roller")
    wrong = await adapter.add_fixture(["pr1:cyl", "pr1:a"], "hinge")
    flat = await adapter.add_fixture(["pr1:cyl"], "roller")

    assert (
        hinge.data["name"] == "Fixed-Hinge-1" and hinge.data["fixture_type"] == "hinge"
    )
    assert roller.data["name"] == "Roller-Slider-2"
    assert [args[0] for _name, args in lbc.calls] == [4, 3]  # swsRestraintType_e
    assert "hinge fixture needs cylinder faces" in (wrong.error or "")
    assert "roller fixture needs plane faces" in (flat.error or "")


@pytest.mark.asyncio
async def test_add_remote_load_follows_the_c049_sequence() -> None:
    adapter = _Adapter()
    await adapter.create_study("S")
    lbc = adapter.swApp.manager.studies[0].LoadsAndRestraintsManager

    result = await adapter.add_remote_load(
        ["pr1:b"], [10, 10, 10], [50, -50, 50], "distributed"
    )

    assert result.is_success, result.error
    assert result.data == {
        "study": "S",
        "name": "Remote Load-1",
        "force_n": [10.0, 10.0, 10.0],
        "location_mm": [50.0, -50.0, 50.0],
        "connection": "distributed",
        "coordinate_system": "global",
        "faces": [{"face_id": "pr1:b", "surface": "plane", "area_mm2": 100.0}],
    }
    name, args = lbc.calls[0]
    assert name == "AddRemoteLoad"
    assert args[:6] == (0, _FACES[1:], 0, 50.0, -50.0, 50.0)  # direct load, mm
    load = lbc.items[0]
    assert load.ConnectionType == 1 and load.ForceUnit == 0 and load.LocationUnit == 0
    assert [e[0] for e in load.edits] == [
        "RemoteLoadBeginEdit",
        "SetReferenceCoordinateSystem2",
        "SetLocationValues",
        "SetForceOrTranslationValues2",
        "RemoteLoadEndEdit",
    ]
    edits = dict(load.edits)
    assert edits["SetReferenceCoordinateSystem2"] == (True, None)  # global
    assert edits["SetLocationValues"] == (50.0, -50.0, 50.0)
    assert edits["SetForceOrTranslationValues2"] == (
        True, True, 10.0, True, 10.0, True, 10.0,
    )  # fmt: skip
    rigid = await adapter.add_remote_load(["pr1:b"], [0, 0, -5], [0, 0, 0], "rigid")
    assert rigid.data["name"] == "Remote Load-2" and lbc.items[1].ConnectionType == 0
    fixtures, loads = sim.SimulationSession(adapter).counts(
        adapter.swApp.manager.studies[0]
    )
    assert (fixtures, loads) == (0, 2)  # a remote load counts as a load


@pytest.mark.asyncio
async def test_add_remote_load_errors() -> None:
    adapter = _Adapter()
    bad = await adapter.add_remote_load(["pr1:a"], [0, 0, 0], [0, 0, 0], "rigid")
    assert "must not be zero" in (bad.error or "")
    assert "call create_study first" in (
        (await adapter.add_remote_load(["pr1:a"], [1, 0, 0], [0, 0, 0], "rigid")).error
        or ""
    )
    await adapter.create_study("S")
    lbc = adapter.swApp.manager.studies[0].LoadsAndRestraintsManager
    lbc.err = 4
    refused = await adapter.add_remote_load(["pr1:a"], [1, 0, 0], [0, 0, 0], "rigid")
    assert "did not add the remote load (error 4)" in (refused.error or "")
    lbc.err, lbc.remote_end = 0, 16
    ended = await adapter.add_remote_load(["pr1:a"], [1, 0, 0], [0, 0, 0], "rigid")
    assert "refused the remote load settings (error 16)" in (ended.error or "")
    gone = await adapter.add_remote_load(["pr1:gone"], [1, 0, 0], [0, 0, 0], "rigid")
    assert "no longer exists" in (gone.error or "")


@pytest.mark.asyncio
async def test_h_adaptive_study_meshes_standard_and_reports_the_final_mesh() -> None:
    adapter = _Adapter()

    created = await adapter.create_study("S", adaptive="h")

    assert created.data["adaptive"] == {
        "method": "h",
        "target_accuracy": 2,
        "accuracy_bias": 0.5,
        "max_loops": 3,
    }
    study = await _ready_existing(adapter)
    assert study.StaticStudyOptions.AdaptiveMethodType == 1  # survived re-creation
    run = await adapter.run_study()
    assert run.data["adaptive"] == "h" and study.Mesh.MesherType == 0  # standard
    results = (await adapter.get_study_results()).data
    assert results["mesh"] == {
        "adaptive": "h",
        "node_count": 39807,
        "element_count": 23084,
    }
    listed = (await adapter.list_studies()).data["studies"][0]
    assert listed["adaptive"] == "h" and listed["body_treatment"] == "solid"

    meshed = await adapter.create_study_mesh()
    assert meshed.data["mesher"] == "standard"
    refused = await adapter.create_study_mesh(mesher="curvature")
    assert "H-adaptive, which needs the standard mesher" in (refused.error or "")


async def _ready_existing(adapter: _Adapter) -> _Study:
    assert (await adapter.set_study_material("Plain Carbon Steel")).is_success
    assert (await adapter.add_fixture(["pr1:a"])).is_success
    assert (await adapter.add_load(["pr1:b"], "force", 1000)).is_success
    return adapter.swApp.manager.studies[0]


@pytest.mark.asyncio
async def test_mesher_choice_and_adaptive_errors() -> None:
    adapter = _Adapter()
    assert "adaptive" in ((await adapter.create_study("S", adaptive="p")).error or "")
    await adapter.create_study("S")
    study = adapter.swApp.manager.studies[0]
    assert (await adapter.create_study_mesh(mesher="curvature")).data[
        "mesher"
    ] == "curvature"
    assert study.Mesh.MesherType == 1
    assert "mesher" in ((await adapter.create_study_mesh(mesher="tet")).error or "")

    study.StaticStudyOptions.ignore = True  # SOLIDWORKS keeps the old method
    adapter.swApp.manager.studies.clear()
    adapter.swApp.manager.ActiveStudy = -1
    real = adapter.swApp.manager.CreateNewStudy3

    def create(*args: Any) -> Any:
        made = real(*args)
        made.StaticStudyOptions.ignore = True
        return made

    adapter.swApp.manager.CreateNewStudy3 = create  # type: ignore[method-assign]
    stuck = await adapter.create_study("T", adaptive="h")
    assert "did not set the 'h' adaptive method" in (stuck.error or "")


@pytest.mark.asyncio
async def test_sheet_metal_studies_report_a_shell() -> None:
    adapter = _Adapter()
    real = adapter.swApp.manager.CreateNewStudy3

    def create(name: str, kind: int, mesh: int, err: Any) -> Any:
        made = real(name, kind, mesh, err)
        made.ShellManager.ShellCount = 1  # sheet metal: always a shell
        return made

    adapter.swApp.manager.CreateNewStudy3 = create  # type: ignore[method-assign]

    created = await adapter.create_study("S")

    assert (
        created.data["body_treatment"] == "shell" and created.data["shell_count"] == 1
    )
    listed = (await adapter.list_studies()).data["studies"][0]
    assert listed["body_treatment"] == "shell"
    study = adapter.swApp.manager.studies[0]
    study.ShellManager = None  # unreadable
    assert (await adapter.list_studies()).data["studies"][0]["body_treatment"] is None
    study.StaticStudyOptions = SimpleNamespace(AdaptiveMethodType=7)
    assert (await adapter.list_studies()).data["studies"][0]["adaptive"] is None


# ---- create_solid_copy -------------------------------------------------------------


class _Ext:
    def __init__(self, doc: _Doc) -> None:
        self.doc = doc

    def SaveAs(self, path: str, *args: Any) -> bool:  # noqa: N802
        self.doc.saved.append(path)
        return self.doc.save_ok


class _Doc(_Model):
    def __init__(self, path: str, volume_m3: float, material: str = "") -> None:
        super().__init__()
        self.path = path
        self.volume = volume_m3
        self.material = material
        self.saved: list[str] = []
        self.save_ok = True
        self.Extension = _Ext(self)

    def GetPathName(self) -> str:  # noqa: N802
        return self.path

    def GetMassProperties(self) -> list[float]:  # noqa: N802
        return [0.0, 0.0, 0.0, self.volume, 0.0]

    def GetMaterialPropertyName2(self, config: str, database: Any) -> Any:  # noqa: N802
        return (self.material, "SOLIDWORKS DIN Materials") if self.material else ""


class _ImportApp(_App):
    def __init__(self, copy: _Doc | None) -> None:
        super().__init__()
        self.copy = copy
        self.loaded_files: list[tuple[str, str, Any]] = []

    def GetImportFileData(self, path: str) -> Any:  # noqa: N802
        return None

    def LoadFile4(self, path: str, options: str, data: Any, err: Any) -> Any:  # noqa: N802
        self.loaded_files.append((path, options, data))
        err.value = 0 if self.copy else 3
        return self.copy


@pytest.mark.asyncio
async def test_create_solid_copy_round_trips_through_parasolid(tmp_path) -> None:  # noqa: ANN001
    source = _Doc(str(tmp_path / "SheetMetal1.SLDPRT"), 1.2e-5, "3.0205 (EN-AW 1200)")
    copy = _Doc("", 1.2e-5)
    app = _ImportApp(copy)
    adapter = _Adapter(app, model=source)

    result = await adapter.create_solid_copy()

    assert result.is_success, result.error
    out = str(tmp_path / "SheetMetal1_solid.sldprt")
    xt = str(tmp_path / "SheetMetal1_solid.x_t")
    assert result.data == {
        "path": out,
        "parasolid_path": xt,
        "material": "3.0205 (EN-AW 1200)",
        "volume_mm3": {"original": 12000.0, "copy": 12000.0},
    }
    assert source.saved == [xt] and copy.saved == [out]
    assert app.loaded_files == [(xt, "r", None)]  # null import data
    assert copy.set_calls == [("", "SOLIDWORKS DIN Materials", "3.0205 (EN-AW 1200)")]
    assert adapter.currentModel is copy


@pytest.mark.asyncio
async def test_create_solid_copy_failures(tmp_path) -> None:  # noqa: ANN001
    def source() -> _Doc:
        return _Doc(str(tmp_path / "p.sldprt"), 1e-6)

    unsaved = await _Adapter(_ImportApp(None), model=_Doc("", 1e-6)).create_solid_copy()
    assert "never been saved" in (unsaved.error or "")

    export = source()
    export.save_ok = False
    failed = await _Adapter(_ImportApp(None), model=export).create_solid_copy()
    assert "did not export" in (failed.error or "")

    no_import = await _Adapter(_ImportApp(None), model=source()).create_solid_copy()
    assert (
        "did not import" in (no_import.error or "") and "(error 3)" in no_import.error
    )

    bad_save = _Doc("", 1e-6)
    bad_save.save_ok = False
    unsaved_copy = await _Adapter(
        _ImportApp(bad_save), model=source()
    ).create_solid_copy()
    assert "did not save the solid copy" in (unsaved_copy.error or "")

    shrunk = await _Adapter(
        _ImportApp(_Doc("", 0.5e-6)), model=source()
    ).create_solid_copy(str(tmp_path / "c.sldprt"))
    assert "volume (500.0 mm3) differs" in (shrunk.error or "")

    plain = await _Adapter(
        _ImportApp(_Doc("", 1e-6)), model=source()
    ).create_solid_copy()
    assert plain.data["material"] is None  # nothing to re-apply

    assembly = await _Adapter(model=_Model(doc_type=2)).create_solid_copy()
    assert "requires an active part document" in (assembly.error or "")


def test_volume_reads_index_three() -> None:
    assert sim._volume_mm3([0, 0, 0, 2e-6]) == 2000.0
    assert sim._volume_mm3(None) is None
    assert sim._volume_mm3([1, 2]) is None


# ---- the real face resolution ----------------------------------------------------


def test_resolve_faces_ids_points_and_misses(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.undo()  # use the real resolve_faces (and re-patch the rest)
    monkeypatch.setattr(sim, "_variant", lambda kind, value: value)
    face_a, face_b = object(), object()

    class _Inspector:
        def __init__(self, adapter: Any) -> None: ...

        def resolve(self, face_id: str) -> Any:
            if face_id == "pr1:gone":
                raise LookupError("That face no longer exists in the active part.")
            return face_a

        def summary(self, face: Any) -> dict[str, Any]:
            return {"face_id": "pr1:x", "surface": "plane", "area_mm2": 1.0}

    class _Selector:
        calls = 0

        def __init__(self, adapter: Any) -> None: ...

        def faces(self) -> list[Any]:
            _Selector.calls += 1
            return ["listed"]

        def face_at_point(self, faces: list[Any], point: list[float]) -> Any:
            if point == [9.0, 9.0, 9.0]:
                raise LookupError("No face found")
            return SimpleNamespace(handle=face_b)

    monkeypatch.setattr(support, "FaceInspector", _Inspector)
    monkeypatch.setattr(fs, "FaceEdgeSelector", _Selector)
    sess = sim.SimulationSession(_Adapter())

    handles, summaries = sess.resolve_faces(["pr1:a", [1.0, 2.0, 3.0], [4.0, 5.0, 6.0]])
    assert handles == [face_a, face_b, face_b] and len(summaries) == 3
    assert _Selector.calls == 1  # the faces are listed once for all points
    with pytest.raises(LookupError, match="is not a face of the active part"):
        sess.resolve_faces([[9.0, 9.0, 9.0]])
    with pytest.raises(LookupError, match="no longer exists"):
        sess.resolve_faces(["pr1:gone"])


def test_variant_builds_pywin32_variants() -> None:
    pytest.importorskip("pythoncom")
    import importlib

    real = importlib.reload(sim)
    try:
        assert real._out_int().value == -1
        assert real._out_double().value == 0.0
        assert list(real._variant("doubles", [1.0]).value) == [1.0]
        assert real._code(real._out_int()) == -1
        assert real._code(5) == 5
    finally:
        importlib.reload(sim)


# ---- symmetry fixtures and torques (add-simulation-setup-controls) ----------------


def _cylinders(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Faces ``pr1:cyl`` (a cylinder on +x) and ``pr1:a`` (a plane)."""
    described: list[str] = []

    def resolve(self: sim.SimulationSession, items: list[Any]) -> Any:
        kinds = {"pr1:cyl": "cylinder", "pr1:a": "plane"}
        return [_FACES[0]] * len(items), [
            {"face_id": i, "surface": kinds[i], "area_mm2": 1.0} for i in items
        ]

    class _Inspector:
        def __init__(self, adapter: Any) -> None:
            pass

        def describe_one(self, face_id: str) -> dict[str, Any]:
            described.append(face_id)
            return {
                "face_id": face_id,
                "surface": "cylinder" if face_id == "pr1:cyl" else "plane",
                "axis_point_mm": [200.0, 0.0, 0.0],
                "axis": [-1.0, 0.0, 0.0],
            }

    monkeypatch.setattr(sim.SimulationSession, "resolve_faces", resolve)
    monkeypatch.setattr(support, "FaceInspector", _Inspector)
    return described


@pytest.mark.asyncio
async def test_symmetry_fixture_reads_its_name_back(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _cylinders(monkeypatch)
    adapter = _Adapter()
    await adapter.create_study("S")
    lbc = adapter.swApp.manager.studies[0].LoadsAndRestraintsManager
    named = _Restraint()
    named.Name = "Symmetry-7"  # type: ignore[attr-defined]
    lbc.AddRestraint = lambda *args: lbc._add("AddRestraint", named, args)  # type: ignore[method-assign]

    done = await adapter.add_fixture(["pr1:a"], "Symmetry")
    curved = await adapter.add_fixture(["pr1:cyl"], "symmetry")

    assert done.data["fixture_type"] == "symmetry"
    assert done.data["name"] == "Symmetry-7"  # SOLIDWORKS' name, not a count
    assert [args[0] for _name, args in lbc.calls] == [2]
    assert "symmetry fixture needs plane faces" in (curved.error or "")


@pytest.mark.asyncio
async def test_torque_about_a_new_axis_through_the_cylinder(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    described = _cylinders(monkeypatch)
    axis = SimpleNamespace(Name="Axis1")
    made: list[Any] = []

    def through(sess: Any, model: Any, face: Any) -> Any:
        made.append(face)
        return axis, "Axis1"

    monkeypatch.setattr(sim, "axis_through_face", through)
    adapter = _Adapter()
    await adapter.create_study("S")
    lbc = adapter.swApp.manager.studies[0].LoadsAndRestraintsManager

    result = await adapter.add_load(["pr1:cyl", "pr1:cyl"], "Torque", 100, reverse=True)

    data = result.data
    assert data["units"] == "N·m" and data["name"] == "Torque-1"
    assert data["axis"] == {
        "name": "Axis1",
        "created": True,
        "axis_point_mm": [200.0, 0.0, 0.0],
        "axis_direction": [-1.0, 0.0, 0.0],
        "sense": "right-hand about axis_direction (reversed)",
    }
    assert described == ["pr1:cyl", "pr1:cyl"] and made == [_FACES[0]]
    ((_name, args),) = lbc.calls
    assert args[0] == 2 and args[2] == 2  # swsForceTypeTorque, RefDirType
    assert args[13] == -100.0 and args[18] is axis  # TorqueNFVal, RefGeom


@pytest.mark.asyncio
async def test_torque_about_a_named_axis(monkeypatch: pytest.MonkeyPatch) -> None:
    _cylinders(monkeypatch)
    axis = SimpleNamespace(Name="Axis3")
    looked: list[str] = []

    def named(sess: Any, model: Any, name: str) -> Any:
        looked.append(name)
        return axis, None

    monkeypatch.setattr(sim, "named_axis", named)
    monkeypatch.setattr(sim, "is_assembly", lambda adapter: True)
    adapter = _Adapter()
    await adapter.create_study("S")
    lbc = adapter.swApp.manager.studies[0].LoadsAndRestraintsManager

    result = await adapter.add_load(["pr1:a"], "torque", 5, axis=" Axis3 ")

    assert looked == ["Axis3"]
    assert result.data["axis"]["name"] == "Axis3"
    assert result.data["axis"]["created"] is False
    assert lbc.calls[0][1][18] is axis


@pytest.mark.asyncio
async def test_torque_refusals(monkeypatch: pytest.MonkeyPatch) -> None:
    _cylinders(monkeypatch)
    adapter = _Adapter()
    await adapter.create_study("S")
    lbc = adapter.swApp.manager.studies[0].LoadsAndRestraintsManager

    flat = await adapter.add_load(["pr1:a"], "torque", 5)
    aimed = await adapter.add_load(["pr1:cyl"], "torque", 5, "Top Plane")
    stray = await adapter.add_load(["pr1:cyl"], "force", 5, axis="Axis1")
    monkeypatch.setattr(sim, "is_assembly", lambda adapter: True)
    assembly = await adapter.add_load(["pr1:cyl"], "torque", 5)

    assert "torque needs cylindrical faces or axis" in (flat.error or "")
    assert "takes no direction" in (aimed.error or "")
    assert "axis applies to a torque" in (stray.error or "")
    assert "On an assembly a torque needs axis" in (assembly.error or "")
    assert lbc.calls == []


@pytest.mark.asyncio
async def test_mesh_study_lists_the_mesh_controls() -> None:
    adapter = _Adapter()
    await adapter.create_study("S")
    mesh = adapter.swApp.manager.studies[0].Mesh
    mesh.MeshControlCount = 1
    mesh.GetMeshControlAt = lambda i: SimpleNamespace(  # type: ignore[attr-defined]
        Name="Control-1", ElementSize=0.5, Ratio=1.5, EntityCount=1
    )

    meshed = await adapter.create_study_mesh()

    assert meshed.data["mesh_controls"] == [
        {"name": "Control-1", "element_size_mm": 0.5, "ratio": 1.5, "entity_count": 1}
    ]


@pytest.mark.asyncio
async def test_assembly_results_add_component_stress(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from solidworks_mcp.adapters.solidworks import simulation_probe

    adapter = _Adapter()
    await _ready(adapter)
    await adapter.run_study()
    rows = [
        {"component": "bar-1", "von_mises_max_mpa": None, "displacement_max_mm": None}
    ]
    monkeypatch.setattr(sim, "is_assembly", lambda adapter: True)
    monkeypatch.setattr(
        simulation_probe, "read_component_stress", lambda sess, adapter, results: rows
    )

    results = (await adapter.get_study_results()).data

    assert results["component_stress"] == rows


@pytest.mark.asyncio
async def test_run_study_meshes_again_when_the_part_changed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A mesh SOLIDWORKS still calls current is remade for a changed part.

    Live: after set_dimension the study's MeshState read "current" and the
    solve returned the thicker design's stress for the thinner one.
    """

    shape = {"volume_mm3": 1000.0}
    monkeypatch.setattr(support, "snapshot", lambda adapter: dict(shape))
    adapter = _Adapter()
    await _ready(adapter)

    first = await adapter.run_study()
    assert first.data["meshed_with_defaults"] is True
    assert first.data["remeshed_for_new_geometry"] is False
    same = await adapter.run_study()
    assert same.data["meshed_with_defaults"] is False

    shape["volume_mm3"] = 600.0  # set_dimension thinned the part
    changed = await adapter.run_study()
    assert changed.data["remeshed_for_new_geometry"] is True
    assert changed.data["meshed_with_defaults"] is True
    settled = await adapter.run_study()
    assert settled.data["remeshed_for_new_geometry"] is False

    def unreadable(adapter: Any) -> dict[str, Any]:
        raise RuntimeError("an assembly has no part bodies")

    monkeypatch.setattr(support, "snapshot", unreadable)
    unknown = await adapter.run_study()
    assert unknown.data["remeshed_for_new_geometry"] is False


@pytest.mark.asyncio
async def test_a_changed_part_is_meshed_again_with_the_settings_it_had(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Live: a 2 mm draft mesh came back as the default one after set_dimension."""

    shape = {"volume_mm3": 1000.0}
    monkeypatch.setattr(support, "snapshot", lambda adapter: dict(shape))
    adapter = _Adapter()
    study = await _ready(adapter)
    meshed = await adapter.create_study_mesh("draft", 2.0, mesher="curvature")
    assert meshed.is_success, meshed.error

    unchanged = await adapter.run_study()
    assert unchanged.data["meshed_with_defaults"] is False
    assert unchanged.data["mesh_settings_kept"] is False
    assert len(study.mesh_calls) == 1

    shape["volume_mm3"] = 600.0
    study.Mesh.Quality, study.Mesh.MesherType = 1, 2  # as if reset meanwhile
    changed = await adapter.run_study()

    assert changed.data["remeshed_for_new_geometry"] is True
    assert changed.data["mesh_settings_kept"] is True
    assert changed.data["meshed_with_defaults"] is False
    assert study.mesh_calls[-1][1:] == (2.0, 2.0 * 0.05)
    assert (study.Mesh.Quality, study.Mesh.MesherType) == (0, 1)

    study.Mesh.MeshState = 0  # SOLIDWORKS dropped the mesh itself
    again = await adapter.run_study()
    assert again.data["mesh_settings_kept"] is True
    assert again.data["remeshed_for_new_geometry"] is False
    assert study.mesh_calls[-1][1] == 2.0
