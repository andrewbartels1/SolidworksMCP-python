"""Symmetry and torque helpers (``simulation_setup``), pure and over fake COM.

The fakes follow the 2026-12-03 probe (the author's pitfall #57): a reference
axis through a cylinder is ``Select4`` on the face, then ``InsertAxis2(True)``;
the new axis is ``FeatureByPositionReverse(0)``.

From Anoymoboy's SolidworksMCP-python (MIT), with thanks:
https://github.com/Anoymoboy/SolidworksMCP-python,
``tests/solidworks_mcp/adapters/solidworks/test_simulation_setup.py`` @ 1671cee5.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from solidworks_mcp.adapters.solidworks import features
from solidworks_mcp.adapters.solidworks import simulation_setup as setup

# ---- pure helpers ------------------------------------------------------------------


def _cyl(face_id: str, point: list[float], axis: list[float]) -> dict[str, Any]:
    return {
        "face_id": face_id,
        "surface": "cylinder",
        "axis_point_mm": point,
        "axis": axis,
    }


def test_axis_name_and_request_checks() -> None:
    assert setup.normalize_axis_name(None) is None
    assert setup.normalize_axis_name(" Axis1 ") == "Axis1"
    for bad in ("  ", 3):
        with pytest.raises(ValueError, match="reference axis's name"):
            setup.normalize_axis_name(bad)
    setup.check_torque_request("force", False, None)
    setup.check_torque_request("torque", False, "Axis1")
    with pytest.raises(ValueError, match="a force does not take it"):
        setup.check_torque_request("force", False, "Axis1")
    with pytest.raises(ValueError, match="per_length applies to a force"):
        setup.check_torque_request("torque", True, None)


def test_torque_axis_of_coaxial_cylinders() -> None:
    faces = [
        _cyl("a", [200.0, 0.0, 0.0], [-1.0, 0.0, 0.0]),
        _cyl("b", [50.0, 0.0, 0.0], [2.0, 0.0, 0.0]),  # same line, either sense
    ]
    assert setup.torque_axis(faces) == {
        "axis_point_mm": [200.0, 0.0, 0.0],
        "axis_direction": [-1.0, 0.0, 0.0],
    }


@pytest.mark.parametrize(
    ("faces", "message"),
    [
        ([{"face_id": "p", "surface": "plane"}], "needs cylindrical faces or axis"),
        (
            [{"face_id": "c", "surface": "cylinder", "axis": None}],
            "axis of cylinder 'c' could not be read",
        ),
        (
            [
                _cyl("a", [0.0, 0.0, 0.0], [1.0, 0.0, 0.0]),
                _cyl("b", [0.0, 0.0, 0.0], [0.0, 1.0, 0.0]),
            ],
            "not coaxial",
        ),
        (
            [
                _cyl("a", [0.0, 0.0, 0.0], [1.0, 0.0, 0.0]),
                _cyl("b", [0.0, 5.0, 0.0], [1.0, 0.0, 0.0]),
            ],
            "'b' does not share the axis of 'a'",
        ),
        ([], "at least one face"),
        ([_cyl("z", [0.0, 0.0, 0.0], [0.0, 0.0, 0.0])], "direction is zero"),
    ],
)
def test_torque_axis_refusals(faces: list[dict[str, Any]], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        setup.torque_axis(faces)


def test_reference_axis_geometry() -> None:
    got = setup.reference_axis_geometry([0.0, 0.0, 0.0, 0.0, 0.0, 0.2])
    assert got == {"axis_point_mm": [0.0, 0.0, 0.0], "axis_direction": [0.0, 0.0, 1.0]}
    assert setup.reference_axis_geometry(None) is None
    assert setup.reference_axis_geometry(["x"]) is None
    assert setup.reference_axis_geometry([0.0] * 3) is None
    assert setup.reference_axis_geometry([0.1] * 6) is None  # zero length


def test_torque_payload() -> None:
    plain = setup.torque_payload(
        {"reverse": False}, "Axis1", True, {"axis_point_mm": [1]}
    )
    assert plain["axis"] == {
        "name": "Axis1",
        "created": True,
        "axis_point_mm": [1],
        "axis_direction": None,
        "sense": "right-hand about axis_direction",
    }
    turned = setup.torque_payload({"reverse": True}, "A", False, None)
    assert turned["axis"]["sense"].endswith("(reversed)")
    assert turned["axis"]["axis_point_mm"] is None


# ---- COM side ------------------------------------------------------------------------


class _Sess:
    def __init__(self) -> None:
        self._adapter = SimpleNamespace()

    def flag(self, obj: Any, *names: str) -> Any:
        return obj

    def _try(self, fn: Any, default: Any = None) -> Any:
        try:
            return fn()
        except Exception:  # noqa: BLE001 - mirror the adapter's _attempt
            return default


class _Face:
    def __init__(self, ok: bool = True) -> None:
        self.ok = ok
        self.selected: list[tuple[bool, Any]] = []

    def Select4(self, append: bool, data: Any) -> bool:  # noqa: N802
        self.selected.append((append, data))
        return self.ok


class _Doc:
    def __init__(self, newest: Any = "axis") -> None:
        self.calls: list[str] = []
        self.SelectionManager = SimpleNamespace(CreateSelectData=lambda: "data")
        self.newest = SimpleNamespace(Name="Axis1") if newest == "axis" else newest
        self.features: dict[str, Any] = {}

    def ClearSelection2(self, all_: bool) -> None:  # noqa: N802
        self.calls.append("clear")

    def InsertAxis2(self, auto: bool) -> bool:  # noqa: N802
        self.calls.append("insert")
        return True

    def FeatureByPositionReverse(self, i: int) -> Any:  # noqa: N802
        return self.newest

    def FeatureByName(self, name: str) -> Any:  # noqa: N802
        return self.features.get(name)


def _counts(monkeypatch: pytest.MonkeyPatch, *values: int | None) -> None:
    seq = iter(values)
    monkeypatch.setattr(features, "_feature_count", lambda adapter: next(seq))


def test_axis_through_face(monkeypatch: pytest.MonkeyPatch) -> None:
    _counts(monkeypatch, 19, 20)
    doc, face = _Doc(), _Face()

    feature, name = setup.axis_through_face(_Sess(), doc, face)

    assert name == "Axis1" and feature is doc.newest
    assert face.selected == [(False, "data")]
    assert doc.calls == ["clear", "insert", "clear"]


def test_axis_through_face_failures(monkeypatch: pytest.MonkeyPatch) -> None:
    _counts(monkeypatch, 19)
    with pytest.raises(RuntimeError, match="could not be selected"):
        setup.axis_through_face(_Sess(), _Doc(), _Face(ok=False))
    for counts in ((19, 19), (None, 20)):
        _counts(monkeypatch, *counts)
        with pytest.raises(RuntimeError, match="did not create a reference axis"):
            setup.axis_through_face(_Sess(), _Doc(), _Face())
    for newest in (None, SimpleNamespace(Name="")):
        _counts(monkeypatch, 1, 2)
        with pytest.raises(RuntimeError, match="could not be read back"):
            setup.axis_through_face(_Sess(), _Doc(newest), _Face())


def _axis_feature(kind: str, params: Any) -> Any:
    spec = SimpleNamespace(GetRefAxisParams=lambda: params)
    return SimpleNamespace(
        GetTypeName2=lambda: kind, GetSpecificFeature2=lambda: spec, Name="A"
    )


def test_named_axis() -> None:
    doc = _Doc()
    doc.features = {
        "Axis1": _axis_feature("RefAxis", [0.0, 0.0, 0.0, 0.1, 0.0, 0.0]),
        "Plane1": _axis_feature("RefPlane", None),
        "Odd": SimpleNamespace(),  # nothing readable: taken as found
    }

    feature, geometry = setup.named_axis(_Sess(), doc, "Axis1")
    assert feature is doc.features["Axis1"]
    assert geometry == {
        "axis_point_mm": [0.0, 0.0, 0.0],
        "axis_direction": [1.0, 0.0, 0.0],
    }
    assert setup.named_axis(_Sess(), doc, "Odd") == (doc.features["Odd"], None)
    for name in ("Plane1", "Nope"):
        with pytest.raises(LookupError, match=f"No reference axis named '{name}'"):
            setup.named_axis(_Sess(), doc, name)


# ---- listing and removing study items ------------------------------------------------


def test_classify_items() -> None:
    assert setup.classify_item(2, 2, None) == ("fixture", "symmetry")
    assert setup.classify_item(2, 7, None) == ("fixture", "restraint 7")
    assert setup.classify_item(2, None, None) == ("fixture", "fixture")
    assert setup.classify_item(3, None, 2) == ("load", "torque")
    assert setup.classify_item(3, None, 0) == ("load", "force")
    assert setup.classify_item(3, None, 9) == ("load", "force 9")
    assert setup.classify_item(3, None, None) == ("load", "force")
    assert setup.classify_item(1, None, None) == ("load", "pressure")
    assert setup.classify_item(11, None, None) == ("load", "remote")
    assert setup.classify_item(34, None, None) == ("connector", "pin")
    assert setup.classify_item(99, None, None) == ("other", "type 99")
    assert setup.classify_item(None, None, None) == ("other", "type None")


def test_items_counts_and_lookup() -> None:
    item = setup.setup_item("Fixed-1", "fixture", "fixed", "1", 0)
    assert item == {
        "name": "Fixed-1",
        "kind": "fixture",
        "type": "fixed",
        "entity_count": 1,
        "suppressed": False,
    }
    assert (
        setup.setup_item("C", "mesh_control", "mesh_control", None, None)["suppressed"]
        is None
    )
    assert setup.setup_item("F", "load", "force", 1, 1)["suppressed"] is True
    items = [item, setup.setup_item("Force-1", "load", "force", 1, 0)]
    assert setup.kind_counts(items) == {
        "fixture": 1,
        "load": 1,
        "contact_set": 0,
        "connector": 0,
        "mesh_control": 0,
    }
    assert setup.kind_counts([{"kind": "other"}])["other"] == 1
    assert setup.find_item(items, "Force-1", "S") is items[1]
    assert setup.find_item(items, "force-1", "S") is items[1]
    with pytest.raises(LookupError, match=r"items: Fixed-1, Force-1\); nothing"):
        setup.find_item(items, "Force-9", "S")
    with pytest.raises(LookupError, match="items: none"):
        setup.find_item([], "X", "S")
    assert setup.validate_item_name(" Force-1 ") == "Force-1"
    for bad in ("", "  ", None, 3):
        with pytest.raises(ValueError, match="study item's name"):
            setup.validate_item_name(bad)
    assert setup.public([{"name": "A", "_owner": "lbc"}]) == [{"name": "A"}]


class _Item(SimpleNamespace):
    pass


class _Lbc:
    def __init__(self, items: list[Any]) -> None:
        self.items = items
        self.deleted: list[str] = []
        self.obeys = True

    @property
    def Count(self) -> int:  # noqa: N802
        return len(self.items)

    def GetLoadsAndRestraints(self, i: int, err: Any) -> Any:  # noqa: N802
        return self.items[i]

    def DeleteLoadsAndRestraints(self, name: str) -> None:  # noqa: N802
        self.deleted.append(name)
        if self.obeys:
            self.items = [o for o in self.items if o is None or o.Name != name]


class _Contacts:
    def __init__(self, sets: list[Any]) -> None:
        self.sets = sets
        self.deleted: list[str] = []

    @property
    def ContactSetCount(self) -> int:  # noqa: N802
        return len(self.sets)

    def GetContactSetAt(self, i: int) -> Any:  # noqa: N802
        return self.sets[i]

    def DeleteContactSet(self, name: str) -> None:  # noqa: N802
        self.deleted.append(name)
        self.sets = [c for c in self.sets if c is None or c.ContactName != name]


class _MeshControls:
    def __init__(self, controls: list[Any]) -> None:
        self.controls = controls
        self.deleted: list[str] = []

    @property
    def MeshControlCount(self) -> int:  # noqa: N802
        return len(self.controls)

    def GetMeshControlAt(self, i: int) -> Any:  # noqa: N802
        return self.controls[i]

    def DeleteMeshControl(self, name: str) -> None:  # noqa: N802
        self.deleted.append(name)
        self.controls = [c for c in self.controls if c is None or c.Name != name]


def _study(contacts: bool = True, results: Any = None) -> Any:
    lbc = _Lbc(
        [
            _Item(Name="Fixed-1", Type=2, RestraintType=0, EntityCount=1, State=0),
            None,
            _Item(Name="Torque-1", Type=3, ForceType=2, EntityCount=2, State=1),
            _Item(Name="Pin Connector-1", Type=34, EntityCount=2, State=0),
        ]
    )
    sets = _Contacts(
        [
            _Item(
                ContactName="Local Interaction-1",
                ContactSetType=0,
                State=0,
                SourceEntityCount=1,
                TargetEntityCount=2,
            ),
            None,
            _Item(ContactName="Odd-1", ContactSetType=9, State=0),
        ]
    )
    mesh = _MeshControls([_Item(Name="Control-1", EntityCount=1), None])
    return SimpleNamespace(
        Name="S",
        LoadsAndRestraintsManager=lbc,
        ContactManager=sets if contacts else None,
        Mesh=mesh,
        Results=results,
    )


@pytest.fixture
def _plain_outs(monkeypatch: pytest.MonkeyPatch) -> None:
    from solidworks_mcp.adapters.solidworks import simulation as sim

    monkeypatch.setattr(sim, "_out_int", lambda: None)


@pytest.mark.usefixtures("_plain_outs")
def test_read_setup_lists_every_kind() -> None:
    items = setup.public(setup.read_setup(_Sess(), _study()))

    assert [(i["name"], i["kind"], i["type"]) for i in items] == [
        ("Fixed-1", "fixture", "fixed"),
        ("Torque-1", "load", "torque"),
        ("Pin Connector-1", "connector", "pin"),
        ("Local Interaction-1", "contact_set", "no_penetration"),
        ("Odd-1", "contact_set", "contact"),
        ("Control-1", "mesh_control", "mesh_control"),
    ]
    assert items[1]["suppressed"] is True and items[3]["entity_count"] == 3
    assert items[4]["entity_count"] == 0
    part = setup.public(setup.read_setup(_Sess(), _study(contacts=False)))
    assert [i["kind"] for i in part] == ["fixture", "load", "connector", "mesh_control"]


@pytest.mark.usefixtures("_plain_outs")
def test_delete_item_uses_each_managers_call() -> None:
    study = _study()
    for item in setup.read_setup(_Sess(), study):
        setup.delete_item(_Sess(), study, item)
    assert study.LoadsAndRestraintsManager.deleted == [
        "Fixed-1",
        "Torque-1",
        "Pin Connector-1",
    ]
    assert study.ContactManager.deleted == ["Local Interaction-1", "Odd-1"]
    assert study.Mesh.deleted == ["Control-1"]


class _SetupAdapter(setup.SolidWorksSimulationSetupMixin):
    def __init__(self, study: Any) -> None:
        self.currentModel = object()
        self.target = study

    def _sim(self, operation: str, fn: Any) -> Any:
        from solidworks_mcp.adapters.base import AdapterResult, AdapterResultStatus

        sess = _Sess()
        sess.study = lambda name: (  # type: ignore[attr-defined]
            self.target
            if name in (None, "S")
            else (_ for _ in ()).throw(LookupError(f"No study named {name!r}"))
        )
        try:
            return AdapterResult(status=AdapterResultStatus.SUCCESS, data=fn(sess))
        except Exception as exc:  # noqa: BLE001 - mirror the adapter
            return AdapterResult(
                status=AdapterResultStatus.ERROR, error=f"Error in {operation}: {exc}"
            )


@pytest.fixture
def _doc_ok(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    from solidworks_mcp.adapters.base import AdapterResult, AdapterResultStatus
    from solidworks_mcp.adapters.solidworks import simulation_assembly as asm

    refused: list[str] = []

    def problem(adapter: Any, operation: str) -> Any:
        if refused:
            return AdapterResult(
                status=AdapterResultStatus.ERROR, error="No active model"
            )
        return None

    monkeypatch.setattr(asm, "study_doc_problem", problem)
    return refused


@pytest.mark.asyncio
@pytest.mark.usefixtures("_plain_outs")
async def test_list_and_remove_through_the_mixin(_doc_ok: list[str]) -> None:
    adapter = _SetupAdapter(_study(results=object()))

    listed = await adapter.list_study_setup()
    removed = await adapter.delete_study_item("torque-1")
    contact = await adapter.delete_study_item("Local Interaction-1", "S")

    assert listed.data["counts"]["contact_set"] == 2
    assert listed.data["study"] == "S"
    assert removed.data == {
        "study": "S",
        "removed": {"name": "Torque-1", "kind": "load", "type": "torque"},
        "counts": {
            "fixture": 1,
            "load": 0,
            "contact_set": 2,
            "connector": 1,
            "mesh_control": 1,
        },
        "results_stale": True,
    }
    assert contact.data["counts"]["contact_set"] == 1


@pytest.mark.asyncio
@pytest.mark.usefixtures("_plain_outs")
async def test_remove_refusals(_doc_ok: list[str]) -> None:
    study = _study()
    adapter = _SetupAdapter(study)

    unknown = await adapter.delete_study_item("Force-9")
    blank = await adapter.delete_study_item(" ")
    study.LoadsAndRestraintsManager.obeys = False
    stuck = await adapter.delete_study_item("Fixed-1")
    fresh = _SetupAdapter(_study())
    _doc_ok.append("refuse")
    no_doc = await fresh.list_study_setup()
    no_doc_remove = await fresh.delete_study_item("Fixed-1")

    assert "has no item named 'Force-9'" in (unknown.error or "")
    assert "Fixed-1, Torque-1" in (unknown.error or "")
    assert "study item's name" in (blank.error or "")
    assert "did not remove 'Fixed-1'" in (stuck.error or "")
    assert (
        no_doc.error == "No active model" and no_doc_remove.error == "No active model"
    )


# ---- mesh controls -----------------------------------------------------------------


def test_normalize_mesh_control() -> None:
    assert setup.normalize_mesh_control(["pr1:a"], None, 0.5, None) == (
        "faces",
        ["pr1:a"],
        0.5,
        1.5,
    )
    where, items, size, ratio = setup.normalize_mesh_control(
        None, [[1, 2, 3], {"component": "a-1", "point_mm": [0, 0, 1]}], 1, 2
    )
    assert (where, size, ratio) == ("edges", 1.0, 2.0)
    assert items[0] == [1.0, 2.0, 3.0] and items[1]["component"] == "a-1"
    for faces, edges, size, ratio, message in (
        (None, None, 1, None, "needs faces or edges"),
        (["a"], [[0, 0, 0]], 1, None, "needs faces or edges"),
        (["a"], None, 0, None, "element_size_mm must be a positive"),
        (["a"], None, True, None, "element_size_mm must be a positive"),
        (["a"], None, 1, 1.05, "ratio must be from 1.1 to 3.0"),
        (["a"], None, 1, -1, "ratio must be a positive"),
        (None, [], 1, None, "edges must be a non-empty list"),
        (None, [[0, 0]], 1, None, r"is not an \[x, y, z\] point"),
    ):
        with pytest.raises(ValueError, match=message):
            setup.normalize_mesh_control(faces, edges, size, ratio)


def test_control_size_and_entry() -> None:
    setup.check_control_size(0.5, 2.704)
    setup.check_control_size(9.0, None)
    with pytest.raises(ValueError, match=r"global element size \(2.704 mm\)"):
        setup.check_control_size(3.0, 2.704)
    assert setup.mesh_control_entry("Control-1", 0.5, 1.5, 1) == {
        "name": "Control-1",
        "element_size_mm": 0.5,
        "ratio": 1.5,
        "entity_count": 1,
    }
    assert setup.mesh_control_entry("C", None, "x", None)["element_size_mm"] is None


class _Edge:
    def __init__(self, closest: Any) -> None:
        self.closest = closest

    def GetClosestPointOn(self, x: float, y: float, z: float) -> Any:  # noqa: N802
        if self.closest == "raise":
            raise RuntimeError("no")
        return self.closest


class _Selector:
    edges: list[Any] = []

    def __init__(self, adapter: Any) -> None:
        pass

    def faces(self) -> list[Any]:
        return ["part"]

    def component_faces(self, component: Any) -> list[Any]:
        return [f"faces of {component}"]

    def face_at_point(self, faces: list[Any], point: list[float]) -> Any:
        if point == [500.0, 500.0, 500.0]:
            raise LookupError("off")
        return SimpleNamespace(handle=SimpleNamespace(GetEdges=lambda: self.edges))


@pytest.fixture
def _edges(monkeypatch: pytest.MonkeyPatch) -> type[_Selector]:
    from solidworks_mcp.adapters.solidworks import face_selection as fs
    from solidworks_mcp.adapters.solidworks import simulation_assembly as asm

    def attempt(adapter: Any, fn: Any, default: Any = None) -> Any:
        try:
            return fn()
        except Exception:  # noqa: BLE001
            return default

    on = _Edge([0.0, 0.0, 0.0])
    _Selector.edges = [_Edge(None), _Edge("raise"), _Edge([1.0]), _Edge([1, 1, 1]), on]
    monkeypatch.setattr(fs, "FaceEdgeSelector", _Selector)
    monkeypatch.setattr(fs, "_attempt", attempt)
    monkeypatch.setattr(fs, "_flag", lambda *a: None)
    monkeypatch.setattr(
        fs,
        "describe_edge",
        lambda adapter, edge: {"curve": "circular", "radius_mm": 4.0, "center_mm": [0]},
    )
    monkeypatch.setattr(asm, "is_assembly", lambda adapter: False)
    monkeypatch.setattr(
        asm, "find_components", lambda adapter, names: {n: f"<{n}>" for n in names}
    )
    return _Selector


def test_edges_resolve_on_a_part_and_an_assembly(
    _edges: type[_Selector], monkeypatch: pytest.MonkeyPatch
) -> None:
    from solidworks_mcp.adapters.solidworks import simulation_assembly as asm

    handles, summaries = setup.resolve_edges(object(), [[0.0, 0.0, 0.0]])
    assert handles == [_edges.edges[-1]]
    assert summaries == [{"curve": "circular", "radius_mm": 4.0}]
    with pytest.raises(LookupError, match="on no face of the model"):
        setup.resolve_edges(object(), [[500.0, 500.0, 500.0]])
    _edges.edges = [_Edge([1.0, 1.0, 1.0])]
    with pytest.raises(LookupError, match="on none of its edges"):
        setup.resolve_edges(object(), [[0.0, 0.0, 0.0]])
    _edges.edges = [_Edge([0.0, 0.0, 0.0])]
    monkeypatch.setattr(asm, "is_assembly", lambda adapter: True)
    item = {"component": "a-1", "point_mm": [0.0, 0.0, 0.0]}
    _h, summaries = setup.resolve_edges(object(), [item])
    assert summaries[0]["component"] == "a-1"


class _Control:
    def __init__(self, keep: float | None = None, end: int = 0) -> None:
        self.Name = "Control-1"
        self.ElementSize = 2.7
        self.Ratio = 1.4
        self.Units = -1
        self.EntityCount = 1
        self.keep, self.end = keep, end
        self.edits: list[str] = []

    def MeshControlBeginEdit(self) -> None:  # noqa: N802
        self.edits.append("begin")

    def MeshControlEndEdit(self) -> int:  # noqa: N802
        self.edits.append("end")
        if self.keep is not None:
            self.ElementSize = self.keep
        return self.end


class _ControlMesh:
    def __init__(self, control: Any = None, err: int = 0, state: int = 0) -> None:
        self.control = control if control is not None else _Control()
        self.err = err
        self.MeshState = state
        self.applied: list[Any] = []
        self.controls: list[Any] = []

    def GetDefaultElementSizeAndTolerance(self, unit: int, el: Any, tol: Any) -> None:  # noqa: N802
        el.value, tol.value = 2.704, 0.135

    def ApplyMeshControl(self, entities: Any, err: Any) -> Any:  # noqa: N802
        self.applied.append(entities)
        err.value = self.err
        if self.err:
            return None
        self.controls.append(self.control)
        return self.control

    @property
    def MeshControlCount(self) -> int:  # noqa: N802
        return len(self.controls) + 1

    def GetMeshControlAt(self, i: int) -> Any:  # noqa: N802
        return self.controls[i] if i < len(self.controls) else None


class _Box:
    def __init__(self, value: Any) -> None:
        self.value = value


@pytest.fixture
def _variants(monkeypatch: pytest.MonkeyPatch) -> None:
    from solidworks_mcp.adapters.solidworks import simulation as sim

    monkeypatch.setattr(
        sim,
        "_variant",
        lambda kind, value: _Box(value) if kind.startswith("out") else value,
    )


class _MeshAdapter(setup.SolidWorksSimulationMeshControlMixin, _SetupAdapter):
    pass


def _mesh_adapter(mesh: _ControlMesh) -> _MeshAdapter:
    adapter = _MeshAdapter(SimpleNamespace(Name="S", Mesh=mesh))
    real_sim = adapter._sim

    def sim_with_faces(operation: str, fn: Any) -> Any:
        def wrapped(sess: Any) -> Any:
            sess.resolve_faces = lambda items: (
                ["face"],
                [{"face_id": i, "surface": "cylinder"} for i in items],
            )
            return fn(sess)

        return real_sim(operation, wrapped)

    adapter._sim = sim_with_faces  # type: ignore[method-assign]
    return adapter


@pytest.mark.asyncio
@pytest.mark.usefixtures("_variants")
async def test_add_mesh_control_on_faces_and_edges(
    _doc_ok: list[str], _edges: type[_Selector]
) -> None:
    mesh = _ControlMesh()
    adapter = _mesh_adapter(mesh)

    on_faces = await adapter.add_mesh_control(["pr1:hole"], None, 0.5)
    mesh.MeshState = 1  # meshed: the control waits for create_study_mesh
    mesh.control = _Control()
    on_edges = await adapter.add_mesh_control(None, [[0.0, 0.0, 0.0]], 1.0, 2.0)

    assert on_faces.data == {
        "study": "S",
        "name": "Control-1",
        "element_size_mm": 0.5,
        "ratio": 1.5,
        "entity_count": 1,
        "faces": [{"face_id": "pr1:hole", "surface": "cylinder"}],
        "global_element_size_mm": 2.704,
        "note": "The next create_study_mesh or run_study applies it.",
    }
    assert mesh.applied[0] == ["face"] and mesh.controls[0].Units == 0
    assert mesh.controls[0].edits == ["begin", "end"]
    assert on_edges.data["edges"] == [{"curve": "circular", "radius_mm": 4.0}]
    assert on_edges.data["ratio"] == 2.0
    assert on_edges.data["note"].startswith("The study's mesh predates")
    listed = setup.read_mesh_controls(_Sess(), SimpleNamespace(Mesh=mesh))
    assert [c["element_size_mm"] for c in listed] == [0.5, 1.0]


@pytest.mark.asyncio
@pytest.mark.usefixtures("_variants")
async def test_add_mesh_control_refusals(_doc_ok: list[str]) -> None:
    big = await _mesh_adapter(_ControlMesh()).add_mesh_control(["a"], None, 3.0)
    bad = await _mesh_adapter(_ControlMesh()).add_mesh_control(None, None, 1.0)
    refused = await _mesh_adapter(_ControlMesh(err=6)).add_mesh_control(
        ["a"], None, 1.0
    )
    ended = await _mesh_adapter(_ControlMesh(_Control(end=6))).add_mesh_control(
        ["a"], None, 1.0
    )
    kept = await _mesh_adapter(_ControlMesh(_Control(keep=2.7))).add_mesh_control(
        ["a"], None, 1.0
    )
    _doc_ok.append("refuse")
    no_doc = await _mesh_adapter(_ControlMesh()).add_mesh_control(["a"], None, 1.0)

    assert "not below the study's global element size (2.704 mm)" in (big.error or "")
    assert "needs faces or edges" in (bad.error or "")
    assert "did not add the mesh control: ElementSize (6)" in (refused.error or "")
    assert "refused the mesh control settings: ElementSize (6)" in (ended.error or "")
    assert "kept the mesh control at 2.7 mm, not 1.0 mm" in (kept.error or "")
    assert no_doc.error == "No active model"


@pytest.mark.usefixtures("_variants")
def test_global_element_size_unreadable() -> None:
    class _Broken:
        def GetDefaultElementSizeAndTolerance(
            self, unit: int, el: Any, tol: Any
        ) -> None:  # noqa: N802
            el.value = None

    class _Zero:
        def GetDefaultElementSizeAndTolerance(
            self, unit: int, el: Any, tol: Any
        ) -> None:  # noqa: N802
            el.value = 0.0

    assert setup.global_element_size(_Sess(), SimpleNamespace(Mesh=_Broken())) is None
    assert setup.global_element_size(_Sess(), SimpleNamespace(Mesh=_Zero())) is None
