"""Assembly study helpers (adapters/solidworks/simulation_assembly.py).

From Anoymoboy's SolidworksMCP-python (MIT), with thanks:
https://github.com/Anoymoboy/SolidworksMCP-python,
``tests/solidworks_mcp/adapters/solidworks/test_simulation_assembly.py`` @ 1671cee5.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from solidworks_mcp.adapters.solidworks import io
from solidworks_mcp.adapters.solidworks import simulation as sim
from solidworks_mcp.adapters.solidworks import simulation_assembly as asm
from solidworks_mcp.adapters.solidworks import simulation_support as support


def test_component_item() -> None:
    item = asm.component_item({"component": " Plate-1 ", "point_mm": [1, 2, 3]})
    assert item == {"component": "Plate-1", "point_mm": [1.0, 2.0, 3.0]}
    with pytest.raises(ValueError, match="needs a component"):
        asm.component_item({"component": " ", "point_mm": [1, 2, 3]})
    for point in (None, [1, 2], [1, True, 3], "1,2,3"):
        with pytest.raises(ValueError, match="needs point_mm"):
            asm.component_item({"component": "A-1", "point_mm": point})


def test_items_must_match_the_document() -> None:
    part_item, comp_item = [0.0, 0.0, 0.0], {"component": "A-1", "point_mm": [0, 0, 0]}
    asm.check_items_for_document([part_item, "pr1:a"], assembly=False)
    asm.check_items_for_document([comp_item], assembly=True)
    with pytest.raises(ValueError, match="has no component. On an assembly"):
        asm.check_items_for_document([part_item], assembly=True)
    with pytest.raises(ValueError, match="names a component, but the active document"):
        asm.check_items_for_document([comp_item], assembly=False)


def test_study_doc_problem_and_is_assembly(monkeypatch: pytest.MonkeyPatch) -> None:
    assert asm.study_doc_problem(SimpleNamespace(currentModel=None), "op").error == (
        "No active model"
    )
    adapter = SimpleNamespace(currentModel=object())
    for doc_type, refused in ((1, False), (2, False), (3, True), (None, False)):
        monkeypatch.setattr(io, "_doc_type", lambda a, d=doc_type: d)
        problem = asm.study_doc_problem(adapter, "create_study")
        assert (problem is not None) == refused
        assert asm.is_assembly(adapter) == (doc_type == 2)
    monkeypatch.setattr(io, "_doc_type", lambda a: 3)
    assert "requires an active part or assembly document" in (
        asm.study_doc_problem(adapter, "create_study").error
    )


def _plain_flagging(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        io, "_sw_type_info", SimpleNamespace(flagged=lambda obj, *_: obj)
    )


def test_find_components(monkeypatch: pytest.MonkeyPatch) -> None:
    _plain_flagging(monkeypatch)
    adapter = SimpleNamespace(currentModel=object())
    seen: list[Any] = []

    def found(adapter: Any, assembly: Any, names: list[str]) -> dict[str, Any]:
        seen.append(names)
        if "Nope-1" in names:
            raise Exception("Component(s) not found: Nope-1. The assembly holds: A-1.")
        return {name: f"<{name}>" for name in names}

    monkeypatch.setattr(io, "_find_components", found)
    assert asm.find_components(adapter, ["B-1", "A-1", "A-1"]) == {
        "A-1": "<A-1>",
        "B-1": "<B-1>",
    }
    assert seen[0] == ["A-1", "B-1"]
    with pytest.raises(LookupError, match="The assembly holds: A-1"):
        asm.find_components(adapter, ["Nope-1"])


class _Selector:
    def __init__(self, adapter: Any) -> None:
        self.adapter = adapter

    def component_faces(self, component: Any) -> list[Any]:
        return [component]

    def face_at_point(self, faces: list[Any], point: list[float]) -> Any:
        if point == [9.0, 9.0, 9.0]:
            raise LookupError("none")
        return SimpleNamespace(handle=f"{faces[0]}@{point}")


class _Inspector:
    def __init__(self, adapter: Any) -> None:
        self.adapter = adapter

    def summary(self, face: Any) -> dict[str, Any]:
        return {"face_id": None, "surface": "plane", "area_mm2": 100.0}


def test_resolve_component_items(monkeypatch: pytest.MonkeyPatch) -> None:
    from solidworks_mcp.adapters.solidworks import face_selection

    monkeypatch.setattr(face_selection, "FaceEdgeSelector", _Selector)
    monkeypatch.setattr(support, "FaceInspector", _Inspector)
    monkeypatch.setattr(
        asm, "find_components", lambda adapter, names: {n: f"<{n}>" for n in names}
    )
    items = [
        {"component": "A-1", "point_mm": [1.0, 2.0, 3.0]},
        {"component": "B-1", "point_mm": [0.0, 0.0, 0.0]},
    ]

    handles, summaries = asm.resolve_component_items(object(), items)

    assert handles == ["<A-1>@[1.0, 2.0, 3.0]", "<B-1>@[0.0, 0.0, 0.0]"]
    assert summaries[0] == {"component": "A-1", "surface": "plane", "area_mm2": 100.0}
    with pytest.raises(LookupError, match="no face of A-1 at"):
        asm.resolve_component_items(
            object(), [{"component": "A-1", "point_mm": [9.0, 9.0, 9.0]}]
        )


class _SolidManager:
    def __init__(self, names: list[str], code: int = 0) -> None:
        self.names, self.code = names, code
        self.applied: list[tuple[str, str, str]] = []

    @property
    def ComponentCount(self) -> int:  # noqa: N802
        return len(self.names)

    def GetComponentAt(self, index: int, err: Any) -> Any:  # noqa: N802
        return SimpleNamespace(ComponentName=self.names[index])

    def SetLibraryMaterialToAllBodiesByCompName(  # noqa: N802
        self, comp: str, lib: str, name: str
    ) -> int:
        self.applied.append((comp, lib, name))
        return self.code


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


def test_set_component_materials(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sim, "_variant", lambda kind, value: value)
    manager = _SolidManager(["A-1", "B-1"])
    study = SimpleNamespace(SolidManager=manager)

    assert asm.set_component_materials(_Sess(), study, None, "Lib", "Steel") == [
        "A-1",
        "B-1",
    ]
    assert asm.set_component_materials(_Sess(), study, "B-1", "Lib", "Alu") == ["B-1"]
    assert manager.applied[-1] == ("B-1", "Lib", "Alu")
    with pytest.raises(LookupError, match="is not in the study \\(it holds: A-1, B-1"):
        asm.set_component_materials(_Sess(), study, "C-1", "Lib", "Alu")
    refused = SimpleNamespace(SolidManager=_SolidManager(["A-1"], code=3))
    with pytest.raises(RuntimeError, match="did not apply 'Alu' to A-1 \\(error 3\\)"):
        asm.set_component_materials(_Sess(), refused, None, "Lib", "Alu")


def test_the_session_resolves_and_reports_assemblies(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sim, "is_assembly", lambda adapter: True)
    monkeypatch.setattr(
        sim, "resolve_component_items", lambda adapter, items: (["h"], [{"c": 1}])
    )
    sess = sim.SimulationSession(SimpleNamespace(currentModel=object()))

    item = {"component": "A-1", "point_mm": [0.0, 0.0, 0.0]}
    assert sess.resolve_faces([item]) == (["h"], [{"c": 1}])
    with pytest.raises(ValueError, match="has no component"):
        sess.resolve_faces([[0.0, 0.0, 0.0]])
    assert sess.part_material() == "per component"


def test_validate_faces_accepts_component_items() -> None:
    items = sim.validate_faces(
        ["pr1:a", [1, 2, 3], {"component": "A-1", "point_mm": [4, 5, 6]}]
    )
    assert items[2] == {"component": "A-1", "point_mm": [4.0, 5.0, 6.0]}
    with pytest.raises(ValueError, match="needs point_mm"):
        sim.validate_faces([{"component": "A-1"}])
