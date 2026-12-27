"""What the ported stress modules use from the rest of the adapter."""

from __future__ import annotations

import contextlib
from types import SimpleNamespace
from typing import Any

import pytest

from solidworks_mcp.adapters.base import AdapterResult, AdapterResultStatus
from solidworks_mcp.adapters.solidworks import simulation_support as support
from solidworks_mcp.exceptions import InputRefused


class _Adapter:
    """Runs an operation as the real adapter's boundary does."""

    currentModel = object()

    def _handle_com_operation(self, name: str, operation: Any) -> AdapterResult[Any]:
        try:
            return AdapterResult(status=AdapterResultStatus.SUCCESS, data=operation())
        except InputRefused as exc:
            return AdapterResult(
                status=AdapterResultStatus.ERROR,
                error=f"Error in {name}: {exc}",
                refused=True,
            )

    def _attempt(self, operation: Any, default: Any = None) -> Any:
        try:
            return operation()
        except Exception:
            return default

    def _material_folders(self) -> list[str]:
        return ["lib"]


def _face(identity: int) -> Any:
    surface = SimpleNamespace(
        Identity=lambda: identity, CylinderParams=(0.01, 0, 0, 0, 0, 1, 0.005)
    )
    return SimpleNamespace(GetSurface=lambda: surface, GetArea=lambda: 0.0001)


@pytest.mark.parametrize(
    "error", [ValueError("no"), LookupError("no"), InputRefused("no")]
)
def test_what_the_caller_can_put_right_is_refused_input(error: Exception) -> None:
    def fail() -> None:
        raise error

    result = support.run_clean(_Adapter(), "add_load", fail)

    assert (result.refused, result.error) == (True, "no")
    assert support.run_clean(_Adapter(), "add_load", lambda: 3).data == 3


def test_faces_are_described(monkeypatch: pytest.MonkeyPatch) -> None:
    faces = {"plane": _face(4001), "hole": _face(4002)}
    selector = SimpleNamespace(
        face_by_id=lambda name: SimpleNamespace(handle=faces[name])
    )
    monkeypatch.setattr(support, "FaceEdgeSelector", lambda _: selector)
    reader = SimpleNamespace(entity_id=lambda kind, face: f"{kind}-1")
    monkeypatch.setattr(support, "TopologyReader", lambda _: reader)
    inspector = support.FaceInspector(_Adapter())

    assert inspector.resolve("plane") is faces["plane"]
    summary = {"face_id": "face-1", "surface": "plane", "area_mm2": 100}
    assert inspector.summary(faces["plane"]) == inspector.summary(faces["plane"])
    assert inspector.summary(faces["plane"]) == summary
    assert inspector.describe_one("plane") == {"face_id": "plane", "surface": "plane"}
    assert inspector.describe_one("hole") == {
        "face_id": "hole",
        "surface": "cylinder",
        "axis_point_mm": [10, 0, 0],
        "axis": [0, 0, 1],
    }


@pytest.mark.parametrize(
    ("bodies", "volume", "box", "expected"),
    [
        (["b"], 5.00001, {"size": [1, 2, 3]}, (5.0, 1, [1, 2, 3])),
        (None, None, None, (None, None, None)),
    ],
)
def test_a_part_s_shape(
    monkeypatch: pytest.MonkeyPatch, bodies: Any, volume: Any, box: Any, expected: Any
) -> None:
    monkeypatch.setattr(support._sw_type_info, "flagged", lambda obj, _: obj)
    monkeypatch.setattr(support, "_solid_bodies", lambda *_: bodies)
    monkeypatch.setattr(support, "_bodies_volume_mm3", lambda *_: volume)
    monkeypatch.setattr(support, "_extreme_point_box", lambda *_: box)

    assert tuple(support.snapshot(_Adapter()).values()) == expected


def test_library_materials(monkeypatch: pytest.MonkeyPatch) -> None:
    held = {"elastic_modulus": {"value": 2.1e11}, "poissons_ratio": {"value": 0.28}}

    def entry(paths: list[str], name: str, _library: str) -> Any:
        found = name == "Steel" and paths == ["lib/B.sldmat"]
        return ("B", held) if found else None

    monkeypatch.setattr(support, "_material_entry", entry)
    monkeypatch.setattr(
        support, "_library_files", lambda folders: [f"{f}/B.sldmat" for f in folders]
    )
    files = support.library_files(support.material_library_folders(_Adapter()))

    assert files == ["lib/B.sldmat"]
    assert support.find_library_material(["a/A.sldmat", *files], "Steel") == (
        "lib/B.sldmat",
        "B",
    )
    assert support.find_library_material(files, "Steel", "other") is None
    assert support.material_properties(files[0], "Tin") is None
    assert support.material_properties(files[0], "Steel") == {
        "elastic_modulus_mpa": 210000,
        "poisson_ratio": 0.28,
        "tensile_strength_mpa": None,
        "yield_strength_mpa": None,
    }


def _app(code: int | None = 0, licence: int = 7, pid: Any = 42) -> tuple[Any, Any]:
    adapter: Any = _Adapter()
    loads: list[str] = []

    def load(dll: str) -> int | None:
        loads.append(dll)
        return code

    adapter.swApp = SimpleNamespace(
        LoadAddIn=load,
        GetExecutablePath=lambda: r"C:\SW\SLDWORKS.exe",
        GetProcessID=lambda: pid,
        GetCurrentLicenseType=lambda: licence,
    )
    return adapter, loads


@pytest.mark.parametrize(
    ("code", "text", "refused"),
    [
        (0, "", False),
        (2, "", False),
        (-1, "", True),
        (None, "", True),
        (0, "SOLIDWORKS Simulation authorization failed.", True),
    ],
)
def test_a_refused_licence_is_remembered(
    monkeypatch: pytest.MonkeyPatch, code: int | None, text: str, refused: bool
) -> None:
    watched: list[Any] = []

    @contextlib.contextmanager
    def watch(pid: int, seconds: float) -> Any:
        watched.append((pid, seconds))
        yield SimpleNamespace(seen=[SimpleNamespace(text=text)])

    monkeypatch.setattr(support, "DialogWatch", watch)
    adapter, loads = _app(code)
    assert support.addin_refusal(adapter) is None

    loaded = support.load_addin(adapter, "Simulation", "cosworks.dll")

    assert loaded == (r"C:\SW\Simulation\cosworks.dll", code)
    assert (loads, watched) == ([loaded[0]], [(42, 5.0)])
    assert ("restart SolidWorks" in str(support.addin_refusal(adapter))) is refused
    # A SolidWorks started since may have another licence.
    assert support.addin_refusal(_app(pid=43)[0]) is None


def test_makers_is_refused_without_a_load() -> None:
    adapter, _ = _app(licence=8)
    assert "for Makers" in str(support.addin_refusal(adapter))


def test_nothing_loads_when_the_box_can_t_be_watched() -> None:
    adapter, loads = _app(pid=None)
    assert support.load_addin(adapter, "cmotionsw.dll")[1] is None
    assert loads == []
