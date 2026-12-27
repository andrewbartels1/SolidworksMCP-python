"""Results at points and per component (``simulation_probe``), pure and over fake COM.

The fakes follow the 2026-12-04 probe (the author's pitfall #57): node data is
flat ``[node, x, y, z]`` in metres in the model's coordinates, results are
flat ``[node, value]``, and a component's ``Transform2.ArrayData`` holds the
rotation then the translation in metres.

From Anoymoboy's SolidworksMCP-python (MIT), with thanks:
https://github.com/Anoymoboy/SolidworksMCP-python,
``tests/solidworks_mcp/adapters/solidworks/test_simulation_probe.py`` @ 1671cee5.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from solidworks_mcp.adapters.base import AdapterResult, AdapterResultStatus
from solidworks_mcp.adapters.solidworks import io
from solidworks_mcp.adapters.solidworks import simulation as sim
from solidworks_mcp.adapters.solidworks import simulation_assembly as asm
from solidworks_mcp.adapters.solidworks import simulation_probe as probe

# ---- pure helpers ------------------------------------------------------------------


def test_validate_probe_points() -> None:
    items = probe.validate_probe_points(
        [[1, 2, 3], {"component": "bar-1", "point_mm": [0, 0, 0]}]
    )
    assert items[0] == [1.0, 2.0, 3.0] and items[1]["component"] == "bar-1"
    for bad, message in (
        ([], "non-empty list"),
        (None, "non-empty list"),
        ([[0, 0, 0]] * 51, "at most 50 points"),
        ([[0, 0]], r"is not an \[x, y, z\] point in mm"),
        ([[0, 0, float("nan")]], r"is not an \[x, y, z\] point"),
        ([[True, 0, 0]], r"is not an \[x, y, z\] point"),
    ):
        with pytest.raises(ValueError, match=message):
            probe.validate_probe_points(bad)


def test_transform_point() -> None:
    identity = [1, 0, 0, 0, 1, 0, 0, 0, 1, -0.025, 0, 0, 1, 0, 0, 0]
    assert probe.transform_point(identity, [10.0, 1.0, 2.0]) == pytest.approx(
        [-15.0, 1.0, 2.0]
    )
    # a quarter turn about Z, row-vector convention: x -> y
    turn = [0, 1, 0, -1, 0, 0, 0, 0, 1, 0, 0, 0.001, 1, 0, 0, 0]
    assert probe.transform_point(turn, [1.0, 0.0, 0.0]) == pytest.approx(
        [0.0, 1.0, 1.0]
    )
    for bad in (None, [1, 2], ["x"] * 16):
        with pytest.raises(ValueError, match="placement could not be read"):
            probe.transform_point(bad, [0.0, 0.0, 0.0])


def test_nodes_values_and_entries() -> None:
    rows = probe.node_rows([7, 0.05, 0.0, 0.0, 8, 0.1, 0.0, 0.0, 9])
    assert rows == [(7, [50.0, 0.0, 0.0]), (8, [100.0, 0.0, 0.0])]
    assert probe.node_rows(None) == [] and probe.node_rows(["x"]) == []
    assert probe.nearest_node(rows, [98.0, 0.0, 0.0]) == (8, [100.0, 0.0, 0.0], 2.0)
    assert probe.nearest_node([], [0.0, 0.0, 0.0]) is None
    assert probe.by_node([7, 1.5, 8, 2.5, 9]) == {7: 1.5, 8: 2.5}
    assert probe.by_node(None) == {} and probe.by_node(["x"]) == {}
    entry = probe.probe_entry(
        [100.0, 0.0, 0.0],
        8,
        [100.0, 0.0, 0.0],
        0.0,
        {"ux": 0.0047619, "resultant": 0.0047619, "von_mises": 10.0},
    )
    assert entry == {
        "point": [100.0, 0.0, 0.0],
        "node": 8,
        "node_mm": [100.0, 0.0, 0.0],
        "distance_mm": 0.0,
        "displacement_mm": {
            "ux": 0.0047619,
            "uy": None,
            "uz": None,
            "resultant": 0.0047619,
        },
        "von_mises_mpa": 10.0,
    }
    assert "nearest mesh node is 2.5 mm away" in probe.off_model_message([1], 2.5)
    assert "has no mesh nodes" in probe.off_model_message([1], None)
    assert "within 3.977 mm of a mesh node" in probe.off_model_message([1], 9.0, 3.9768)
    assert probe.on_model_limit(None) == 1.0 and probe.on_model_limit(0.5) == 1.0
    assert probe.on_model_limit(3.9768) == 3.9768
    assert probe.component_stress_entry("bar-1", {3: 9.0, 4: 10.5}, {1: 0.002}) == {
        "component": "bar-1",
        "von_mises_max_mpa": {"value": 10.5, "node": 4},
        "displacement_max_mm": 0.002,
    }
    empty = probe.component_stress_entry("bar-1", {}, {})
    assert empty["von_mises_max_mpa"] is None and empty["displacement_max_mm"] is None


# ---- COM side ------------------------------------------------------------------------


class _Sess:
    def flag(self, obj: Any, *names: str) -> Any:
        return obj

    def _try(self, fn: Any, default: Any = None) -> Any:
        try:
            return fn()
        except Exception:  # noqa: BLE001 - mirror the adapter's _attempt
            return default


#: Two bodies' nodes (m) and results by node.
_NODES = {
    "a": [1, 0.0, 0.0, 0.0, 2, 0.05, 0.0, 0.0],
    "b": [3, 0.1, 0.0, 0.0],
}
_VALUES = {1: 0.0, 2: 0.0024, 3: 0.0048}


class _Mesh:
    def __init__(self, element_mm: float = 0.0) -> None:
        self.element_mm = element_mm

    def GetNodeDataFromEntity(self, entity: Any, count: Any) -> Any:  # noqa: N802
        return _NODES[entity]

    def GetDefaultElementSizeAndTolerance(self, unit: int, el: Any, tol: Any) -> None:  # noqa: N802
        el.value = self.element_mm


class _Results:
    def __init__(self) -> None:
        self.calls: list[tuple[str, Any]] = []

    def GetDisplacementForEntities(self, comp, step, plane, ents, units, err):  # noqa: ANN001, ANN201, N802
        self.calls.append(("disp", comp))
        return [v for n in _VALUES if self._mine(n, ents) for v in (n, _VALUES[n])]

    def GetStressForEntities2(self, by_node, comp, step, plane, ents, units, err):  # noqa: ANN001, ANN201, N802
        self.calls.append(("von", comp))
        return [v for n in _VALUES if self._mine(n, ents) for v in (n, 10.0)]

    @staticmethod
    def _mine(node: int, ents: Any) -> bool:
        return (node in (1, 2)) == (ents == ["a"])


def _study(kind: int = 0, results: Any = "default") -> Any:
    return SimpleNamespace(
        Name="S",
        AnalysisType=kind,
        Results=_Results() if results == "default" else results,
        Mesh=_Mesh(),
    )


@pytest.fixture(autouse=True)
def _plain(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    state: dict[str, Any] = {"assembly": False}

    def variant(kind: str, value: Any) -> Any:
        return SimpleNamespace(value=value) if kind.startswith("out") else value

    monkeypatch.setattr(sim, "_variant", variant)
    monkeypatch.setattr(asm, "is_assembly", lambda adapter: state["assembly"])
    monkeypatch.setattr(
        asm,
        "find_components",
        lambda adapter, names: (
            {n: n for n in names if n in ("a", "b")}
            or (_ for _ in ()).throw(LookupError(f"Component(s) not found: {names}"))
        ),
    )
    return state


def _part_entities(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        probe,
        "model_entities",
        lambda adapter: [("body 1", "a", None), ("body 2", "b", None)],
    )


def test_probe_points_on_a_part(monkeypatch: pytest.MonkeyPatch) -> None:
    _part_entities(monkeypatch)
    study = _study()

    rows = probe.probe_points(
        _Sess(), object(), study, [[50.0, 0.0, 0.5], [100.0, 0.0, 0.0]]
    )

    assert [(r["node"], r["distance_mm"]) for r in rows] == [(2, 0.5), (3, 0.0)]
    assert rows[0]["displacement_mm"]["ux"] == 0.0024
    assert rows[1]["von_mises_mpa"] == 10.0
    # one set of reads per body, not per point
    assert len(study.Results.calls) == 10
    with pytest.raises(LookupError, match=r"not on the model \(its nearest mesh node"):
        probe.probe_points(_Sess(), object(), study, [[500.0, 500.0, 500.0]])
    with pytest.raises(LookupError, match="within 1.0 mm of a mesh node"):
        probe.probe_points(_Sess(), object(), study, [[50.0, 2.0, 0.0]])
    # on a coarse mesh a surface point can sit farther from its node
    study.Mesh = _Mesh(element_mm=4.0)
    coarse = probe.probe_points(_Sess(), object(), study, [[50.0, 2.0, 0.0]])
    assert coarse[0]["node"] == 2 and coarse[0]["distance_mm"] == 2.0


def test_probe_points_on_an_assembly(
    monkeypatch: pytest.MonkeyPatch, _plain: dict[str, Any]
) -> None:
    _plain["assembly"] = True
    shift = [1, 0, 0, 0, 1, 0, 0, 0, 1, 0.05, 0, 0, 1, 0, 0, 0]
    monkeypatch.setattr(
        probe, "model_entities", lambda adapter: [("a", "a", shift), ("b", "b", shift)]
    )

    rows = probe.probe_points(
        _Sess(), object(), _study(), [{"component": "b", "point_mm": [50.0, 0.0, 0.0]}]
    )

    assert rows[0]["node"] == 3 and rows[0]["point"]["component"] == "b"
    with pytest.raises(LookupError, match="not found"):
        probe.probe_points(
            _Sess(), object(), _study(), [{"component": "c", "point_mm": [0, 0, 0]}]
        )
    with pytest.raises(ValueError, match="names no component|On an assembly"):
        probe.probe_points(_Sess(), object(), _study(), [[0.0, 0.0, 0.0]])


def test_probe_points_refusals(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(probe, "model_entities", lambda adapter: [])
    with pytest.raises(ValueError, match="is a frequency study"):
        probe.probe_points(_Sess(), object(), _study(kind=1), [[0.0, 0.0, 0.0]])
    with pytest.raises(LookupError, match="has no results; call run_study"):
        probe.probe_points(_Sess(), object(), _study(results=None), [[0.0, 0.0, 0.0]])
    with pytest.raises(LookupError, match="the model has no mesh nodes"):
        probe.probe_points(_Sess(), object(), _study(), [[0.0, 0.0, 0.0]])


def test_model_entities(
    monkeypatch: pytest.MonkeyPatch, _plain: dict[str, Any]
) -> None:
    attempt = _Sess()._try
    bodies = ["b1", "b2"]
    part = SimpleNamespace(GetBodies2=lambda kind, visible: bodies)
    adapter = SimpleNamespace(
        currentModel=part, _attempt=lambda fn, default=None: attempt(fn, default)
    )
    monkeypatch.setattr(io._sw_type_info, "flagged", lambda model, name: model)
    assert probe.model_entities(adapter) == [
        ("body 1", "b1", None),
        ("body 2", "b2", None),
    ]
    _plain["assembly"] = True
    placed = SimpleNamespace(Transform2=SimpleNamespace(ArrayData=(1.0,) * 16))
    monkeypatch.setattr(
        io,
        "_component_pairs",
        lambda adapter, assembly: [("a-1", placed), ("<unnamed>", None)],
    )
    assert probe.model_entities(adapter) == [("a-1", placed, [1.0] * 16)]


def test_read_component_stress(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        probe,
        "model_entities",
        lambda adapter: [("a-1", "a", None), ("b-1", "b", None)],
    )

    rows = probe.read_component_stress(_Sess(), object(), _Results())

    assert rows == [
        {
            "component": "a-1",
            "von_mises_max_mpa": {"value": 10.0, "node": 1},
            "displacement_max_mm": 0.0024,
        },
        {
            "component": "b-1",
            "von_mises_max_mpa": {"value": 10.0, "node": 3},
            "displacement_max_mm": 0.0048,
        },
    ]


class _ProbeAdapter(probe.SolidWorksSimulationProbeMixin):
    def __init__(self, study: Any) -> None:
        self.currentModel = object()
        self.target = study

    def _sim(self, operation: str, fn: Any) -> Any:
        sess = _Sess()
        sess.study = lambda name: self.target  # type: ignore[attr-defined]
        try:
            return AdapterResult(status=AdapterResultStatus.SUCCESS, data=fn(sess))
        except Exception as exc:  # noqa: BLE001 - mirror the adapter
            return AdapterResult(
                status=AdapterResultStatus.ERROR, error=f"Error in {operation}: {exc}"
            )


@pytest.mark.asyncio
async def test_probe_study_results_through_the_mixin(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _part_entities(monkeypatch)
    refused: list[str] = []
    monkeypatch.setattr(
        asm,
        "study_doc_problem",
        lambda adapter, operation: (
            AdapterResult(status=AdapterResultStatus.ERROR, error="No active model")
            if refused
            else None
        ),
    )
    adapter = _ProbeAdapter(_study())

    ok = await adapter.measure_study_points([[100.0, 0.0, 0.0]])
    bad = await adapter.measure_study_points([])
    off = await adapter.measure_study_points([[500.0, 0.0, 0.0]])
    refused.append("yes")
    no_doc = await adapter.measure_study_points([[0.0, 0.0, 0.0]])

    assert ok.data["study"] == "S" and ok.data["points"][0]["node"] == 3
    assert "non-empty list" in (bad.error or "")
    assert "is not on the model" in (off.error or "")
    assert no_doc.error == "No active model"


# ---- nearest-face route (parts) -------------------------------------------------------


class _Face:
    """A planar face at y = ``y_m``; ``broken`` faces fail to answer."""

    def __init__(self, y_m: float, broken: bool = False) -> None:
        self.y_m, self.broken = y_m, broken

    def GetClosestPointOn(self, x: float, y: float, z: float) -> Any:  # noqa: N802
        if self.broken:
            raise RuntimeError("no answer")
        return (x, self.y_m, z, 0.0)


class _Body:
    def __init__(self, faces: list[Any]) -> None:
        self.faces = faces

    def GetFaces(self) -> Any:  # noqa: N802
        return self.faces


def _face_part(monkeypatch: pytest.MonkeyPatch) -> tuple[Any, Any, Any]:
    side, far, broken = _Face(0.005), _Face(-0.005), _Face(0.0, broken=True)
    body = _Body([broken, far, side])
    monkeypatch.setattr(
        probe, "model_entities", lambda adapter: [("body 1", body, None)]
    )
    return body, side, far


class _FaceMesh(_Mesh):
    def __init__(self, nodes: dict[Any, list[float]]) -> None:
        super().__init__()
        self.nodes, self.asked = nodes, []

    def GetNodeDataFromEntity(self, entity: Any, count: Any) -> Any:  # noqa: N802
        self.asked.append(entity)
        return self.nodes[entity]


class _FaceResults:
    def __init__(self) -> None:
        self.entities: list[Any] = []

    def GetDisplacementForEntities(self, comp, step, plane, ents, units, err):  # noqa: ANN001, ANN201, N802
        self.entities.append(ents[0])
        return [5, 0.1, 6, 0.2]

    def GetStressForEntities2(self, by_node, comp, step, plane, ents, units, err):  # noqa: ANN001, ANN201, N802
        return [5, 7.0, 6, 8.0]


def test_a_surface_point_is_read_from_its_face_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    body, side, far = _face_part(monkeypatch)
    mesh = _FaceMesh({side: [5, 0.05, 0.005, 0.0], body: [5, 0.05, 0.005, 0.0]})
    study = SimpleNamespace(Name="S", AnalysisType=0, Results=_FaceResults(), Mesh=mesh)

    rows = probe.probe_points(
        _Sess(), object(), study, [[50.0, 5.0, 0.0], [50.0, 5.2, 0.0]]
    )

    assert [r["node"] for r in rows] == [5, 5]
    assert rows[0]["von_mises_mpa"] == 7.0 and rows[0]["displacement_mm"]["ux"] == 0.1
    assert mesh.asked == [side]  # one face read for both points, never the body
    assert set(study.Results.entities) == {side}


def test_a_point_inside_the_body_falls_back_to_the_body(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    body, side, far = _face_part(monkeypatch)
    mesh = _FaceMesh(
        {
            side: [5, 0.05, 0.005, 0.0],
            far: [9, 0.05, -0.005, 0.0],
            body: [5, 0.05, 0.005, 0.0, 6, 0.05, 0.0, 0.0],
        }
    )
    study = SimpleNamespace(Name="S", AnalysisType=0, Results=_FaceResults(), Mesh=mesh)

    rows = probe.probe_points(_Sess(), object(), study, [[50.0, 0.0, 0.0]])

    assert rows[0]["node"] == 6 and rows[0]["von_mises_mpa"] == 8.0
    assert body in mesh.asked
    assert study.Results.entities[-1] is body


def test_part_faces_skips_a_body_that_gives_no_faces() -> None:
    def no_faces() -> Any:
        raise RuntimeError("no faces")

    entities = [("body 1", SimpleNamespace(GetFaces=no_faces), None)]
    assert probe.part_faces(_Sess(), entities) == []
    assert (
        probe.nearest_face(_Sess(), [("f", _Face(0.0, broken=True))], [0.0, 0.0, 0.0])
        is None
    )
