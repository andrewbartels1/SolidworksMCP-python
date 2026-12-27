"""Bolt and pin connectors (simulation_connectors.py), pure and over fake COM.

The fakes follow the probe (the author's pitfall #56): bolts and pins are
loads-and-restraints items of type 36 and 34, named by ``Name``;
``GetConnectorForces2`` returns 16 values per location.

From Anoymoboy's SolidworksMCP-python (MIT), with thanks:
https://github.com/Anoymoboy/SolidworksMCP-python,
``tests/solidworks_mcp/adapters/solidworks/test_simulation_connectors.py`` @ 1671cee5.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from solidworks_mcp.adapters.solidworks import face_selection as fs
from solidworks_mcp.adapters.solidworks import simulation as sim
from solidworks_mcp.adapters.solidworks import simulation_connectors as conn

from .test_simulation_assembly_contacts import _ContactManager
from .test_simulation_com import _Adapter, _Model, _Out, _plain  # noqa: F401

_HEAD = {"component": "B-1", "point_mm": [80.0, 25.0, 10.0]}
_NUT = {"component": "A-1", "point_mm": [30.0, 25.0, 0.0]}
_A = {"component": "A-1", "point_mm": [30.0, 25.0, 5.0]}
_B = {"component": "B-1", "point_mm": [80.0, 25.0, 5.0]}
_FORCES = [0, 0, 0, 3.0, 0, 0, 1996.7, 1996.7, 0, 0, 0, 1.5, 0, 0, 0, -0.2]


class _Sess:
    @staticmethod
    def _try(fn: Any, default: Any = None) -> Any:
        try:
            return fn()
        except Exception:  # noqa: BLE001 - mirror SimulationSession._try
            return default

    @staticmethod
    def flag(obj: Any, *names: str) -> Any:
        return obj


# ---- pure helpers ---------------------------------------------------------------


def test_validate_bolt() -> None:
    bolt = conn.validate_bolt(_HEAD, _NUT, 10, None, 1, " Alloy Steel ")
    assert bolt == {
        "head": {"component": "B-1", "point_mm": [80.0, 25.0, 10.0]},
        "nut": {"component": "A-1", "point_mm": [30.0, 25.0, 0.0]},
        "shank_diameter_mm": 10.0,
        "head_diameter_mm": None,
        "preload_n": 1.0,
        "material": "Alloy Steel",
    }
    assert conn.validate_bolt(_HEAD, _NUT, 10, 15, 5, "x")["head_diameter_mm"] == 15
    for args, fragment in (
        (([0, 0, 0], _NUT, 10, None, 1, "x"), "head_edge must be {"),
        ((_HEAD, "rim", 10, None, 1, "x"), "nut_edge must be {"),
        ((_HEAD, _HEAD, 10, None, 1, "x"), "a bolt joins two components"),
        ((_HEAD, _NUT, 0, None, 1, "x"), "shank_diameter_mm must be a positive"),
        ((_HEAD, _NUT, True, None, 1, "x"), "shank_diameter_mm must be a positive"),
        ((_HEAD, _NUT, float("nan"), None, 1, "x"), "shank_diameter_mm must be"),
        ((_HEAD, _NUT, 10, 8, 1, "x"), "must be larger than shank_diameter_mm"),
        ((_HEAD, _NUT, 10, None, 0, "x"), "a zero preload stops the solve"),
        ((_HEAD, _NUT, 10, None, 1, " "), "material must be a library material"),
        ((_HEAD, _NUT, 10, None, 1, None), "material must be a library material"),
    ):
        with pytest.raises(ValueError, match=fragment):
            conn.validate_bolt(*args)


def test_joins_and_messages() -> None:
    sides = [({"A-1"}, {"B-1"})]
    assert conn.joins(sides, "A-1", "B-1") and conn.joins(sides, "B-1", "A-1")
    assert not conn.joins(sides, "A-1", "C-1") and not conn.joins([], "A-1", "B-1")
    assert "no contact set between B-1 and A-1" in conn.no_contact_message("B-1", "A-1")


def test_connector_force_entry() -> None:
    entry = conn.connector_force_entry("Bolt-1", "bolt", _FORCES)
    assert entry == {
        "name": "Bolt-1",
        "type": "bolt",
        "shear_n": 3.0,
        "axial_n": 1996.7,
        "bending_n_m": 1.5,
        "torque_n_m": -0.2,
    }
    for raw in (None, [1.0] * 15, ["x"] * 16):
        with pytest.raises(LookupError, match="no forces for connector 'Bolt-1'"):
            conn.connector_force_entry("Bolt-1", "bolt", raw)
    assert conn.with_connector_forces({"a": 1}, []) == {"a": 1}
    assert conn.with_connector_forces({"a": 1}, [entry])["connector_forces"] == [entry]


# ---- COM helpers ----------------------------------------------------------------


class _Entity:
    def __init__(self, component: str | None) -> None:
        self.component = component

    def GetComponent(self) -> Any:  # noqa: N802
        if self.component is None:
            return None
        return SimpleNamespace(Name2=self.component)


class _Contact:
    def __init__(self, source: list[Any], target: list[Any]) -> None:
        self.source, self.target = source, target
        self.SourceEntityCount, self.TargetEntityCount = len(source), len(target)

    def GetSourceEntityAt(self, i: int, sel: Any) -> Any:  # noqa: N802
        return self.source[i]

    def GetTargetEntityAt(self, i: int, sel: Any) -> Any:  # noqa: N802
        return self.target[i]


def test_contact_sides() -> None:
    sets = [
        _Contact([_Entity("A-1"), None], [_Entity("B-1"), _Entity(None)]),
        None,
    ]
    manager = SimpleNamespace(
        ContactSetCount=len(sets), GetContactSetAt=lambda i: sets[i]
    )

    sides = conn.contact_sides(_Sess(), SimpleNamespace(ContactManager=manager))

    assert sides == [({"A-1"}, {"B-1"})]


class _Edge:
    def __init__(self, closest: Any, curve: str = "circular") -> None:
        self.closest, self.curve = closest, curve

    def GetClosestPointOn(self, *q: float) -> Any:  # noqa: N802
        if self.closest is None:
            raise RuntimeError("no point")
        return self.closest


class _RimSelector:
    def __init__(self, adapter: Any) -> None:
        self.adapter = adapter

    def component_faces(self, component: Any) -> list[Any]:
        return component

    def face_at_point(self, faces: list[Any], point: list[float]) -> Any:
        if not faces:
            raise LookupError("none")
        return SimpleNamespace(handle=SimpleNamespace(GetEdges=lambda: faces))


def test_rim_edge(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fs, "FaceEdgeSelector", _RimSelector)
    monkeypatch.setattr(fs, "_flag", lambda adapter, obj, *names: obj)
    monkeypatch.setattr(
        fs,
        "describe_edge",
        lambda adapter, edge: {"curve": edge.curve, "radius_mm": 5.0},
    )
    adapter = SimpleNamespace(_attempt=lambda fn, default=None: _Sess._try(fn, default))
    rim = _Edge([0.08, 0.025, 0.01])
    edges = [_Edge(None), _Edge([0.0]), _Edge([0.0, 0.0, 0.0]), rim]

    edge, info = conn.rim_edge(adapter, edges, _HEAD)

    assert edge is rim and info == {"component": "B-1", "radius_mm": 5.0}
    with pytest.raises(LookupError, match="no face of B-1 at"):
        conn.rim_edge(adapter, [], _HEAD)
    with pytest.raises(LookupError, match="on none of its edges"):
        conn.rim_edge(adapter, [_Edge([0.0, 0.0, 0.0])], _HEAD)
    with pytest.raises(ValueError, match="is linear, not a hole's circular rim"):
        conn.rim_edge(adapter, [_Edge([0.08, 0.025, 0.01], "linear")], _HEAD)


# ---- the adapter methods over fake COM ------------------------------------------


class _Connector:
    def __init__(self, kind: int, name: str, end: int = 0) -> None:
        self.Type, self.Name, self.end = kind, name, end
        self.edits: list[Any] = []
        self.IncludeTypeWithKey = False
        self.BoltShankDiameterValue = self.PreLoadForceValue = 0.0
        self.HeadDiameterValue = 15.0
        self.material: Any = True
        self.BoltUnit = 1
        self.stuck = False
        self._preload_type = 1  # SOLIDWORKS' default: a torque

    @property
    def PreLoadForceType(self) -> int:  # noqa: N802
        return self._preload_type

    @PreLoadForceType.setter
    def PreLoadForceType(self, value: int) -> None:  # noqa: N802
        if not self.stuck:
            self._preload_type = value

    def BoltConnectorBeginEdit(self) -> None:  # noqa: N802
        self.edits.append("begin")

    def BoltConnectorEndEdit(self) -> int:  # noqa: N802
        return self.end

    def SetLibraryMaterial(self, lib: str, name: str) -> Any:  # noqa: N802
        self.edits.append((lib, name))
        return self.material

    def PinConnectorBeginEdit(self) -> None:  # noqa: N802
        self.edits.append("begin")

    def PinConnectorEndEdit(self) -> int:  # noqa: N802
        return self.end


class _ConnectorAdapter(conn.SolidWorksSimulationConnectorMixin, _Adapter):
    pass


@pytest.fixture
def joint(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """An assembly study whose COM fakes add bolts and pins."""
    state: dict[str, Any] = {"sides": [({"A-1"}, {"B-1"})], "err": 0, "end": 0}
    monkeypatch.setattr(conn, "contact_sides", lambda sess, study: state["sides"])
    monkeypatch.setattr(
        conn, "find_components", lambda adapter, names: {n: f"<{n}>" for n in names}
    )
    monkeypatch.setattr(
        conn,
        "rim_edge",
        lambda adapter, comp, item: (
            f"edge{comp}",
            {"component": item["component"], "radius_mm": 5.0},
        ),
    )
    monkeypatch.setattr(
        conn,
        "resolve_component_items",
        lambda adapter, items: (
            [f"<{i['component']}>" for i in items],
            [{"component": i["component"], "surface": "cylinder"} for i in items],
        ),
    )
    return state


async def _study(state: dict[str, Any]) -> tuple[_ConnectorAdapter, Any]:
    adapter = _ConnectorAdapter(model=_Model(doc_type=2))
    assert (await adapter.create_study("S")).is_success
    study = adapter.swApp.manager.studies[0]
    study.ContactManager = _ContactManager()
    lbc = study.LoadsAndRestraintsManager

    def add(kind: int, label: str) -> Any:
        def call(*args: Any) -> Any:
            lbc.calls.append((label, args))
            args[-1].value = state["err"]
            if state["err"]:
                return None
            item = _Connector(kind, f"{label}-{len(lbc.items) + 1}", state["end"])
            lbc.items.append(item)
            return item

        return call

    lbc.AddBoltConnector = add(36, "Bolt Connector")
    lbc.AddPinConnector = add(34, "Pin Connector")
    return adapter, study


@pytest.mark.asyncio
async def test_add_bolt_connector(joint: dict[str, Any]) -> None:
    adapter, study = await _study(joint)

    result = await adapter.add_bolt_connector(_HEAD, _NUT, 10, preload_n=2)

    assert result.is_success, result.error
    assert result.data == {
        "study": "S",
        "name": "Bolt Connector-1",
        "shank_diameter_mm": 10.0,
        "head_diameter_mm": 15.0,
        "preload_n": 2.0,
        "preload_type": "axial",
        "material": "Alloy Steel",
        "head_edge": {"component": "B-1", "radius_mm": 5.0},
        "nut_edge": {"component": "A-1", "radius_mm": 5.0},
        "connector_count": 1,
    }
    label, args = study.LoadsAndRestraintsManager.calls[0]
    assert (label, args[:3]) == ("Bolt Connector", (0, ["edge<B-1>"], ["edge<A-1>"]))
    bolt = study.LoadsAndRestraintsManager.items[0]
    assert bolt.edits == ["begin", ("SOLIDWORKS Materials", "Alloy Steel")]
    assert (bolt.BoltUnit, bolt.PreLoadForceType) == (0, 0)
    sized = await adapter.add_bolt_connector(_HEAD, _NUT, 10, head_diameter_mm=18)
    assert sized.data["head_diameter_mm"] == 18
    listed = (await adapter.list_studies()).data["studies"][0]
    assert (listed["connector_count"], listed["load_count"]) == (2, 0)


@pytest.mark.asyncio
async def test_add_bolt_connector_refusals(joint: dict[str, Any]) -> None:
    adapter, study = await _study(joint)

    bad = await adapter.add_bolt_connector(_HEAD, _NUT, 10, preload_n=0)
    joint["sides"] = [({"A-1"}, {"C-1"})]
    loose = await adapter.add_bolt_connector(_HEAD, _NUT, 10)
    joint["sides"] = [({"B-1"}, {"A-1"})]
    joint["err"] = 11
    refused = await adapter.add_bolt_connector(_HEAD, _NUT, 10)
    joint["err"], joint["end"] = 0, 7
    edit = await adapter.add_bolt_connector(_HEAD, _NUT, 10)
    joint["end"] = 0

    assert "a zero preload stops the solve" in (bad.error or "")
    assert "no contact set between B-1 and A-1" in (loose.error or "")
    assert "refused the bolt: SelectEdge (11)" in (refused.error or "")
    assert "IncorrectShankDiameter (7)" in (edit.error or "")


@pytest.mark.asyncio
async def test_a_bolt_material_refused(
    joint: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    adapter, study = await _study(joint)
    original = _Connector.__init__

    def refusing(self: _Connector, *args: Any) -> None:
        original(self, *args)
        self.material = False

    monkeypatch.setattr(_Connector, "__init__", refusing)
    result = await adapter.add_bolt_connector(_HEAD, _NUT, 10, material="Nope")
    assert "did not apply the bolt material 'Nope'" in (result.error or "")


@pytest.mark.asyncio
async def test_a_bolt_preload_left_as_torque_is_refused(
    joint: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    adapter, study = await _study(joint)
    original = _Connector.__init__

    def stuck(self: _Connector, *args: Any) -> None:
        original(self, *args)
        self.stuck = True

    monkeypatch.setattr(_Connector, "__init__", stuck)
    result = await adapter.add_bolt_connector(_HEAD, _NUT, 4, preload_n=1000)
    assert "kept the bolt preload as a torque" in (result.error or "")


@pytest.mark.asyncio
async def test_add_pin_connector(joint: dict[str, Any]) -> None:
    adapter, study = await _study(joint)

    pin = await adapter.add_pin_connector([_A], [_B], keyed=True)

    assert pin.is_success, pin.error
    assert pin.data == {
        "study": "S",
        "name": "Pin Connector-1",
        "keyed": True,
        "faces_a": [{"component": "A-1", "surface": "cylinder"}],
        "faces_b": [{"component": "B-1", "surface": "cylinder"}],
        "connector_count": 1,
    }
    assert study.LoadsAndRestraintsManager.items[0].IncludeTypeWithKey is True
    for faces, fragment in (
        (([], [_B]), "faces"),
        (([[0, 0, 0]], [_B]), "has no component"),
        (([_A], [_A]), "a pin joins two components"),
    ):
        result = await adapter.add_pin_connector(*faces)
        assert fragment in (result.error or ""), fragment
    joint["err"] = 6
    refused = await adapter.add_pin_connector([_A], [_B])
    assert "refused the pin: FaceNotCylindrical (6)" in (refused.error or "")
    joint["err"], joint["end"] = 0, 7
    edit = await adapter.add_pin_connector([_A], [_B])
    assert "refused the pin's settings (error 7)" in (edit.error or "")


@pytest.mark.asyncio
async def test_connectors_need_an_assembly() -> None:
    part = _ConnectorAdapter()
    drawing = _ConnectorAdapter(model=_Model(doc_type=3))
    for adapter, fragment in (
        (part, "contacts and connectors join components of an assembly"),
        (drawing, "requires an active part or assembly document"),
    ):
        bolt = await adapter.add_bolt_connector(_HEAD, _NUT, 10)
        pin = await adapter.add_pin_connector([_A], [_B])
        assert fragment in (bolt.error or "") and fragment in (pin.error or "")


@pytest.mark.asyncio
async def test_results_carry_connector_forces(joint: dict[str, Any]) -> None:
    adapter, study = await _study(joint)
    await adapter.add_bolt_connector(_HEAD, _NUT, 10)
    study.LoadsAndRestraintsManager.items[:0] = [sim_fixture(), sim_force()]
    run = await adapter.run_study()
    assert run.is_success, run.error
    seen: list[Any] = []

    def forces(step: int, name: str, units: int, err: Any) -> Any:
        seen.append((step, name, units))
        return _FORCES

    study.Results.GetConnectorForces2 = forces

    data = (await adapter.get_study_results()).data

    assert seen == [(1, "Bolt Connector-1", 0)]
    assert data["connector_forces"][0]["axial_n"] == 1996.7
    plain, _study_ = await _study(joint)
    _study_.LoadsAndRestraintsManager.items[:0] = [sim_fixture(), sim_force()]
    assert (await plain.run_study()).is_success
    assert "connector_forces" not in (await plain.get_study_results()).data


def sim_fixture() -> Any:
    """A fixture item, as the fake loads manager stores one."""
    from .test_simulation_com import _Restraint

    return _Restraint()


def sim_force() -> Any:
    """A load item, as the fake loads manager stores one."""
    from .test_simulation_com import _Force

    return _Force()


def test_read_connector_forces_and_counts() -> None:
    items = [SimpleNamespace(Type=36, Name="Bolt-1"), SimpleNamespace(Type=5), None]
    lbc = SimpleNamespace(
        Count=len(items), GetLoadsAndRestraints=lambda i, err: items[i]
    )
    study = SimpleNamespace(LoadsAndRestraintsManager=lbc)
    results = SimpleNamespace(GetConnectorForces2=lambda *a: _FORCES)

    assert conn.connector_count(_Sess(), study) == 1
    assert conn.read_connector_forces(_Sess(), study, results)[0]["name"] == "Bolt-1"
    assert conn.is_connector(_Sess(), items[0]) and not conn.is_connector(
        _Sess(), items[1]
    )
    empty = SimpleNamespace(LoadsAndRestraintsManager=SimpleNamespace(Count=0))
    assert conn.read_connector_forces(_Sess(), empty, results) == []
    assert (
        sim.study_summary(
            "S",
            active=True,
            material=None,
            fixture_count=0,
            load_count=0,
            mesh_state=0,
            node_count=None,
            element_count=None,
            has_results=False,
            connector_count=2,
        )["connector_count"]
        == 2
    )
    assert isinstance(_Out(1), _Out)
