"""Tests for SolidWorks IO mixin behaviors."""

from __future__ import annotations

from types import SimpleNamespace

from solidworks_mcp.adapters.base import AdapterResult, AdapterResultStatus
from solidworks_mcp.adapters.solidworks import io as _io_module
from solidworks_mcp.adapters.solidworks.io import SolidWorksIOMixin


class _IOHarness(SolidWorksIOMixin):
    """Minimal harness for IO mixin."""

    def __init__(self, current_model) -> None:
        self.currentModel = current_model

    def _attempt(self, callback, default=None):
        try:
            return callback()
        except Exception:
            return default

    def _handle_com_operation(self, _name, callback, *args):
        try:
            return AdapterResult(status=AdapterResultStatus.SUCCESS, data=callback())
        except Exception as exc:
            return AdapterResult(status=AdapterResultStatus.ERROR, error=str(exc))


import inspect
import struct
import sys
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, Mock, call

import pytest

import solidworks_mcp.adapters.pywin32_adapter as pywin32_mod
from solidworks_mcp.adapters.mock_adapter import MockSolidWorksAdapter
from solidworks_mcp.adapters.pywin32_adapter import (
    STL_OPTIONS_NOT_APPLIED,
    PyWin32Adapter,
)
from solidworks_mcp.adapters.solidworks import bitmap as _io_bitmap
from solidworks_mcp.adapters.solidworks.io import (
    SolidWorksIOMixin,
    _apply_unit_system,
    _byref_int,
    _ByrefFallback,
    _coerce_dispatch_sequence,
    _component_pairs,
    _component_transforms,
    _describe_open_document,
    _interference_details,
    _normalise_unit_system,
    _payload,
    _payload_dict,
    _view_names,
)
from solidworks_mcp.exceptions import SolidWorksMCPError


@pytest.mark.asyncio
async def test_get_mass_properties_uses_callable_gmp() -> None:
    """Callable GetMassProperties should be used when CreateMassProperty is missing."""
    # Provide a callable GetMassProperties to cover the callable branch.
    current_model = SimpleNamespace(
        ForceRebuild3=lambda _flag: None,
        Extension=SimpleNamespace(CreateMassProperty=lambda: None),
        GetMassProperties=lambda: [1.0, 2.0, 3.0, 0.1, 0.2, 0.3],
    )
    harness = _IOHarness(current_model)
    result = await harness.get_mass_properties()
    assert result.is_success
    assert result.data.mass == 0.3


@pytest.mark.asyncio
async def test_get_mass_properties_reads_products_in_the_documented_order() -> None:
    """GetMassProperties ends Lxy, Lzx, Lyz: index 10 is Ixz, 11 is Iyz."""
    raw = [0.0, 0.0, 0.0, 1.0, 2.0, 3.0, 11.0, 22.0, 33.0, 12.0, 13.0, 23.0]
    current_model = SimpleNamespace(
        ForceRebuild3=lambda _flag: None,
        Extension=SimpleNamespace(CreateMassProperty=lambda: None),
        GetMassProperties=raw,
    )

    result = await _IOHarness(current_model).get_mass_properties()

    assert result.data.moments_of_inertia == {
        "Ixx": 11.0,
        "Iyy": 22.0,
        "Izz": 33.0,
        "Ixy": 12.0,
        "Ixz": 13.0,
        "Iyz": 23.0,
    }


def _mass_property(principal: object) -> SimpleNamespace:
    """An ``IMassProperty`` with a 2 x 3 x 4 mm block's values."""
    return SimpleNamespace(
        Volume=24e-9,
        SurfaceArea=52e-6,
        Mass=1e-4,
        CenterOfMass=[0.001, 0.0015, 0.002],
        GetMomentOfInertia=lambda _where: [1.0, 0, 0, 0, 2.0, 0, 0, 0, 3.0],
        PrincipleMomentsOfInertia=principal,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("principal", "expected"),
    [((1e-6, 2e-6, 3e-6), [1e-6, 2e-6, 3e-6]), (None, None)],
    ids=["read", "unreadable"],
)
async def test_get_mass_properties_reads_the_principal_moments(
    principal: object, expected: list[float] | None
) -> None:
    """SolidWorks' own principal moments, spelled "Principle", are passed on."""
    props = _mass_property(principal)
    current_model = SimpleNamespace(
        ForceRebuild3=lambda _flag: None,
        Extension=SimpleNamespace(CreateMassProperty=lambda: props),
    )

    result = await _IOHarness(current_model).get_mass_properties()

    assert result.data.principal_moments == expected
    assert result.data.volume == pytest.approx(24.0)


class _OrderSensitiveMassProperty:
    """``IMassProperty`` as SW 2027 behaves: once Volume or SurfaceArea is
    read, Mass comes back at a density of 1 and the principal moments as 0."""

    def __init__(self) -> None:
        self._sized = False
        self.CenterOfMass = [0.0, 0.0, 0.0]

    @property
    def Volume(self) -> float:
        self._sized = True
        return 24e-9

    @property
    def SurfaceArea(self) -> float:
        self._sized = True
        return 52e-6

    @property
    def Mass(self) -> float:
        return 24e-9 if self._sized else 24e-6

    @property
    def PrincipleMomentsOfInertia(self) -> tuple[float, float, float]:
        return (0.0, 0.0, 0.0) if self._sized else (1e-9, 2e-9, 3e-9)

    def GetMomentOfInertia(self, _where: int) -> list[float]:
        scale = 1e-3 if self._sized else 1.0
        return [v * scale for v in (1e-9, 0, 0, 0, 2e-9, 0, 0, 0, 3e-9)]


@pytest.mark.asyncio
async def test_get_mass_properties_reads_the_mass_before_the_size() -> None:
    """Mass and moments are read first, so SolidWorks' order quirk can't scale them."""
    props = _OrderSensitiveMassProperty()
    current_model = SimpleNamespace(
        ForceRebuild3=lambda _flag: None,
        Extension=SimpleNamespace(CreateMassProperty=lambda: props),
    )

    result = await _IOHarness(current_model).get_mass_properties()

    assert result.data.mass == pytest.approx(24e-6)
    assert result.data.principal_moments == [1e-9, 2e-9, 3e-9]
    assert result.data.moments_of_inertia["Ixx"] == pytest.approx(1e-9)
    assert result.data.volume == pytest.approx(24.0)


@pytest.mark.asyncio
async def test_get_mass_properties_missing_gmp_fails() -> None:
    """Missing GetMassProperties should surface a failure."""
    # Use a non-callable/non-list attribute to hit raw=None.
    current_model = SimpleNamespace(
        ForceRebuild3=lambda _flag: None,
        Extension=SimpleNamespace(CreateMassProperty=lambda: None),
        GetMassProperties=123,
    )
    harness = _IOHarness(current_model)
    result = await harness.get_mass_properties()
    assert result.status == AdapterResultStatus.ERROR
    assert "Failed to get mass properties" in (result.error or "")


def test_io_imports_without_pywin32(import_without) -> None:
    """Mock mode on Linux/macOS: names stay defined."""
    attrs = import_without(
        "solidworks_mcp.adapters.solidworks.io",
        ["pythoncom", "win32com", "win32com.client", "win32com.client.dynamic"],
        ["pythoncom"],
    )

    assert attrs["pythoncom"] == "namespace()"


# ---- byref / array fallbacks, documents, units --------------------------------


def test_com_value_helpers_fall_back_without_pywin32(monkeypatch) -> None:
    monkeypatch.setattr(
        _io_module, "win32com", SimpleNamespace(client=SimpleNamespace())
    )

    assert _io_module._byref_variant().value is None
    assert _io_module._byref_bool().value is False
    assert _io_module._byref_bstr().value == ""
    assert _io_module._variant_array(9, (1, 2)) == [1, 2]


def test_apply_unit_system_needs_an_extension() -> None:
    harness = _IOHarness(SimpleNamespace())

    with pytest.raises(Exception, match="no Extension"):
        _io_module._apply_unit_system(harness, SimpleNamespace(), "mm")


class _Named:
    def __init__(self, name: str) -> None:
        self._name = name

    def GetName2(self) -> str:  # noqa: N802
        return self._name


def test_resolve_drawing_view_edge_cases(monkeypatch) -> None:
    monkeypatch.setattr(_io_module, "_as_com", lambda _a, view, _i: view)
    harness = _IOHarness(SimpleNamespace())
    front = _Named("Front")
    drawing = SimpleNamespace(GetViews=lambda: [["Sheet1", None, front]])

    assert _io_module._resolve_drawing_view(harness, drawing, "  ") is None
    assert (
        _io_module._resolve_drawing_view(
            harness, SimpleNamespace(GetViews=lambda: None), "Front"
        )
        is None
    )
    assert _io_module._resolve_drawing_view(harness, drawing, "front") is front


class _DocsHarness(_IOHarness):
    """IO mixin harness with an application object and connection state."""

    def __init__(self, current_model, app) -> None:
        super().__init__(current_model)
        self.swApp = app

    def is_connected(self) -> bool:
        return self.swApp is not None

    def _get_attr_or_call(self, obj, name):
        value = getattr(obj, name, None)
        return value() if callable(value) else value

    def _sync_current_model_from_active(self) -> None:
        return None

    def _read_model_title(self, model) -> str:
        return "Part1"


@pytest.mark.asyncio
async def test_create_part_units_are_validated_and_failures_recorded(
    monkeypatch,
) -> None:
    model = SimpleNamespace()
    harness = _DocsHarness(None, SimpleNamespace(NewPart=lambda: model))

    def _units_fail(*_a):
        raise RuntimeError("readback mismatch")

    monkeypatch.setattr(_io_module, "_apply_unit_system", _units_fail)

    unknown = await harness.create_part(units="furlong")
    created = await harness.create_part(units="mm")

    assert unknown.is_error and "Unrecognised units 'furlong'" in unknown.error
    assert created.is_success
    assert created.data.properties["units_error"] == "readback mismatch"


@pytest.mark.asyncio
async def test_get_dimension_reports_an_unreadable_value() -> None:
    def _no_value(*_a):
        raise RuntimeError("GetValue3 unavailable")

    dimension = SimpleNamespace(SystemValue=None, GetValue3=_no_value)
    harness = _DocsHarness(SimpleNamespace(Parameter=lambda _n: dimension), object())

    result = await harness.get_dimension("D1@Sketch1")

    assert result.is_error
    assert "Failed to read dimension 'D1@Sketch1'" in (result.error or "")


@pytest.mark.asyncio
async def test_set_units_and_list_documents_preconditions() -> None:
    no_model = await _DocsHarness(None, object()).set_units("mm")
    not_connected = await _DocsHarness(None, None).list_open_documents()

    assert no_model.error == "No active model"
    assert not_connected.error == "Not connected to SolidWorks"


class _Doc:
    def __init__(self, title, path) -> None:
        self._title, self._path = title, path

    def GetTitle(self):  # noqa: N802
        return self._title

    def GetPathName(self):  # noqa: N802
        return self._path

    def GetType(self) -> int:  # noqa: N802
        return 1


@pytest.mark.asyncio
async def test_activate_document_edge_cases() -> None:
    untitled = _Doc(None, "C:/parts/untitled.sldprt")
    bracket = _Doc("Bracket.SLDPRT", "C:/parts/bracket.sldprt")
    other = _Doc("Other.SLDPRT", "C:/parts/other.sldprt")

    def _app(active):
        return SimpleNamespace(
            GetDocuments=lambda: [untitled, bracket],
            ActivateDoc3=lambda *_a: None,
            ActiveDoc=active,
        )

    blank = await _DocsHarness(None, _app(None)).activate_document("  ")
    no_title = await _DocsHarness(None, _app(None)).activate_document("untitled.sldprt")
    unverified = await _DocsHarness(None, _app(None)).activate_document(
        "bracket.sldprt"
    )
    wrong = await _DocsHarness(None, _app(other)).activate_document("Bracket.SLDPRT")

    assert blank.error == "title_or_path is required"
    assert "could not read its title" in (no_title.error or "")
    assert unverified.is_success and unverified.data["verified"] is None
    assert "activation did not take" in (wrong.error or "")


# ---- auto_center_marks -------------------------------------------------------


class _CenterMarkView:
    """A drawing view whose newer insert API is missing (older builds)."""

    def __init__(self, annotations) -> None:
        self._annotations = annotations
        self.legacy_calls = 0

    def GetName2(self) -> str:  # noqa: N802
        return "Front"

    def GetAnnotations(self):  # noqa: N802
        return self._annotations

    def AutoInsertCenterMarks(self, *_args) -> bool:  # noqa: N802
        self.legacy_calls += 1
        return True


@pytest.mark.asyncio
async def test_auto_center_marks_guards_and_legacy_fallback(monkeypatch) -> None:
    monkeypatch.setattr(_io_module, "_as_com", lambda _a, obj, _i: obj)
    part = SimpleNamespace(GetType=lambda: 1)
    view = _CenterMarkView([None, SimpleNamespace(GetType=lambda: 0)])
    drawing = SimpleNamespace(
        GetType=lambda: 3, GetViews=lambda: [["Sheet1", view]], EditRebuild3=lambda: 1
    )

    not_a_drawing = await _DocsHarness(part, object()).auto_center_marks("Front")
    nothing_selected = await _DocsHarness(drawing, object()).auto_center_marks(
        "Front", mark_holes=False, mark_fillets=False, mark_slots=False
    )
    ran = await _DocsHarness(drawing, object()).auto_center_marks("Front")
    no_annotations = await _DocsHarness(
        SimpleNamespace(
            GetType=lambda: 3,
            GetViews=lambda: [["Sheet1", _CenterMarkView(None)]],
            EditRebuild3=lambda: 1,
        ),
        object(),
    ).auto_center_marks("Front")

    assert not_a_drawing.is_error
    assert "Select at least one feature type" in (nothing_selected.error or "")
    assert ran.is_success, ran.error
    assert view.legacy_calls == 1  # newer API missing -> older one used
    assert ran.data["center_marks_added"] == 0
    assert no_annotations.data["center_marks_before"] == 0


# ---- save_body_as_part ---------------------------------------------------------


def _part_with(bodies, *, manager=True, writes=None):
    manager_obj = SimpleNamespace(
        CreateSaveBodyFeature=lambda *_a: (
            (writes.write_bytes(b"body") if writes else None) or object()
        )
    )
    return SimpleNamespace(
        GetType=lambda: 1,
        GetBodies2=lambda *_a: bodies,
        FeatureManager=manager_obj if manager else None,
        EditRebuild3=lambda: 1,
    )


@pytest.mark.asyncio
async def test_save_body_as_part_argument_checks(tmp_path) -> None:
    drawing = SimpleNamespace(GetType=lambda: 3)
    target = str(tmp_path / "b.sldprt")
    part = _part_with([])

    results = [
        await _DocsHarness(None, object()).save_body_as_part("B", target),
        await _DocsHarness(drawing, object()).save_body_as_part("B", target),
        await _DocsHarness(part, object()).save_body_as_part(" ", target),
        await _DocsHarness(part, object()).save_body_as_part("B", " "),
    ]

    assert [r.error for r in results] == [
        "No active model",
        "save_body_as_part requires an active part document",
        "body_name is required",
        "file_path is required",
    ]


@pytest.mark.asyncio
async def test_save_body_as_part_failures_and_overwrite(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(
        _io_module, "pythoncom", SimpleNamespace(VT_DISPATCH=9, VT_BSTR=8)
    )
    body = SimpleNamespace(Name="Body1")
    target = tmp_path / "body.sldprt"
    target.write_bytes(b"old")

    no_bodies = await _DocsHarness(_part_with(None), object()).save_body_as_part(
        "Body1", str(target)
    )
    no_manager = await _DocsHarness(
        _part_with([body], manager=False), object()
    ).save_body_as_part("Body1", str(target))
    not_written = await _DocsHarness(_part_with([body]), object()).save_body_as_part(
        "Body1", str(target)
    )

    assert "has no solid bodies" in (no_bodies.error or "")
    assert "has no FeatureManager" in (no_manager.error or "")
    assert "did not write a file" in (not_written.error or "")
    assert not target.exists()  # the stale file was removed before saving


# ---- pack and go: the files GetDependencies2 lists, copied ------------------


class _PackApp:
    """swApp stand-in: OpenDoc6 answers from a scripted list of (model, err).

    ``open_docs`` maps a path to a document already open. Closing documents
    is never allowed: ``CloseAllDocuments`` fails the test.
    """

    def __init__(self, opens, open_docs=None) -> None:
        self.opens = list(opens)
        self.open_docs = dict(open_docs or {})

    def OpenDoc6(self, _path, _type, _opts, _cfg, err, _warn):
        model, code = self.opens.pop(0)
        err.value = code
        return model

    def GetOpenDocumentByName(self, path):
        return self.open_docs.get(path)

    def CloseAllDocuments(self, _include_unsaved) -> None:
        raise AssertionError("Pack and Go must never close the user's documents")


class _PackHarness(_IOHarness):
    def __init__(self, app) -> None:
        super().__init__(None)
        self.swApp = app

    def _adapter(self, _owner):
        return self

    @staticmethod
    def _get_attr_or_call(obj, name):
        value = getattr(obj, name)
        return value() if callable(value) else value


def _assembly(tmp_path, *parts: str) -> tuple[Path, SimpleNamespace]:
    """An assembly and its parts on disk, and a model listing them."""
    source = tmp_path / "src"
    source.mkdir(exist_ok=True)
    asm = source / "a.SLDASM"
    asm.write_text("asm")
    listed: list[str] = []
    for name in parts:
        (source / name).write_text(name)
        listed += [Path(name).stem, str(source / name)]
    model = SimpleNamespace(GetDependencies2=lambda *_a: tuple(listed))
    return asm, model


@pytest.fixture
def _no_flagging(monkeypatch) -> None:
    """No type flagging, and plain byref stand-ins for OpenDoc6's out codes."""
    monkeypatch.setattr(_io_module._sw_type_info, "flag_doc", lambda _m, _t: None)
    monkeypatch.setattr(
        _io_module, "win32com", SimpleNamespace(client=SimpleNamespace())
    )


@pytest.mark.asyncio
async def test_pack_and_go_copies_the_assembly_and_each_file_it_uses(
    tmp_path, _no_flagging
) -> None:
    asm, model = _assembly(tmp_path, "b.sldprt", "c.SLDPRT")
    out_dir = tmp_path / "pkg"
    harness = _PackHarness(_PackApp([(model, 0)]))

    result = await harness.pack_and_go_assembly(str(asm), str(out_dir))

    assert result.is_success, result.error
    assert harness.currentModel is model
    assert sorted(p.name for p in out_dir.iterdir()) == [
        "a.SLDASM",
        "b.sldprt",
        "c.SLDPRT",
    ]
    assert (out_dir / "b.sldprt").read_text() == "b.sldprt"
    assert result.data["copied_files"] == sorted(str(p) for p in out_dir.iterdir())
    assert [Path(f).name for f in result.data["source_files"]] == [
        "a.SLDASM",
        "b.sldprt",
        "c.SLDPRT",
    ]
    assert result.data["unsaved_changes"] == []


@pytest.mark.asyncio
async def test_pack_and_go_names_open_files_with_unsaved_changes(
    tmp_path, _no_flagging
) -> None:
    """The copy is the saved file; an open part with changes is named."""
    asm, model = _assembly(tmp_path, "plate.sldprt", "pin.sldprt")
    plate = str(asm.parent / "plate.sldprt")
    pin = str(asm.parent / "pin.sldprt")
    open_docs = {
        str(asm): model,  # the assembly, open; it has no save flag to read
        plate: SimpleNamespace(GetSaveFlag=lambda: True),
        pin: SimpleNamespace(GetSaveFlag=False),
    }
    harness = _PackHarness(_PackApp([(None, 0)], open_docs=open_docs))

    result = await harness.pack_and_go_assembly(str(asm), str(tmp_path / "pkg"))

    assert result.is_success, result.error
    assert harness.currentModel is model  # the open copy; nothing was closed
    assert result.data["unsaved_changes"] == ["plate.sldprt"]


@pytest.mark.asyncio
async def test_pack_and_go_keeps_other_files_and_replaces_its_own(
    tmp_path, _no_flagging
) -> None:
    """The folder is never emptied; packing again replaces the earlier copy."""
    asm, model = _assembly(tmp_path, "b.sldprt")
    out_dir = tmp_path / "pkg"
    out_dir.mkdir()
    (out_dir / "notes.txt").write_text("mine")
    (out_dir / "b.sldprt").write_text("an older copy")
    harness = _PackHarness(_PackApp([(model, 0), (model, 0)]))

    first = await harness.pack_and_go_assembly(str(asm), str(out_dir))
    second = await harness.pack_and_go_assembly(str(asm), str(out_dir))

    assert first.is_success and second.is_success
    assert (out_dir / "notes.txt").read_text() == "mine"
    assert (out_dir / "b.sldprt").read_text() == "b.sldprt"
    assert str(out_dir / "notes.txt") not in second.data["copied_files"]


@pytest.mark.asyncio
async def test_pack_and_go_copies_nothing_when_a_file_is_missing(
    tmp_path, _no_flagging
) -> None:
    asm, _model = _assembly(tmp_path, "b.sldprt")
    gone = str(asm.parent / "gone.sldprt")
    model = SimpleNamespace(GetDependencies2=lambda *_a: ("gone", gone))
    out_dir = tmp_path / "pkg"
    harness = _PackHarness(_PackApp([(model, 0)]))

    result = await harness.pack_and_go_assembly(str(asm), str(out_dir))

    assert result.status == AdapterResultStatus.ERROR
    assert "were not found on disk" in (result.error or "")
    assert gone in (result.error or "")
    assert not out_dir.exists()


@pytest.mark.asyncio
async def test_pack_and_go_copies_nothing_when_two_files_share_a_name(
    tmp_path, _no_flagging
) -> None:
    """Renaming one would break the assembly's reference to it."""
    asm, model = _assembly(tmp_path, "b.sldprt")
    other = tmp_path / "other"
    other.mkdir()
    (other / "B.SLDPRT").write_text("another b")
    listed = model.GetDependencies2() + ("B", str(other / "B.SLDPRT"))
    model = SimpleNamespace(GetDependencies2=lambda *_a: listed)
    out_dir = tmp_path / "pkg"
    harness = _PackHarness(_PackApp([(model, 0)]))

    result = await harness.pack_and_go_assembly(str(asm), str(out_dir))

    assert "share a name and can't go in one folder" in (result.error or "")
    assert str(other / "B.SLDPRT") in (result.error or "")
    assert not out_dir.exists()


@pytest.mark.asyncio
async def test_pack_and_go_refuses_the_originals_folder(tmp_path, _no_flagging) -> None:
    asm, model = _assembly(tmp_path, "b.sldprt")
    harness = _PackHarness(_PackApp([(model, 0)]))

    result = await harness.pack_and_go_assembly(str(asm), str(asm.parent))

    assert "target_dir holds the files being packed" in (result.error or "")


@pytest.mark.asyncio
async def test_pack_and_go_lists_each_file_once(tmp_path, _no_flagging) -> None:
    """GetDependencies2 can repeat a file, or list the assembly itself."""
    asm, model = _assembly(tmp_path, "b.sldprt")
    listed = model.GetDependencies2() + ("a", str(asm)) + model.GetDependencies2()
    model = SimpleNamespace(GetDependencies2=lambda *_a: listed)
    harness = _PackHarness(_PackApp([(model, 0)]))

    result = await harness.pack_and_go_assembly(str(asm), str(tmp_path / "pkg"))

    assert [Path(f).name for f in result.data["source_files"]] == [
        "a.SLDASM",
        "b.sldprt",
    ]


@pytest.mark.asyncio
async def test_pack_and_go_assembly_names_a_same_name_clash(
    tmp_path, _no_flagging
) -> None:
    """err 65536: another document with the file's name is open; nothing is closed."""
    harness = _PackHarness(_PackApp([(None, 65536)]))

    result = await harness.pack_and_go_assembly(
        str(tmp_path / "a.sldasm"), str(tmp_path / "pkg")
    )

    assert result.status == AdapterResultStatus.ERROR
    assert "another document named a.sldasm is already open" in (result.error or "")
    assert "nothing was closed" in (result.error or "")


@pytest.mark.asyncio
async def test_pack_and_go_assembly_reports_why_it_failed(
    tmp_path, _no_flagging
) -> None:
    harness = _PackHarness(_PackApp([(None, 1024)]))

    opened = await harness.pack_and_go_assembly(
        str(tmp_path / "a.sldasm"), str(tmp_path / "pkg")
    )

    assert opened.status == AdapterResultStatus.ERROR
    assert opened.error == "Pack and Go failed: OpenDoc6 failed err=1024 warn=0"


@pytest.mark.asyncio
async def test_activate_document_needs_a_connection() -> None:
    result = await _DocsHarness(None, None).activate_document("bracket.SLDPRT")

    assert result.error == "Not connected to SolidWorks"


@pytest.mark.asyncio
async def test_save_body_as_part_needs_an_existing_parent_folder(tmp_path) -> None:
    missing = tmp_path / "missing"

    result = await _DocsHarness(_part_with([]), object()).save_body_as_part(
        "B", str(missing / "b.sldprt")
    )

    assert result.error == f"Parent directory does not exist: {missing}"


def _write_bmp(path, width: int, height: int) -> None:
    """Write a grey 24-bit BMP, standing in for IModelDoc2.SaveBMP."""
    stride = (width * 3 + 3) & ~3
    pixels = bytes([0x80] * width * 3 + [0] * (stride - width * 3)) * height
    header = struct.pack(
        "<2sIHHIIiiHHIIiiII",
        *(b"BM", 54 + len(pixels), 0, 0, 54, 40, width, height, 1, 24, 0),
        *(len(pixels), 2835, 2835, 0, 0),
    )
    Path(path).write_bytes(header + pixels)


def _build_adapter(monkeypatch) -> PyWin32Adapter:
    monkeypatch.setattr(
        "solidworks_mcp.adapters.pywin32_adapter.PYWIN32_AVAILABLE", True
    )
    monkeypatch.setattr(
        "solidworks_mcp.adapters.pywin32_adapter.platform.system",
        lambda: "Windows",
    )
    monkeypatch.setattr(
        "solidworks_mcp.adapters.pywin32_adapter.pywintypes",
        SimpleNamespace(com_error=RuntimeError),
        raising=False,
    )
    monkeypatch.setattr(
        "solidworks_mcp.adapters.pywin32_adapter._ComSessionCoordinator",
        lambda _adapter: SimpleNamespace(),
        raising=False,
    )
    return PyWin32Adapter({})


class TestSolidWorksIOMixinNotConnected:
    """Cover the not-connected early-return paths in SolidWorksIOMixin."""

    # --- _adapter staticmethod (line 16 in io.py) ---

    def test_adapter_staticmethod_returns_obj(self) -> None:
        """SolidWorksIOMixin._adapter is a transparent identity cast."""
        sentinel = object()
        result = SolidWorksIOMixin._adapter(sentinel)
        assert result is sentinel

    # --- open_model with is_connected() == False (line 21) ---

    @pytest.mark.asyncio
    async def test_open_model_not_connected_returns_error(self, monkeypatch) -> None:
        adapter = _build_adapter(monkeypatch)
        monkeypatch.setattr(adapter, "is_connected", lambda: False)
        result = await adapter.open_model("test.sldprt")
        assert result.is_error
        assert "not connected" in (result.error or "").lower()

    # --- create_part with is_connected() == False (line 71) ---

    @pytest.mark.asyncio
    async def test_create_part_not_connected_returns_error(self, monkeypatch) -> None:
        adapter = _build_adapter(monkeypatch)
        monkeypatch.setattr(adapter, "is_connected", lambda: False)
        result = await adapter.create_part()
        assert result.is_error
        assert "not connected" in (result.error or "").lower()

    # --- create_assembly with is_connected() == False (line 86) ---

    @pytest.mark.asyncio
    async def test_create_assembly_not_connected_returns_error(
        self, monkeypatch
    ) -> None:
        adapter = _build_adapter(monkeypatch)
        monkeypatch.setattr(adapter, "is_connected", lambda: False)
        result = await adapter.create_assembly()
        assert result.is_error
        assert "not connected" in (result.error or "").lower()

    # --- create_drawing with is_connected() == False (line 101) ---

    @pytest.mark.asyncio
    async def test_create_drawing_not_connected_returns_error(
        self, monkeypatch
    ) -> None:
        adapter = _build_adapter(monkeypatch)
        monkeypatch.setattr(adapter, "is_connected", lambda: False)
        result = await adapter.create_drawing()
        assert result.is_error
        assert "not connected" in (result.error or "").lower()

    @pytest.mark.asyncio
    async def test_open_model_uses_int_errors_when_variant_ctor_missing(
        self, monkeypatch
    ) -> None:
        """open_model should pass integer error/warning refs when VARIANT is unavailable."""
        # The paths are made up; open_model now checks the file exists.
        monkeypatch.setattr(_io_module.os.path, "isfile", lambda _p: True)
        adapter = _build_adapter(monkeypatch)
        monkeypatch.setattr(adapter, "is_connected", lambda: True)

        class _Cfg:
            Name = "Default"  # IConfiguration.Name is a property

        model = MagicMock()
        model.GetActiveConfiguration.return_value = _Cfg()
        app = MagicMock()
        app.OpenDoc6.return_value = model

        adapter.swApp = app
        adapter.constants = {
            "swDocPART": 1,
            "swDocASSEMBLY": 2,
            "swDocDRAWING": 3,
        }
        adapter._attempt = lambda operation, default=None: operation()
        adapter._read_model_title = lambda _m: "Part1"

        monkeypatch.setattr(
            "solidworks_mcp.adapters.solidworks.io.win32com",
            SimpleNamespace(client=SimpleNamespace(VARIANT=None)),
            raising=False,
        )
        monkeypatch.setattr(
            "solidworks_mcp.adapters.solidworks.io.pythoncom",
            SimpleNamespace(VT_BYREF=0x4000, VT_I4=3),
            raising=False,
        )

        result = await adapter.open_model("model.sldprt")

        assert result.is_success
        args = app.OpenDoc6.call_args.args
        assert args[4] == 0
        assert args[5] == 0


class TestPayloadCoercionFallbacks:
    """Cover the ``vars(data)`` fallback in ``_payload`` / ``_payload_dict``."""

    def test_payload_coerces_plain_object_via_vars(self) -> None:
        class _Obj:
            def __init__(self) -> None:
                self.text = "hello"
                self._private = "hidden"

        result = _payload(_Obj())
        assert result == {"text": "hello"}

    def test_payload_dict_coerces_plain_object_via_vars(self) -> None:
        class _Obj:
            def __init__(self) -> None:
                self.coincident = True
                self._private = "hidden"

        result = _payload_dict(_Obj())
        assert result == {"coincident": True}

    def test_payload_dict_passes_through_a_plain_dict(self) -> None:
        given = {"coincident": True}
        assert _payload_dict(given) is given

    def test_payload_dict_uses_model_dump_for_pydantic_style_objects(self) -> None:
        model = SimpleNamespace(model_dump=lambda: {"coincident": False})
        assert _payload_dict(model) == {"coincident": False}


class TestRequireDrawingGuard:
    """Cover ``SolidWorksIOMixin._require_drawing``'s two error branches."""

    @pytest.mark.asyncio
    async def test_errors_when_no_active_model(self, monkeypatch) -> None:
        adapter = _build_adapter(monkeypatch)
        adapter.currentModel = None

        result = await adapter.add_note({"text": "hi"})

        assert result.is_error
        assert "No active model" in (result.error or "")

    @pytest.mark.asyncio
    async def test_errors_when_active_document_is_not_a_drawing(
        self, monkeypatch
    ) -> None:
        adapter = _build_adapter(monkeypatch)
        adapter.currentModel = MagicMock()
        adapter.currentModel.GetType.return_value = 1  # Part, not a drawing (3)

        result = await adapter.add_note({"text": "hi"})

        assert result.is_error
        assert "requires a drawing document" in (result.error or "")


class TestPlaceViewErrors:
    """Cover ``_place_view``'s input-validation error branches."""

    @staticmethod
    def _drawing_adapter(monkeypatch) -> PyWin32Adapter:
        adapter = _build_adapter(monkeypatch)
        adapter.currentModel = MagicMock()
        adapter.currentModel.GetType.return_value = 3  # Drawing
        return adapter

    @pytest.mark.asyncio
    async def test_errors_when_model_path_missing(self, monkeypatch) -> None:
        adapter = self._drawing_adapter(monkeypatch)

        result = await adapter.create_drawing_view({"orientation": "front"})

        assert result.is_error
        assert "A model path is required" in (result.error or "")

    @pytest.mark.asyncio
    async def test_errors_when_model_file_not_found(
        self, monkeypatch, tmp_path
    ) -> None:
        adapter = self._drawing_adapter(monkeypatch)

        result = await adapter.create_drawing_view(
            {"model_path": str(tmp_path / "does-not-exist.sldprt")}
        )

        assert result.is_error
        assert "Model file not found" in (result.error or "")

    @pytest.mark.asyncio
    async def test_errors_when_orientation_unknown(self, monkeypatch) -> None:
        adapter = self._drawing_adapter(monkeypatch)
        # __file__ definitely exists on disk, so the file-not-found check
        # passes and the orientation check is what actually gets exercised.
        result = await adapter.create_drawing_view(
            {"model_path": __file__, "orientation": "not_a_real_view"}
        )

        assert result.is_error
        assert "Unknown orientation" in (result.error or "")

    @pytest.mark.asyncio
    async def test_accepts_an_explicit_position_list_and_a_raw_star_view_name(
        self, monkeypatch
    ) -> None:
        """An explicit [x, y] position and a raw '*Name' orientation both parse.

        Doesn't assert success - reaching the raw-name branch means the call
        proceeds to a real (mocked) OpenDoc6, which this bare MagicMock
        currentModel can't satisfy. What matters here is that both parsing
        branches (position-as-list, and the '*'-prefixed raw view name) run
        without raising, rather than falling into their "not given" defaults.
        """
        adapter = self._drawing_adapter(monkeypatch)

        result = await adapter.create_drawing_view(
            {
                "model_path": __file__,
                "position": [200.0, 75.0],
                "orientation": "*CustomView1",
            }
        )

        # However it resolves, it must have gotten past both the
        # "model path required" and "Unknown orientation" checks.
        assert "Unknown orientation" not in (result.error or "")
        assert "A model path is required" not in (result.error or "")


class TestCreateTechnicalDrawingNoViewsCreated:
    """Cover ``create_technical_drawing``'s "no views were created" raise."""

    @pytest.mark.asyncio
    async def test_errors_when_no_new_views_appear(self, monkeypatch) -> None:
        adapter = _build_adapter(monkeypatch)
        adapter.currentModel = MagicMock()
        adapter.currentModel.GetType.return_value = 3  # Drawing
        # GetViews() defaults to a MagicMock, which _view_names treats as
        # "not a list/tuple" and reduces to [] both before and after, so
        # nothing appears to have been added.

        result = await adapter.create_technical_drawing({"model_path": __file__})

        assert result.is_error
        assert "No views were created" in (result.error or "")


class TestAddNoteInsertNoteReturnsNothing:
    """Cover ``add_note``'s "InsertNote returned nothing" raise."""

    @pytest.mark.asyncio
    async def test_errors_when_insert_note_returns_nothing(self, monkeypatch) -> None:
        adapter = _build_adapter(monkeypatch)
        adapter.currentModel = MagicMock()
        adapter.currentModel.GetType.return_value = 3  # Drawing
        adapter.currentModel.InsertNote.return_value = None

        result = await adapter.add_note({"text": "MATERIAL: AISI 1018"})

        assert result.is_error
        assert "InsertNote returned nothing" in (result.error or "")


class TestCheckInterferenceManagerUnavailable:
    """Cover ``check_interference``'s "manager is unavailable" raise."""

    @pytest.mark.asyncio
    async def test_errors_when_interference_detection_manager_unavailable(
        self, monkeypatch
    ) -> None:
        adapter = _build_adapter(monkeypatch)
        adapter.currentModel = MagicMock()
        adapter.currentModel.GetType.return_value = 2  # Assembly
        adapter.currentModel.InterferenceDetectionManager = None

        result = await adapter.check_interference()

        assert result.is_error
        assert "InterferenceDetectionManager is unavailable" in (result.error or "")


class TestCreateDrawingTemplateFallback:
    """Without a usable template, create_drawing makes a blank drawing."""

    def _adapter(self, monkeypatch, template, *, new_document, new_drawing):
        adapter = _build_adapter(monkeypatch)
        monkeypatch.setattr(adapter, "is_connected", lambda: True)
        adapter.swApp = MagicMock()
        adapter.swApp.NewDocument.return_value = new_document
        adapter.swApp.NewDrawing2.return_value = new_drawing
        adapter._resolve_template_path = lambda *a, **kw: template
        return adapter

    @pytest.mark.asyncio
    async def test_uses_the_configured_template(self, monkeypatch) -> None:
        drawing = MagicMock()
        adapter = self._adapter(
            monkeypatch, "C:/t/Drawing.drwdot", new_document=drawing, new_drawing=None
        )

        result = await adapter.create_drawing()

        assert result.is_success
        adapter.swApp.NewDocument.assert_called_once_with(
            "C:/t/Drawing.drwdot", 12, 0.2794, 0.2159
        )
        adapter.swApp.NewDrawing2.assert_not_called()

    @pytest.mark.parametrize("template", [None, "C:/deleted/Drawing.drwdot"])
    @pytest.mark.asyncio
    async def test_falls_back_to_a_blank_a_size_drawing(
        self, monkeypatch, template
    ) -> None:
        adapter = self._adapter(
            monkeypatch, template, new_document=None, new_drawing=MagicMock()
        )

        result = await adapter.create_drawing()

        assert result.is_success
        assert result.data.type == "Drawing"
        # swDwgTemplateNone, no template file, swDwgPaperAsize, 11 x 8.5 in
        adapter.swApp.NewDrawing2.assert_called_once_with(13, "", 0, 0.2794, 0.2159)

    @pytest.mark.parametrize(
        ("template", "expected"),
        [
            (None, "no drawing template is configured"),
            ("C:/deleted/Drawing.drwdot", "template 'C:/deleted/Drawing.drwdot'"),
        ],
    )
    @pytest.mark.asyncio
    async def test_reports_both_attempts_when_everything_fails(
        self, monkeypatch, template, expected
    ) -> None:
        adapter = self._adapter(
            monkeypatch, template, new_document=None, new_drawing=None
        )

        result = await adapter.create_drawing()

        assert result.is_error
        assert expected in result.error
        assert "without a template (NewDrawing2) also failed" in result.error


class TestByrefFallback:
    """Cover ``_ByrefFallback``'s dunder methods directly.

    Earlier assessment (mine, inherited from an automated survey) called
    this "dead code on Windows+pywin32". That was wrong: it's a plain
    Python class, reachable any time ``win32com.client.VARIANT`` is
    unavailable - the exact same monkeypatch already used a few classes up
    in this file (``test_open_model_uses_int_errors_when_variant_ctor_missing``).
    No mocking is even needed to cover the dunders themselves.
    """

    def test_equality_against_seeded_value_and_another_instance(self) -> None:
        holder = _ByrefFallback(1)
        assert holder == 1
        assert holder == _ByrefFallback(1)
        assert holder != 2
        assert holder != _ByrefFallback(2)

    def test_hash_and_bool_follow_the_seeded_value(self) -> None:
        assert hash(_ByrefFallback(5)) == hash(5)
        assert bool(_ByrefFallback(0)) is False
        assert bool(_ByrefFallback(1)) is True

    def test_repr_shows_the_seeded_value(self) -> None:
        assert repr(_ByrefFallback(3)) == "_ByrefFallback(3)"

    def test_byref_int_falls_back_when_variant_ctor_unavailable(
        self, monkeypatch
    ) -> None:
        monkeypatch.setattr(
            "solidworks_mcp.adapters.solidworks.io.win32com",
            SimpleNamespace(client=SimpleNamespace(VARIANT=None)),
            raising=False,
        )
        result = _byref_int()
        assert isinstance(result, _ByrefFallback)
        assert result.value == 0


class TestAddMateErrorBranches:
    """Cover ``add_mate``'s remaining error branches - pre-existing PR #56
    code, not one of the 7 new-capability PRs this coverage sprint targeted,
    but closed anyway since the technique generalizes directly.

    ``_as_com`` wraps every component/feature through the real
    ``win32com.client.dynamic.Dispatch`` before flagging it, which raises on
    a plain test double (it expects a real COM PyIDispatch). Monkeypatching
    io.py's module-level ``_dynamic`` alias to an identity passthrough
    (mirroring its own non-Windows fallback shape, ``SimpleNamespace(Dispatch=...)``)
    lets ``SimpleNamespace`` components flow through unchanged, the same way
    the real object would after wrapping.
    """

    @staticmethod
    def _identity_dynamic(monkeypatch) -> None:
        monkeypatch.setattr(
            "solidworks_mcp.adapters.solidworks.io._dynamic",
            SimpleNamespace(Dispatch=lambda obj: obj),
        )

    @staticmethod
    def _assembly_adapter(monkeypatch) -> PyWin32Adapter:
        adapter = _build_adapter(monkeypatch)
        adapter.currentModel = MagicMock()
        adapter.currentModel.GetType.return_value = 2  # Assembly
        return adapter

    @pytest.mark.asyncio
    async def test_errors_when_not_an_assembly_document(self, monkeypatch) -> None:
        adapter = _build_adapter(monkeypatch)
        adapter.currentModel = MagicMock()
        adapter.currentModel.GetType.return_value = 1  # Part, not an assembly

        result = await adapter.add_mate("part-1", "part-2")

        assert result.is_error
        assert "requires an assembly document" in (result.error or "")

    @pytest.mark.asyncio
    async def test_errors_on_unknown_mate_type(self, monkeypatch) -> None:
        adapter = self._assembly_adapter(monkeypatch)

        result = await adapter.add_mate("part-1", "part-2", mate_type="not_a_type")

        assert result.is_error
        assert "Unknown mate type" in (result.error or "")

    @pytest.mark.asyncio
    async def test_errors_on_unknown_alignment(self, monkeypatch) -> None:
        adapter = self._assembly_adapter(monkeypatch)

        result = await adapter.add_mate(
            "part-1", "part-2", alignment="not_an_alignment"
        )

        assert result.is_error
        assert "Unknown alignment" in (result.error or "")

    @pytest.mark.asyncio
    async def test_errors_when_components_unreadable(self, monkeypatch) -> None:
        adapter = self._assembly_adapter(monkeypatch)
        adapter.currentModel.GetComponents.return_value = None

        result = await adapter.add_mate("part-1", "part-2")

        assert result.is_error
        assert "Could not read the assembly's components" in (result.error or "")

    @pytest.mark.asyncio
    async def test_errors_when_every_component_fails_to_wrap(self, monkeypatch) -> None:
        """Exercises both the per-component 'continue' and the resulting
        'not found' raise: nothing wraps, so nothing can ever match."""
        adapter = self._assembly_adapter(monkeypatch)
        monkeypatch.setattr(
            "solidworks_mcp.adapters.solidworks.io._dynamic",
            SimpleNamespace(Dispatch=lambda obj: None),
        )
        adapter.currentModel.GetComponents.return_value = [object(), object()]

        result = await adapter.add_mate("part-1", "part-2")

        assert result.is_error
        assert "Component(s) not found" in (result.error or "")

    @pytest.mark.asyncio
    async def test_errors_when_named_components_are_not_in_the_assembly(
        self, monkeypatch
    ) -> None:
        adapter = self._assembly_adapter(monkeypatch)
        self._identity_dynamic(monkeypatch)
        adapter.currentModel.GetComponents.return_value = [
            SimpleNamespace(Name2="other-part-1"),
            SimpleNamespace(Name2="other-part-2"),
        ]

        result = await adapter.add_mate("part-1", "part-2")

        assert result.is_error
        assert "Component(s) not found: part-1, part-2" in (result.error or "")
        assert "other-part-1" in (result.error or "")

    @pytest.mark.asyncio
    async def test_errors_when_entity_not_found_on_component(self, monkeypatch) -> None:
        adapter = self._assembly_adapter(monkeypatch)
        self._identity_dynamic(monkeypatch)
        adapter.currentModel.GetComponents.return_value = [
            SimpleNamespace(Name2="part-1", FeatureByName=lambda e: None),
            SimpleNamespace(Name2="part-2", FeatureByName=lambda e: None),
        ]

        result = await adapter.add_mate("part-1", "part-2")

        assert result.is_error
        assert "not found on part-1" in (result.error or "")

    @pytest.mark.asyncio
    async def test_errors_when_entity_selection_fails(self, monkeypatch) -> None:
        adapter = self._assembly_adapter(monkeypatch)
        self._identity_dynamic(monkeypatch)
        feature = SimpleNamespace(Select2=lambda append, mark: False)
        adapter.currentModel.GetComponents.return_value = [
            SimpleNamespace(Name2="part-1", FeatureByName=lambda e: feature),
            SimpleNamespace(Name2="part-2", FeatureByName=lambda e: feature),
        ]

        result = await adapter.add_mate("part-1", "part-2")

        assert result.is_error
        assert "Failed to select" in (result.error or "")

    @pytest.mark.asyncio
    async def test_errors_when_selected_count_is_not_two(self, monkeypatch) -> None:
        adapter = self._assembly_adapter(monkeypatch)
        self._identity_dynamic(monkeypatch)
        feature = SimpleNamespace(Select2=lambda append, mark: True)
        adapter.currentModel.GetComponents.return_value = [
            SimpleNamespace(Name2="part-1", FeatureByName=lambda e: feature),
            SimpleNamespace(Name2="part-2", FeatureByName=lambda e: feature),
        ]
        adapter.currentModel.SelectionManager.GetSelectedObjectCount2.return_value = 1

        result = await adapter.add_mate("part-1", "part-2")

        assert result.is_error
        assert "Expected 2 selected entities" in (result.error or "")

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("status", "says"),
        [
            (2, "can't take this mate type"),
            (3, "try alignment 'closest'"),
            (4, "selection is wrong"),
            (5, "over-defined"),
            (0, "Check the two entities"),
        ],
    )
    async def test_a_refusal_says_why(self, monkeypatch, status, says) -> None:
        """#264: status 5 on SolidWorks 2024 is an over-defined assembly."""
        adapter = self._assembly_adapter(monkeypatch)
        self._identity_dynamic(monkeypatch)
        feature = SimpleNamespace(Select2=lambda append, mark: True)
        adapter.currentModel.GetComponents.return_value = [
            SimpleNamespace(Name2="part-1", FeatureByName=lambda e: feature),
            SimpleNamespace(Name2="part-2", FeatureByName=lambda e: feature),
        ]
        adapter.currentModel.SelectionManager.GetSelectedObjectCount2.return_value = 2
        adapter.currentModel.AddMate5.return_value = SimpleNamespace()
        monkeypatch.setattr(
            "solidworks_mcp.adapters.solidworks.io._byref_int",
            lambda: SimpleNamespace(value=status),
        )

        result = await adapter.add_mate("part-1", "part-2")

        assert f"(error status {status})" in (result.error or "")
        assert says in (result.error or "")

    @pytest.mark.asyncio
    async def test_errors_when_solidworks_rejects_the_mate(self, monkeypatch) -> None:
        """error_status=2 mirrors the documented real measurement: this build
        reports 1 for success, so anything else (including a successful-looking
        object with an unhelpful status) is treated as a rejection."""
        adapter = self._assembly_adapter(monkeypatch)
        self._identity_dynamic(monkeypatch)
        feature = SimpleNamespace(Select2=lambda append, mark: True)
        adapter.currentModel.GetComponents.return_value = [
            SimpleNamespace(Name2="part-1", FeatureByName=lambda e: feature),
            SimpleNamespace(Name2="part-2", FeatureByName=lambda e: feature),
        ]
        adapter.currentModel.SelectionManager.GetSelectedObjectCount2.return_value = 2
        adapter.currentModel.AddMate5.return_value = SimpleNamespace()

        def fake_byref_int():
            return SimpleNamespace(value=2)  # not 1 == success per the docstring

        monkeypatch.setattr(
            "solidworks_mcp.adapters.solidworks.io._byref_int", fake_byref_int
        )

        result = await adapter.add_mate("part-1", "part-2")

        assert result.is_error
        assert "SolidWorks rejected the coincident mate" in (result.error or "")


class TestSaveFileLegacyFallback:
    """Cover ``save_file``'s legacy ``Save()`` fallback and unwritten-file raise."""

    @pytest.mark.asyncio
    async def test_falls_back_to_save_and_errors_when_file_not_written(
        self, monkeypatch, tmp_path
    ) -> None:
        adapter = _build_adapter(monkeypatch)
        # A path that does not exist, so the final os.path.exists check fails
        # regardless of what the mocked Save3/Save calls "do".
        target = str(tmp_path / "does_not_exist.sldprt")

        model = MagicMock()
        model.GetPathName.return_value = target
        model.Save3.return_value = None  # forces the legacy Save() fallback
        adapter.currentModel = model

        result = await adapter.save_file(target)

        assert result.is_error
        assert "File not written after save" in (result.error or "")
        model.Save.assert_called_once()


class TestSaveCopy:
    """#276: a copy is written; the open document keeps its own path."""

    @staticmethod
    def _model(own: str, writes: bool = True, follows: bool = False) -> Any:
        state = {"path": own}

        def save_as3(path: str, version: int, options: int) -> bool:
            state["options"] = options
            if writes:
                Path(path).write_text("copy")
            if follows:
                state["path"] = path
            return writes

        return SimpleNamespace(
            GetPathName=lambda: state["path"], SaveAs3=save_as3, state=state
        )

    @pytest.mark.asyncio
    async def test_a_copy_is_written_and_the_original_kept(
        self, monkeypatch, tmp_path
    ) -> None:
        adapter = _build_adapter(monkeypatch)
        own = str(tmp_path / "part.sldprt")
        adapter.currentModel = self._model(own)
        copy = tmp_path / "out" / "variant.sldprt"

        result = await adapter.save_copy(str(copy))

        assert result.data == {
            "file_path": str(copy),
            "current_path": own,
            "kept_original": True,
        }
        assert adapter.currentModel.state["options"] == 2  # swSaveAsOptions_Copy

    @pytest.mark.asyncio
    async def test_a_document_that_follows_the_copy_says_so(
        self, monkeypatch, tmp_path
    ) -> None:
        adapter = _build_adapter(monkeypatch)
        adapter.currentModel = self._model(str(tmp_path / "a.sldprt"), follows=True)

        result = await adapter.save_copy(str(tmp_path / "b.sldprt"))

        assert result.data["kept_original"] is False

    @pytest.mark.asyncio
    async def test_a_never_saved_document_has_no_original_to_keep(
        self, monkeypatch, tmp_path
    ) -> None:
        adapter = _build_adapter(monkeypatch)
        adapter.currentModel = self._model("")

        result = await adapter.save_copy(str(tmp_path / "b.sldprt"))

        assert result.data["kept_original"] is None
        assert result.data["current_path"] is None

    @pytest.mark.asyncio
    async def test_its_own_path_and_an_unwritten_copy_are_errors(
        self, monkeypatch, tmp_path
    ) -> None:
        adapter = _build_adapter(monkeypatch)
        own = str(tmp_path / "part.sldprt")
        adapter.currentModel = self._model(own)
        same = await adapter.save_copy(own)
        adapter.currentModel = self._model(own, writes=False)
        unwritten = await adapter.save_copy(str(tmp_path / "x.sldprt"))
        adapter.currentModel = None
        nothing = await adapter.save_copy(str(tmp_path / "y.sldprt"))

        assert "the open document's own path" in (same.error or "")
        assert "No copy was written" in (unwritten.error or "")
        assert nothing.error == "No active model"


class TestViewNamesHelper:
    def test_skips_unwrappable_views(self, monkeypatch) -> None:
        adapter = _build_adapter(monkeypatch)
        monkeypatch.setattr(
            "solidworks_mcp.adapters.solidworks.io._dynamic",
            SimpleNamespace(Dispatch=lambda obj: None),
        )
        drawing = SimpleNamespace(GetViews=lambda: [["sheet_obj", "view_obj1"]])

        result = _view_names(adapter, drawing)

        assert result == []


class TestComponentTransformsHelper:
    def test_skips_component_that_is_none(self, monkeypatch) -> None:
        adapter = _build_adapter(monkeypatch)
        monkeypatch.setattr(
            "solidworks_mcp.adapters.solidworks.io._dynamic",
            SimpleNamespace(Dispatch=lambda obj: None),
        )
        assembly = MagicMock()
        assembly.GetComponents.return_value = [object()]

        result = _component_transforms(adapter, assembly)

        assert result == {}

    def test_skips_non_list_transform_data(self, monkeypatch) -> None:
        adapter = _build_adapter(monkeypatch)
        monkeypatch.setattr(
            "solidworks_mcp.adapters.solidworks.io._dynamic",
            SimpleNamespace(Dispatch=lambda obj: obj),
        )
        component = SimpleNamespace(
            Name2="part-1", Transform2=SimpleNamespace(ArrayData="not-a-list")
        )
        assembly = MagicMock()
        assembly.GetComponents.return_value = [component]

        result = _component_transforms(adapter, assembly)

        assert result == {}

    def test_skips_transform_with_unconvertible_values(self, monkeypatch) -> None:
        adapter = _build_adapter(monkeypatch)
        monkeypatch.setattr(
            "solidworks_mcp.adapters.solidworks.io._dynamic",
            SimpleNamespace(Dispatch=lambda obj: obj),
        )
        component = SimpleNamespace(
            Name2="part-1",
            Transform2=SimpleNamespace(ArrayData=["not-a-number"] * 16),
        )
        assembly = MagicMock()
        assembly.GetComponents.return_value = [component]

        result = _component_transforms(adapter, assembly)

        assert result == {}


class TestInterferenceDetailsHelper:
    def test_skips_unwrappable_interference(self, monkeypatch) -> None:
        adapter = _build_adapter(monkeypatch)
        monkeypatch.setattr(
            "solidworks_mcp.adapters.solidworks.io._dynamic",
            SimpleNamespace(Dispatch=lambda obj: None),
        )

        result = _interference_details(adapter, [object()])

        assert result == []

    def test_volume_conversion_failure_reports_none(self, monkeypatch) -> None:
        adapter = _build_adapter(monkeypatch)
        monkeypatch.setattr(
            "solidworks_mcp.adapters.solidworks.io._dynamic",
            SimpleNamespace(Dispatch=lambda obj: obj),
        )
        item = SimpleNamespace(
            Volume="not-a-number", GetComponentCount=lambda: 2, Components=[]
        )

        result = _interference_details(adapter, [item])

        assert result[0]["volume_mm3"] is None

    def test_skips_unwrappable_nested_component(self, monkeypatch) -> None:
        adapter = _build_adapter(monkeypatch)
        monkeypatch.setattr(
            "solidworks_mcp.adapters.solidworks.io._dynamic",
            SimpleNamespace(Dispatch=lambda obj: None if isinstance(obj, str) else obj),
        )
        item = SimpleNamespace(
            Volume=1e-6, GetComponentCount=lambda: 1, Components=["raw-string"]
        )

        result = _interference_details(adapter, [item])

        assert result[0]["components"] == []


class TestComponentPairsHelper:
    def test_unwrappable_component_reported_as_unnamed(self, monkeypatch) -> None:
        adapter = _build_adapter(monkeypatch)
        monkeypatch.setattr(
            "solidworks_mcp.adapters.solidworks.io._dynamic",
            SimpleNamespace(Dispatch=lambda obj: None),
        )
        assembly = MagicMock()
        assembly.GetComponents.return_value = [object()]

        result = _component_pairs(adapter, assembly)

        assert result == [("<unnamed>", None)]

    def test_falls_back_to_get_path_name_when_name2_empty(self, monkeypatch) -> None:
        adapter = _build_adapter(monkeypatch)
        monkeypatch.setattr(
            "solidworks_mcp.adapters.solidworks.io._dynamic",
            SimpleNamespace(Dispatch=lambda obj: obj),
        )
        component = SimpleNamespace(Name2="", GetPathName=lambda: "C:/parts/a.sldprt")
        assembly = MagicMock()
        assembly.GetComponents.return_value = [component]

        result = _component_pairs(adapter, assembly)

        assert result == [("C:/parts/a.sldprt", component)]


class TestInsertComponentMoreErrors:
    @pytest.mark.asyncio
    async def test_errors_when_no_active_model(self, monkeypatch) -> None:
        adapter = _build_adapter(monkeypatch)
        adapter.currentModel = None
        result = await adapter.insert_component("C:/parts/a.sldprt", 0, 0, 0)
        assert result.is_error
        assert "No active model" in (result.error or "")

    @pytest.mark.asyncio
    async def test_errors_when_file_not_found(self, monkeypatch, tmp_path) -> None:
        adapter = _build_adapter(monkeypatch)
        adapter.currentModel = MagicMock()
        result = await adapter.insert_component(
            str(tmp_path / "does-not-exist.sldprt"), 0, 0, 0
        )
        assert result.is_error
        assert "Component file not found" in (result.error or "")

    @pytest.mark.asyncio
    async def test_errors_when_not_an_assembly(self, monkeypatch) -> None:
        adapter = _build_adapter(monkeypatch)
        adapter.currentModel = MagicMock()
        adapter.currentModel.GetType.return_value = 1

        result = await adapter.insert_component(__file__, 0, 0, 0)

        assert result.is_error
        assert "requires an assembly document" in (result.error or "")

    @pytest.mark.asyncio
    async def test_errors_when_opendoc6_returns_nothing(self, monkeypatch) -> None:
        adapter = _build_adapter(monkeypatch)
        adapter.currentModel = MagicMock()
        adapter.currentModel.GetType.return_value = 2
        adapter.swApp = MagicMock()
        adapter.swApp.OpenDoc6.return_value = None

        result = await adapter.insert_component(__file__, 0, 0, 0)

        assert result.is_error
        assert "OpenDoc6 returned nothing" in (result.error or "")

    @pytest.mark.asyncio
    async def test_falls_back_to_add_component5_and_still_fails(
        self, monkeypatch
    ) -> None:
        adapter = _build_adapter(monkeypatch)
        adapter.currentModel = MagicMock()
        adapter.currentModel.GetType.return_value = 2
        adapter.currentModel.GetComponents.return_value = []
        adapter.swApp = MagicMock()
        adapter.swApp.OpenDoc6.return_value = MagicMock()
        adapter.currentModel.AddComponent4.return_value = None
        adapter.currentModel.AddComponent5.return_value = None

        result = await adapter.insert_component(__file__, 0, 0, 0)

        assert result.is_error
        adapter.currentModel.AddComponent5.assert_called_once()
        assert "Component was not inserted" in (result.error or "")


class TestListComponentsMoreErrors:
    @pytest.mark.asyncio
    async def test_errors_when_no_active_model(self, monkeypatch) -> None:
        adapter = _build_adapter(monkeypatch)
        adapter.currentModel = None
        result = await adapter.list_components()
        assert result.is_error
        assert "No active model" in (result.error or "")

    @pytest.mark.asyncio
    async def test_errors_when_not_an_assembly(self, monkeypatch) -> None:
        adapter = _build_adapter(monkeypatch)
        adapter.currentModel = MagicMock()
        adapter.currentModel.GetType.return_value = 1

        result = await adapter.list_components()

        assert result.is_error
        assert "requires an assembly document" in (result.error or "")


class TestPlaceViewMoreErrors:
    @pytest.mark.asyncio
    async def test_guard_passthrough_when_no_active_model(self, monkeypatch) -> None:
        adapter = _build_adapter(monkeypatch)
        adapter.currentModel = None
        result = await adapter.create_drawing_view({"model_path": __file__})
        assert result.is_error
        assert "No active model" in (result.error or "")

    @pytest.mark.asyncio
    async def test_scale_parse_failure_is_absorbed_not_raised(
        self, monkeypatch
    ) -> None:
        adapter = _build_adapter(monkeypatch)
        adapter.currentModel = MagicMock()
        adapter.currentModel.GetType.return_value = 3
        adapter.currentModel.GetViews.return_value = None

        # "1:1" cannot convert via float() - if the except branch (1794-1798)
        # did not absorb it, this would raise ValueError instead of
        # returning a normal AdapterResult.
        result = await adapter.create_drawing_view(
            {"model_path": __file__, "scale": "1:1"}
        )

        assert result.is_error  # a normal error result, not an exception

    @pytest.mark.asyncio
    async def test_errors_when_view_count_unchanged(self, monkeypatch) -> None:
        adapter = _build_adapter(monkeypatch)
        adapter.currentModel = MagicMock()
        adapter.currentModel.GetType.return_value = 3
        adapter.swApp = MagicMock()
        adapter.swApp.OpenDoc6.return_value = MagicMock()
        adapter.currentModel.GetViews.return_value = None

        result = await adapter.create_drawing_view({"model_path": __file__})

        assert result.is_error
        assert "View was not created" in (result.error or "")

    @pytest.mark.asyncio
    async def test_applies_scale_when_view_is_created(self, monkeypatch) -> None:
        adapter = _build_adapter(monkeypatch)
        adapter.currentModel = MagicMock()
        adapter.currentModel.GetType.return_value = 3
        adapter.swApp = MagicMock()
        adapter.swApp.OpenDoc6.return_value = MagicMock()
        monkeypatch.setattr(
            "solidworks_mcp.adapters.solidworks.io._dynamic",
            SimpleNamespace(Dispatch=lambda obj: obj),
        )
        view_names_calls = iter([[], ["Drawing View1"]])
        monkeypatch.setattr(
            "solidworks_mcp.adapters.solidworks.io._view_names",
            lambda adapter, drawing: next(view_names_calls),
        )
        adapter.currentModel.CreateDrawViewFromModelView3.return_value = (
            SimpleNamespace()
        )

        result = await adapter.create_drawing_view(
            {"model_path": __file__, "scale": "2.0"}
        )

        assert result.is_success
        assert result.data["name"] == "Drawing View1"


class TestAddDrawingViewDelegates:
    @pytest.mark.asyncio
    async def test_add_drawing_view_reaches_place_view(self, monkeypatch) -> None:
        adapter = _build_adapter(monkeypatch)
        adapter.currentModel = None

        result = await adapter.add_drawing_view({"model_path": __file__})

        assert result.is_error
        assert "No active model" in (result.error or "")


class TestCreateTechnicalDrawingMoreErrors:
    @pytest.mark.asyncio
    async def test_guard_passthrough_when_no_active_model(self, monkeypatch) -> None:
        adapter = _build_adapter(monkeypatch)
        adapter.currentModel = None
        result = await adapter.create_technical_drawing({"model_path": __file__})
        assert result.is_error
        assert "No active model" in (result.error or "")

    @pytest.mark.asyncio
    async def test_errors_when_model_path_missing(self, monkeypatch) -> None:
        adapter = _build_adapter(monkeypatch)
        adapter.currentModel = MagicMock()
        adapter.currentModel.GetType.return_value = 3

        result = await adapter.create_technical_drawing({})

        assert result.is_error
        assert "A model path is required" in (result.error or "")

    @pytest.mark.asyncio
    async def test_errors_when_model_file_not_found(
        self, monkeypatch, tmp_path
    ) -> None:
        adapter = _build_adapter(monkeypatch)
        adapter.currentModel = MagicMock()
        adapter.currentModel.GetType.return_value = 3

        result = await adapter.create_technical_drawing(
            {"model_path": str(tmp_path / "does-not-exist.sldprt")}
        )

        assert result.is_error
        assert "Model file not found" in (result.error or "")

    @pytest.mark.asyncio
    async def test_first_angle_projection_calls_the_first_angle_overload(
        self, monkeypatch
    ) -> None:
        adapter = _build_adapter(monkeypatch)
        adapter.currentModel = MagicMock()
        adapter.currentModel.GetType.return_value = 3
        adapter.currentModel.GetViews.return_value = None

        result = await adapter.create_technical_drawing(
            {"model_path": __file__, "projection": "first_angle"}
        )

        assert result.is_error  # no views appear either way; that's fine here
        adapter.currentModel.Create1stAngleViews2.assert_called_once()
        adapter.currentModel.Create3rdAngleViews2.assert_not_called()


class TestAddNoteMoreErrors:
    @pytest.mark.asyncio
    async def test_errors_when_text_missing(self, monkeypatch) -> None:
        adapter = _build_adapter(monkeypatch)
        adapter.currentModel = MagicMock()
        adapter.currentModel.GetType.return_value = 3

        result = await adapter.add_note({})

        assert result.is_error
        assert "add_note requires text" in (result.error or "")

    @pytest.mark.asyncio
    async def test_accepts_an_explicit_position_list(self, monkeypatch) -> None:
        adapter = _build_adapter(monkeypatch)
        adapter.currentModel = MagicMock()
        adapter.currentModel.GetType.return_value = 3
        adapter.currentModel.InsertNote.return_value = None

        result = await adapter.add_note({"text": "hi", "position": [10.0, 20.0]})

        assert result.is_error
        assert "InsertNote returned nothing" in (result.error or "")


class TestListDrawingViewsGuard:
    @pytest.mark.asyncio
    async def test_guard_passthrough_when_no_active_model(self, monkeypatch) -> None:
        adapter = _build_adapter(monkeypatch)
        adapter.currentModel = None
        result = await adapter.list_drawing_views()
        assert result.is_error
        assert "No active model" in (result.error or "")


class TestCheckInterferenceMoreErrors:
    @pytest.mark.asyncio
    async def test_errors_when_no_active_model(self, monkeypatch) -> None:
        adapter = _build_adapter(monkeypatch)
        adapter.currentModel = None
        result = await adapter.check_interference()
        assert result.is_error
        assert "No active model" in (result.error or "")

    @pytest.mark.asyncio
    async def test_filters_by_wanted_component_names(self, monkeypatch) -> None:
        adapter = _build_adapter(monkeypatch)
        adapter.currentModel = MagicMock()
        adapter.currentModel.GetType.return_value = 2
        monkeypatch.setattr(
            "solidworks_mcp.adapters.solidworks.io._dynamic",
            SimpleNamespace(Dispatch=lambda obj: obj),
        )
        manager = MagicMock()
        manager.GetInterferenceCount.return_value = 1
        item = SimpleNamespace(
            Volume=1e-6,
            GetComponentCount=lambda: 2,
            Components=[
                SimpleNamespace(Name2="part-1"),
                SimpleNamespace(Name2="part-2"),
            ],
        )
        manager.GetInterferences.return_value = [item]
        adapter.currentModel.InterferenceDetectionManager = manager

        result = await adapter.check_interference({"components": ["part-1"]})

        assert result.is_success
        assert result.data["interference_found"] is True
        assert result.data["scope"] == ["part-1"]


@pytest.mark.asyncio
async def test_pywin32_adapter_many_guard_paths(monkeypatch):
    """Test pywin32 adapter many guard paths."""

    class _ConcretePyWin32Adapter(PyWin32Adapter):
        """Test suite for ConcretePyWin32Adapter."""

        async def exit_sketch(self):
            """Test helper for exit sketch."""
            return AdapterResult(status=AdapterResultStatus.SUCCESS, data=None)

    monkeypatch.setattr(pywin32_mod, "PYWIN32_AVAILABLE", True)
    monkeypatch.setattr(pywin32_mod.platform, "system", lambda: "Windows")
    monkeypatch.setattr(
        pywin32_mod,
        "pywintypes",
        SimpleNamespace(com_error=RuntimeError),
        raising=False,
    )

    adapter = _ConcretePyWin32Adapter({})

    # Disconnected guards
    assert adapter.is_connected() is False
    assert (await adapter.open_model("x.sldprt")).is_error
    assert (await adapter.create_part()).is_error
    assert (await adapter.create_assembly()).is_error
    assert (await adapter.create_drawing()).is_error

    # No active model guards
    assert (
        await adapter.create_extrusion(
            SimpleNamespace(
                depth=1,
                draft_angle=0,
                reverse_direction=False,
                both_directions=False,
                thin_feature=False,
                thin_thickness=None,
            )
        )
    ).is_error
    assert (
        await adapter.create_revolve(
            SimpleNamespace(
                angle=90,
                reverse_direction=False,
                both_directions=False,
                thin_feature=False,
                thin_thickness=None,
            )
        )
    ).is_error
    assert (
        await adapter.create_sweep(
            SimpleNamespace(path="P", twist_along_path=False, twist_angle=0)
        )
    ).is_error
    assert (
        await adapter.create_loft(
            SimpleNamespace(
                profiles=["S1"],
                guide_curves=[],
                start_tangent=False,
                end_tangent=False,
            )
        )
    ).is_error


class TestPyWin32AdapterBranches:
    """Additional PyWin32Adapter branch coverage with pure mocks."""

    @staticmethod
    def _build_adapter(monkeypatch) -> PyWin32Adapter:
        """Test helper for build adapter."""
        monkeypatch.setattr(
            "solidworks_mcp.adapters.pywin32_adapter.PYWIN32_AVAILABLE", True
        )
        monkeypatch.setattr(
            "solidworks_mcp.adapters.pywin32_adapter.platform.system",
            lambda: "Windows",
        )
        monkeypatch.setattr(
            "solidworks_mcp.adapters.pywin32_adapter.pywintypes",
            SimpleNamespace(com_error=RuntimeError),
            raising=False,
        )
        adapter = PyWin32Adapter({})
        # Synchronous mock ComExecutor: avoids "ComExecutor is not running"
        # guard in _handle_com_operation for tests that set swApp/currentModel
        # directly without going through connect().
        mock_thread = MagicMock()
        mock_thread.is_alive.return_value = True
        mock_com = MagicMock()
        mock_com._thread = mock_thread
        mock_com.run = lambda fn, timeout=None: fn()
        adapter._com = mock_com
        return adapter

    @staticmethod
    def _sketch_tree(*names):
        """Build a FirstFeature→GetNextFeature chain of ProfileFeature mocks.

        Each node mimics the COM ``IFeature`` attributes the feature-tree
        walk in ``features.py`` reads: ``GetTypeName2`` and ``Name`` as
        properties and ``GetNextFeature`` as the link to the next node.
        """
        nxt = None
        for name in reversed(names):
            nxt = SimpleNamespace(
                GetTypeName2="ProfileFeature", Name=name, GetNextFeature=nxt
            )
        return nxt

    @staticmethod
    def _feature_by_name(selected, *, fail=()):
        """Return a FeatureByName mock that records ``Select2(append, mark)``.

        ``features.py`` selects sketches/curves via
        ``currentModel.FeatureByName(name).Select2(append, mark)``.  This
        helper returns a callable that appends ``(name, append, mark)`` to
        ``selected`` and reports success, except for names in ``fail`` (which
        return ``None`` from ``FeatureByName`` to simulate a missing feature).
        """

        def factory(name):
            if name in fail:
                return None
            feature = SimpleNamespace()
            feature.Select2 = lambda append, mark, _n=name: bool(
                selected.append((_n, append, mark)) or True
            )
            return feature

        return factory

    @pytest.mark.asyncio
    async def test_health_check_and_model_info_branches(self, monkeypatch):
        """Test healthy/disconnected checks and model-info default branches."""
        adapter = self._build_adapter(monkeypatch)

        adapter.swApp = SimpleNamespace(RevisionNumber=lambda: "33.2")
        healthy = await adapter.health_check()
        assert healthy.healthy is True
        assert healthy.connection_status == "connected"
        assert healthy.metrics["sw_version"] == "33.2"

        adapter.swApp = SimpleNamespace(RevisionNumber=lambda: None)
        unhealthy = await adapter.health_check()
        assert unhealthy.healthy is False
        assert unhealthy.connection_status == "disconnected"

        adapter.currentModel = SimpleNamespace(
            GetTitle=lambda: "Model1",
            GetPathName=lambda: "C:/tmp/model1.sldprt",
            GetType=lambda: 99,
            GetActiveConfiguration=lambda: None,
            GetSaveFlag=lambda: True,
            GetRebuildStatus=lambda: 0,
            FeatureManager=SimpleNamespace(GetFeatureCount=lambda include_hidden: 7),
        )
        info = await adapter.get_model_info()
        assert info.is_success
        assert info.data["type"] == "Unknown"
        assert info.data["configuration"] == "Default"

    @pytest.mark.asyncio
    async def test_save_export_close_and_dimension_error_paths(self, monkeypatch):
        """Test save/export/close operation branches and dimension failure paths."""
        adapter = self._build_adapter(monkeypatch)
        # Avoid real filesystem calls: makedirs is a no-op and existence check
        # always returns True so SaveAs3 returning True is treated as success.
        monkeypatch.setattr(
            "solidworks_mcp.adapters.pywin32_adapter.os.makedirs",
            lambda *a, **kw: None,
        )
        monkeypatch.setattr(
            "solidworks_mcp.adapters.pywin32_adapter.os.path.exists",
            lambda p: True,
        )

        no_model = await adapter.close_model()
        assert no_model.status.name == "WARNING"

        model = SimpleNamespace(
            Save=Mock(),
            Save3=Mock(return_value=False),
            SaveAs3=Mock(return_value=False),
            Parameter=Mock(return_value=None),
            ForceRebuild3=Mock(return_value=False),
            GetTitle=Mock(return_value="Model1"),
        )
        adapter.currentModel = model
        adapter.swApp = SimpleNamespace(CloseDoc=Mock())

        assert (await adapter.save_file()).is_error
        assert (await adapter.save_file("C:/tmp/new.sldprt")).is_error
        assert (await adapter.export_file("C:/tmp/out.bad", "badfmt")).is_error

        monkeypatch.setattr(
            "solidworks_mcp.adapters.pywin32_adapter.os.path.exists",
            lambda p: False,
        )
        assert (await adapter.export_file("C:/tmp/out.step", "step")).is_error
        assert (await adapter.get_dimension("D1@Sketch1")).is_error
        assert (await adapter.set_dimension("D1@Sketch1", 20.0)).is_error
        assert (await adapter.rebuild_model()).is_error

        monkeypatch.setattr(
            "solidworks_mcp.adapters.pywin32_adapter.os.path.exists",
            lambda p: True,
        )
        model.Save3 = Mock(return_value=True)
        model.SaveAs3 = Mock(return_value=True)
        model.ForceRebuild3 = Mock(return_value=True)
        model.Parameter = Mock(
            return_value=SimpleNamespace(
                SystemValue=0.015,
                GetType=Mock(return_value=0),  # a length
                SetValue3=Mock(return_value=True),
            )
        )

        assert (await adapter.save_file()).is_success
        assert (await adapter.save_file("C:/tmp/new.sldprt")).is_success
        assert (await adapter.export_file("C:/tmp/out.step", "step")).is_success
        reading = (await adapter.get_dimension("D1@Sketch1")).data
        assert reading == {"value": pytest.approx(15.0), "units": "mm"}
        assert (await adapter.set_dimension("D1@Sketch1", 20.0)).is_success
        assert (await adapter.rebuild_model()).is_success

        closed = await adapter.close_model(save=True)
        assert closed.is_success
        assert adapter.currentModel is None
        adapter.swApp.CloseDoc.assert_any_call("Model1")

    @pytest.mark.asyncio
    async def test_list_configurations_supports_tuple_property(self, monkeypatch):
        """list_configurations should handle COM variants exposing names as tuple properties."""
        adapter = self._build_adapter(monkeypatch)

        adapter.currentModel = SimpleNamespace(GetConfigurationNames=("Default", "Alt"))
        result = await adapter.list_configurations()

        assert result.is_success
        assert result.data == ["Default", "Alt"]

    @pytest.mark.asyncio
    async def test_list_configurations_falls_back_to_active_configuration(
        self, monkeypatch
    ):
        """list_configurations should fall back to the active configuration name."""
        adapter = self._build_adapter(monkeypatch)

        adapter.currentModel = SimpleNamespace(
            GetConfigurationNames=Mock(return_value=None),
            GetActiveConfiguration=Mock(return_value=SimpleNamespace(Name="Default")),
        )

        result = await adapter.list_configurations()

        assert result.is_success
        assert result.data == ["Default"]

    @pytest.mark.asyncio
    @pytest.mark.skipif(
        __import__("platform").system() != "Windows",
        reason="win32com only available on Windows",
    )
    async def test_connect_disconnect_and_document_creation_paths(self, monkeypatch):
        """Test COM connect lifecycle plus model creation/open branches with mocks."""
        # The paths are made up; open_model now checks the file exists.
        monkeypatch.setattr(_io_module.os.path, "isfile", lambda _p: True)
        adapter = self._build_adapter(monkeypatch)

        co_initialize = Mock()
        co_uninitialize = Mock()
        monkeypatch.setattr(
            "solidworks_mcp.adapters.pywin32_adapter.pythoncom",
            SimpleNamespace(
                CoInitialize=co_initialize,
                CoUninitialize=co_uninitialize,
                VT_BYREF=0x4000,
                VT_I4=3,
            ),
            raising=False,
        )

        fake_app = SimpleNamespace(
            Visible=False,
            SetUserPreferenceToggle=Mock(),
            OpenDoc6=Mock(),
            NewDocument=Mock(),
            CloseDoc=Mock(),
        )
        monkeypatch.setattr(
            "solidworks_mcp.adapters.pywin32_adapter.win32com",
            SimpleNamespace(
                client=SimpleNamespace(
                    GetActiveObject=Mock(side_effect=RuntimeError("no running app")),
                    Dispatch=Mock(return_value=fake_app),
                    VARIANT=lambda _kind, val: val,
                )
            ),
            raising=False,
        )

        import win32com.client.dynamic as _win32_dynamic

        monkeypatch.setattr(_win32_dynamic, "Dispatch", Mock(return_value=fake_app))

        await adapter.connect()
        assert adapter.swApp is fake_app
        assert fake_app.Visible is True
        fake_app.SetUserPreferenceToggle.assert_any_call(150, False)
        fake_app.SetUserPreferenceToggle.assert_any_call(149, False)
        # CoInitialize now runs on the ComExecutor thread, not in connect() directly.

        fake_open_model = SimpleNamespace(
            GetTitle=lambda: "OpenedAsm",
            GetActiveConfiguration=lambda: None,
            GetSaveTime=lambda: "now",
        )
        fake_app.OpenDoc6.return_value = fake_open_model
        fake_app.GetUserPreferenceStringValue = Mock(
            side_effect=lambda idx: {
                0: "C:/Templates/Part.prtdot",
                1: "",
                2: "",
            }[idx]
        )

        fake_app.NewDocument.side_effect = lambda template, *_args: SimpleNamespace(
            GetTitle=lambda: (
                template.split("/")[-1]
                .replace(".prtdot", "")
                .replace(".asmdot", "")
                .replace(".drwdot", "")
            )
        )

        opened = await adapter.open_model("C:/Models/sample.sldasm")
        assert opened.is_success
        assert opened.data.type == "Assembly"
        # No active configuration reported: None, never an assumed "Default".
        assert opened.data.configuration is None

        monkeypatch.setattr(_io_module.os.path, "isfile", lambda _p: False)
        missing = await adapter.open_model("C:/Models/gone.sldasm")
        assert "File not found" in (missing.error or "")
        fake_app.OpenDoc6.assert_called_once()  # not called for the missing file
        monkeypatch.setattr(_io_module.os.path, "isfile", lambda _p: True)

        # The file exists but SolidWorks opens nothing.
        fake_app.OpenDoc6.return_value = None
        refused = await adapter.open_model("C:/Models/broken.sldasm")
        assert "Failed to open model" in (refused.error or "")
        fake_app.OpenDoc6.return_value = fake_open_model

        unsupported = await adapter.open_model("C:/Models/sample.txt")
        assert unsupported.is_error
        assert "Unsupported file type" in (unsupported.error or "")

        part = await adapter.create_part()
        assembly = await adapter.create_assembly()
        drawing = await adapter.create_drawing()
        assert part.is_success and part.data.type == "Part"
        assert assembly.is_success and assembly.data.type == "Assembly"
        assert drawing.is_success and drawing.data.type == "Drawing"

        adapter.currentModel = SimpleNamespace(GetTitle=lambda: "ActiveModel")
        adapter.currentSketch = object()
        adapter.currentSketchManager = object()
        toggle_call_count = fake_app.SetUserPreferenceToggle.call_count
        await adapter.disconnect()
        assert fake_app.SetUserPreferenceToggle.call_count == toggle_call_count
        assert adapter.swApp is None
        assert adapter.currentSketchManager is None

    @pytest.mark.asyncio
    async def test_save_file_fallback_and_noop_paths(self, monkeypatch, tmp_path):
        """Cover save_file fallback branches: SaveAs fallback, Save3 fallback, and clean-file no-op."""
        adapter = self._build_adapter(monkeypatch)

        target = tmp_path / "out.sldprt"

        # SaveAs3 fails, SaveAs fallback also fails -> explicit error branch.
        adapter.swApp = SimpleNamespace(
            CloseDoc=Mock(side_effect=RuntimeError("locked"))
        )
        adapter.currentModel = SimpleNamespace(
            SaveAs3=Mock(return_value=1),
            SaveAs=Mock(return_value=1),
        )
        monkeypatch.setattr(
            "solidworks_mcp.adapters.pywin32_adapter.os.remove",
            lambda *_args, **_kwargs: (_ for _ in ()).throw(PermissionError("locked")),
        )
        failed_save_as = await adapter.save_file(str(target))
        assert failed_save_as.is_error
        assert "Failed to save as" in (failed_save_as.error or "")

        # SaveAs3 reports numeric success but file is still missing -> file-not-written error.
        adapter.currentModel = SimpleNamespace(SaveAs3=Mock(return_value=0))
        missing_output = await adapter.save_file(str(target))
        assert missing_output.is_error
        assert "File not written after save" in (missing_output.error or "")

        # Save3 raises; fallback Save returns non-success, but existing path means no-op success.
        existing = tmp_path / "existing.sldprt"
        existing.write_text("x", encoding="utf-8")
        adapter.currentModel = SimpleNamespace(
            Save3=Mock(side_effect=RuntimeError("Save3 unavailable")),
            Save=Mock(return_value=1),
            GetPathName=Mock(return_value=str(existing)),
        )
        no_op = await adapter.save_file()
        assert no_op.is_success

    @pytest.mark.asyncio
    async def test_feature_and_configuration_edge_paths(self, monkeypatch):
        """Cover list_features/list_configurations edge cases and guarded feature ops."""
        adapter = self._build_adapter(monkeypatch)

        # Guard branches on no active model.
        assert (await adapter.list_configurations()).is_error
        assert (
            await adapter.create_cut_extrude(
                SimpleNamespace(depth=1.0, draft_angle=0.0, reverse_direction=False)
            )
        ).is_error
        assert (await adapter.add_fillet(1.0, ["E1"])).is_error
        assert (await adapter.add_chamfer(1.0, ["E1"])).is_error
        assert (await adapter.rebuild_model()).is_error

        class _Feature:
            """Test suite for Feature."""

            def __init__(self, name, next_feature=None):
                """Test helper for init."""
                self.Name = name
                self._next = next_feature

            def IsSuppressed(self):
                """Test helper for IsSuppressed."""
                raise RuntimeError("fallback")

            def IsSuppressed2(self, *_args):
                """Test helper for IsSuppressed2."""
                return 1

            def GetTypeName2(self):
                """Test helper for GetTypeName2."""
                raise RuntimeError("unknown type")

            def GetNextFeature(self):
                """Test helper for GetNextFeature."""
                raise RuntimeError("walk break")

        dup = _Feature("Dup")
        adapter.currentModel = SimpleNamespace(
            FirstFeature=lambda: dup,
            FeatureManager=SimpleNamespace(
                GetFeatureCount=Mock(side_effect=RuntimeError("count fail"))
            ),
            FeatureByPositionReverse=Mock(side_effect=RuntimeError("reverse fail")),
        )
        listed = await adapter.list_features(include_suppressed=True)
        assert listed.is_success
        assert listed.data and listed.data[0]["type"] == "Unknown"

        # list_configurations callable/None/string/list branches.
        adapter.currentModel = SimpleNamespace(
            GetConfigurationNames=Mock(return_value=None)
        )
        assert (await adapter.list_configurations()).data == []
        adapter.currentModel = SimpleNamespace(GetConfigurationNames="Default")
        assert (await adapter.list_configurations()).data == ["Default"]
        adapter.currentModel = SimpleNamespace(GetConfigurationNames=["Default", "Alt"])
        assert (await adapter.list_configurations()).data == ["Default", "Alt"]

    @pytest.mark.asyncio
    async def test_title_template_and_document_type_fallbacks(self, monkeypatch):
        """Cover _read_model_title, _resolve_template_path, and _get_document_type fallback branches."""
        adapter = self._build_adapter(monkeypatch)

        class _ModelWithTitleProperty:
            """Test suite for ModelWithTitleProperty."""

            GetTitle = 123
            Title = "FromTitleProperty"

        class _ModelUntitled:
            """Test suite for ModelUntitled."""

            def GetTitle(self):
                """Test helper for GetTitle."""
                raise RuntimeError("title fail")

            Title = None

        assert (
            adapter._read_model_title(_ModelWithTitleProperty()) == "FromTitleProperty"
        )
        assert adapter._read_model_title(_ModelUntitled()) == "Untitled"

        adapter.swApp = SimpleNamespace(
            GetUserPreferenceStringValue=Mock(
                side_effect=lambda idx: {
                    8: "C:/Templates/Part.prtdot",
                    0: "C:/Templates/Backup.prtdot",
                }.get(idx, "")
            )
        )
        monkeypatch.setattr(
            "solidworks_mcp.adapters.pywin32_adapter.os.path.exists",
            lambda p: str(p).endswith("Part.prtdot"),
        )
        resolved = adapter._resolve_template_path([8, 0], ".prtdot")
        assert resolved and resolved.endswith("Part.prtdot")

        adapter.currentModel = None
        assert adapter._get_document_type() == "Unknown"

    @pytest.mark.asyncio
    async def test_create_part_and_assembly_no_template_paths(self, monkeypatch):
        """Cover create_part/create_assembly branches where native creators fail and no template exists."""
        adapter = self._build_adapter(monkeypatch)

        adapter.swApp = SimpleNamespace(
            NewPart=Mock(side_effect=RuntimeError("native part failed")),
            NewAssembly=Mock(side_effect=RuntimeError("native asm failed")),
            GetUserPreferenceStringValue=Mock(return_value=""),
            NewDocument=Mock(return_value=None),
        )

        # A blank template counts as none given.
        part_result = await adapter.create_part(template="  ")
        asm_result = await adapter.create_assembly()
        assert part_result.is_error
        assert "No part template configured" in (part_result.error or "")
        assert "pass template" in (part_result.error or "")
        assert asm_result.is_error
        assert "No assembly template configured" in (asm_result.error or "")

    @pytest.mark.asyncio
    async def test_create_documents_use_an_explicit_template(
        self, monkeypatch, tmp_path
    ):
        """An explicit template goes straight to NewDocument.

        Regression: create_part ignored ``template`` and failed with "No part
        template configured" on installs with no default template set, even
        when the caller named a usable .prtdot.
        """
        adapter = self._build_adapter(monkeypatch)
        part_t = tmp_path / "Part.PRTDOT"  # the extension check ignores case
        asm_t = tmp_path / "Asm.asmdot"
        drw_t = tmp_path / "Drw.drwdot"
        for template in (part_t, asm_t, drw_t):
            template.write_text("")
        new_document = Mock(return_value=SimpleNamespace(GetTitle=lambda: "Doc1"))
        adapter.swApp = SimpleNamespace(
            NewPart=Mock(),
            NewAssembly=Mock(),
            GetUserPreferenceStringValue=Mock(),
            NewDocument=new_document,
        )

        assert (await adapter.create_part(template=f" {part_t} ")).is_success
        assert (await adapter.create_assembly(template=str(asm_t))).is_success
        assert (await adapter.create_drawing(template=str(drw_t))).is_success

        assert new_document.call_args_list == [
            call(str(part_t), 0, 0, 0),
            call(str(asm_t), 0, 0, 0),
            call(str(drw_t), _io_module._SW_DWG_PAPERS_USER_DEFINED, 0.2794, 0.2159),
        ]
        adapter.swApp.NewPart.assert_not_called()
        adapter.swApp.NewAssembly.assert_not_called()
        adapter.swApp.GetUserPreferenceStringValue.assert_not_called()

    @pytest.mark.asyncio
    async def test_create_documents_report_a_bad_explicit_template(
        self, monkeypatch, tmp_path
    ):
        """A bad explicit template is an error, never a silent default."""
        adapter = self._build_adapter(monkeypatch)
        adapter.swApp = SimpleNamespace(
            NewPart=Mock(return_value=SimpleNamespace(GetTitle=lambda: "Part1")),
            NewAssembly=Mock(),
            NewDrawing2=Mock(return_value=SimpleNamespace(GetTitle=lambda: "D1")),
            GetUserPreferenceStringValue=Mock(return_value=""),
            NewDocument=Mock(return_value=None),
        )
        asm_t = tmp_path / "Asm.asmdot"
        part_t = tmp_path / "Part.prtdot"
        drw_t = tmp_path / "Drw.drwdot"
        for template in (asm_t, part_t, drw_t):
            template.write_text("")

        missing = await adapter.create_part(template=str(tmp_path / "Gone.prtdot"))
        assert missing.is_error
        assert "Template not found" in (missing.error or "")
        wrong_kind = await adapter.create_part(template=str(asm_t))
        assert wrong_kind.is_error
        assert "is not a .prtdot file" in (wrong_kind.error or "")
        adapter.swApp.NewDocument.assert_not_called()

        # SolidWorks refusing a valid template falls back to nothing.
        part = await adapter.create_part(template=str(part_t))
        asm = await adapter.create_assembly(template=str(asm_t))
        drw = await adapter.create_drawing(template=str(drw_t))
        assert "Failed to create new part from" in (part.error or "")
        assert "Failed to create new assembly from" in (asm.error or "")
        assert "Failed to create a drawing from" in (drw.error or "")
        adapter.swApp.NewPart.assert_not_called()
        adapter.swApp.NewAssembly.assert_not_called()
        adapter.swApp.NewDrawing2.assert_not_called()

    @pytest.mark.asyncio
    async def test_save_guard_non_numeric_success_and_rebuild_failure(
        self, monkeypatch
    ):
        """Cover save guard path, non-numeric Save3 success, and rebuild operation failure branch."""
        adapter = self._build_adapter(monkeypatch)

        no_model_save = await adapter.save_file()
        assert no_model_save.is_error

        adapter.currentModel = SimpleNamespace(
            Save3=Mock(return_value=object()),
            ForceRebuild3=Mock(return_value=False),
        )
        # non-numeric truthy value follows bool(value) branch in _is_success
        save_success = await adapter.save_file()
        assert save_success.is_success

        rebuild_fail = await adapter.rebuild_model()
        assert rebuild_fail.is_error
        assert "listed no failing feature" in (rebuild_fail.error or "")

    @pytest.mark.asyncio
    async def test_set_view_orientation_calls_show_named_view2(
        self, monkeypatch
    ) -> None:
        """_set_view_orientation should call ShowNamedView2 with correct constant."""
        adapter = self._build_adapter(monkeypatch)
        target_doc = SimpleNamespace(ShowNamedView2=Mock())
        adapter._set_view_orientation(target_doc, "front", 1)
        target_doc.ShowNamedView2.assert_called_once_with("", 1)

    @pytest.mark.asyncio
    async def test_set_view_orientation_logs_on_failure(
        self, monkeypatch, caplog
    ) -> None:
        """_set_view_orientation should log warning but not raise on exception."""
        adapter = self._build_adapter(monkeypatch)
        target_doc = SimpleNamespace(
            ShowNamedView2=Mock(side_effect=RuntimeError("COM error"))
        )
        adapter._set_view_orientation(target_doc, "front", 1)
        assert target_doc.ShowNamedView2.called

    @pytest.mark.asyncio
    async def test_zoom_to_fit_redraws_around_view_zoomtofit2(
        self, monkeypatch
    ) -> None:
        """_zoom_to_fit calls the real ViewZoomtofit2, between two redraws."""
        adapter = self._build_adapter(monkeypatch)
        calls: list[str] = []
        target_doc = SimpleNamespace(
            GraphicsRedraw2=lambda: calls.append("redraw"),
            ViewZoomtofit2=lambda: calls.append("zoom2"),
            ViewZoomtofit=lambda: calls.append("zoom"),
        )
        adapter._zoom_to_fit(target_doc)
        assert calls == ["redraw", "zoom2", "redraw"]

    @pytest.mark.asyncio
    async def test_zoom_to_fit_falls_back_to_view_zoomtofit(self, monkeypatch) -> None:
        """_zoom_to_fit falls back to ViewZoomtofit when the 2 variant fails."""
        adapter = self._build_adapter(monkeypatch)
        target_doc = SimpleNamespace(
            GraphicsRedraw2=Mock(),
            ViewZoomtofit2=Mock(side_effect=RuntimeError("COM error")),
            ViewZoomtofit=Mock(),
        )
        adapter._zoom_to_fit(target_doc)
        target_doc.ViewZoomtofit.assert_called_once()
        assert target_doc.GraphicsRedraw2.call_count == 2

    @pytest.mark.asyncio
    async def test_zoom_to_fit_both_fail_logs_warning(self, monkeypatch) -> None:
        """_zoom_to_fit should not raise if both zoom methods fail."""
        adapter = self._build_adapter(monkeypatch)
        target_doc = SimpleNamespace(
            ViewZoomtofit2=Mock(side_effect=RuntimeError("COM error")),
            ViewZoomtofit=Mock(side_effect=RuntimeError("COM error")),
        )
        adapter._zoom_to_fit(target_doc)
        assert target_doc.ViewZoomtofit.called

    @pytest.mark.asyncio
    async def test_save_screenshot_with_saveas3_success(
        self, monkeypatch, tmp_path
    ) -> None:
        """_save_screenshot_with_saveas3 should return silently when file created."""
        adapter = self._build_adapter(monkeypatch)
        test_file = tmp_path / "test.png"
        test_file.touch()
        target_doc = SimpleNamespace(SaveAs3=Mock())
        adapter._save_screenshot_with_saveas3(target_doc, str(test_file))
        target_doc.SaveAs3.assert_called_once_with(str(test_file), 0, 2)

    @pytest.mark.asyncio
    async def test_save_screenshot_with_saveas3_file_not_created(
        self, monkeypatch
    ) -> None:
        """_save_screenshot_with_saveas3 should raise if SaveAs3 doesn't create file."""
        adapter = self._build_adapter(monkeypatch)
        target_doc = SimpleNamespace(SaveAs3=Mock())
        with pytest.raises(RuntimeError) as exc_info:
            adapter._save_screenshot_with_saveas3(target_doc, "/nonexistent/file.png")
        assert "All screenshot methods failed" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_save_screenshot_with_saveas3_raises(self, monkeypatch) -> None:
        """_save_screenshot_with_saveas3 should raise if SaveAs3 raises."""
        adapter = self._build_adapter(monkeypatch)
        target_doc = SimpleNamespace(
            SaveAs3=Mock(side_effect=RuntimeError("COM SaveAs3 error"))
        )
        with pytest.raises(RuntimeError) as exc_info:
            adapter._save_screenshot_with_saveas3(target_doc, "/path/file.png")
        assert "All screenshot methods failed" in str(exc_info.value)

    def test_invoke_run_macro2_tuple_success(self, monkeypatch) -> None:
        """_invoke_run_macro2 returns dict when RunMacro2 returns (True, 0) tuple."""
        adapter = self._build_adapter(monkeypatch)
        adapter.swApp = SimpleNamespace(RunMacro2=Mock(return_value=(True, 0)))
        result = adapter._invoke_run_macro2("/macros/test.swp", "TestModule", "main")
        assert result["macro_path"] == "/macros/test.swp"
        assert result["module_name"] == "TestModule"
        assert result["errors"] == 0

    def test_invoke_run_macro2_bool_success(self, monkeypatch) -> None:
        """_invoke_run_macro2 handles scalar True return (non-tuple)."""
        adapter = self._build_adapter(monkeypatch)
        adapter.swApp = SimpleNamespace(RunMacro2=Mock(return_value=True))
        result = adapter._invoke_run_macro2("/macros/test.swp", "TestModule", "main")
        assert result["errors"] == 0

    def test_invoke_run_macro2_tuple_failure_raises(self, monkeypatch) -> None:
        """_invoke_run_macro2 raises SolidWorksMCPError when RunMacro2 returns (False, 5)."""
        adapter = self._build_adapter(monkeypatch)
        adapter.swApp = SimpleNamespace(RunMacro2=Mock(return_value=(False, 5)))
        with pytest.raises(SolidWorksMCPError):
            adapter._invoke_run_macro2("/macros/test.swp", "TestModule", "main")

    def test_invoke_run_macro2_bool_failure_raises(self, monkeypatch) -> None:
        """_invoke_run_macro2 raises SolidWorksMCPError when RunMacro2 returns False."""
        adapter = self._build_adapter(monkeypatch)
        adapter.swApp = SimpleNamespace(RunMacro2=Mock(return_value=False))
        with pytest.raises(SolidWorksMCPError):
            adapter._invoke_run_macro2("/macros/test.swp", "TestModule", "main")

    def test_invoke_run_macro2_passes_byref_retval(self, monkeypatch) -> None:
        """Regression (issue #91): RunMacro2's nRetval is a ByRef Long. Passing
        a plain int raises DISP_E_TYPEMISMATCH at arg index 5, so a 5th arg
        must always be supplied (VARIANT on Windows, int on the mocked path)."""
        adapter = self._build_adapter(monkeypatch)
        run = Mock(return_value=True)
        adapter.swApp = SimpleNamespace(RunMacro2=run)

        adapter._invoke_run_macro2("/macros/test.swp", "TestModule", "main")

        call = run.call_args
        assert call.args[:4] == ("/macros/test.swp", "TestModule", "main", 0)
        assert len(call.args) == 5

    def test_invoke_run_macro2_names_the_error_code(self, monkeypatch) -> None:
        """A RunMacro2 failure reports the swRunMacroError_e name, not a bare int
        (issue #91 follow-up: errors=22 -> 'Invalidindex')."""
        adapter = self._build_adapter(monkeypatch)
        adapter.swApp = SimpleNamespace(RunMacro2=Mock(return_value=(False, 22)))
        with pytest.raises(SolidWorksMCPError) as excinfo:
            adapter._invoke_run_macro2("/macros/x.swp", "wrongmod", "main")
        msg = str(excinfo.value)
        assert "22 (Invalidindex)" in msg
        assert "proc='main'" in msg

    @pytest.mark.asyncio
    async def test_close_model_reads_get_title_property_style(
        self, monkeypatch
    ) -> None:
        """Regression (issue #91): currentModel can be an unflagged dispatch
        where GetTitle resolves property-style to a str. close_model must read
        it through _get_attr_or_call, not call the returned string."""
        adapter = self._build_adapter(monkeypatch)
        close_doc = Mock()
        adapter.swApp = SimpleNamespace(CloseDoc=close_doc)
        adapter.currentModel = SimpleNamespace(GetTitle="wifi_box_snapfit")

        result = await adapter.close_model(save=False)

        assert result.is_success
        close_doc.assert_called_once_with("wifi_box_snapfit")
        assert adapter.currentModel is None

    @pytest.mark.asyncio
    async def test_close_model_twice_closes_the_document_solidworks_activated(
        self, monkeypatch
    ) -> None:
        """Seen on SolidWorks 2026: after one close, SolidWorks makes another
        open document active. The next close closes that one, instead of
        failing with "No active model to close"."""
        adapter = self._build_adapter(monkeypatch)
        app = SimpleNamespace(CloseDoc=Mock(), ActiveDoc=None)
        adapter.swApp = app
        adapter.currentModel = SimpleNamespace(GetTitle="asm.SLDASM")

        first = await adapter.close_model(save=False)
        app.ActiveDoc = SimpleNamespace(GetTitle="plate.SLDPRT")
        second = await adapter.close_model(save=False)
        app.ActiveDoc = None
        third = await adapter.close_model(save=False)

        assert first.is_success and second.is_success
        assert [c.args[0] for c in app.CloseDoc.call_args_list] == [
            "asm.SLDASM",
            "plate.SLDPRT",
        ]
        assert third.status.name == "WARNING"

    @pytest.mark.asyncio
    async def test_close_model_save_reads_save_property_style(
        self, monkeypatch
    ) -> None:
        """save=True path also reaches Save through _get_attr_or_call (issue #91)."""
        adapter = self._build_adapter(monkeypatch)
        saved = Mock()
        adapter.swApp = SimpleNamespace(CloseDoc=Mock())
        adapter.currentModel = SimpleNamespace(GetTitle="Part1", Save=saved)

        result = await adapter.close_model(save=True)

        assert result.is_success
        saved.assert_called_once()

    @pytest.mark.asyncio
    async def test_open_model_activates_opened_document(self, monkeypatch) -> None:
        """Regression (issue #91): open_model must ActivateDoc3 the freshly
        opened document. OpenDoc6 with swOpenDocOptions_Silent opens the file
        but leaves the previously focused document active, so without this
        every later tool call targets the wrong document."""
        # The paths are made up; open_model now checks the file exists.
        monkeypatch.setattr(_io_module.os.path, "isfile", lambda _p: True)
        adapter = self._build_adapter(monkeypatch)

        opened_doc = SimpleNamespace(
            GetTitle=Mock(return_value="snapfit.SLDPRT"),
            GetActiveConfiguration=Mock(return_value=None),
            GetSaveTime=Mock(return_value="now"),
        )
        activated_doc = SimpleNamespace(
            GetTitle=Mock(return_value="snapfit.SLDPRT"),
            GetActiveConfiguration=Mock(return_value=None),
            GetSaveTime=Mock(return_value="now"),
        )
        activate = Mock(return_value=activated_doc)
        adapter.swApp = SimpleNamespace(
            OpenDoc6=Mock(return_value=opened_doc),
            ActivateDoc3=activate,
        )

        result = await adapter.open_model("C:/parts/snapfit.SLDPRT")

        assert result.is_success
        # ActivateDoc3 takes the titlebar name, not the path.
        assert activate.call_args.args[0] == "snapfit.SLDPRT"
        assert adapter.currentModel is activated_doc

    @pytest.mark.asyncio
    async def test_export_image_returns_error_without_connection(
        self, monkeypatch
    ) -> None:
        """export_image should validate currentModel and swApp preconditions."""
        adapter = self._build_adapter(monkeypatch)

        no_model = await adapter.export_image({"file_path": "C:/tmp/out.png"})
        assert no_model.is_error
        assert no_model.error == "No active model"

        adapter.currentModel = SimpleNamespace()
        adapter.swApp = None
        no_sw = await adapter.export_image({"file_path": "C:/tmp/out.png"})
        assert no_sw.is_error
        assert no_sw.error == "SolidWorks not connected"

    @pytest.mark.asyncio
    async def test_export_image_success_with_orientation(
        self, monkeypatch, tmp_path
    ) -> None:
        """export_image should set orientation and persist an image on success."""
        adapter = self._build_adapter(monkeypatch)
        output_file = tmp_path / "shot.png"

        def _save_bmp(path, width, height):
            _write_bmp(path, width, height)
            return True

        target_doc = SimpleNamespace(
            SaveBMP=Mock(side_effect=_save_bmp),
            ShowNamedView2=Mock(),
            ViewZoomtofit2=Mock(),
            GetTitle=Mock(return_value="shot.SLDPRT"),
            GetPathName=Mock(return_value=""),
        )
        adapter.currentModel = target_doc
        adapter.swApp = SimpleNamespace(
            ActiveDoc=target_doc,
            Frame=SimpleNamespace(SetFocus=Mock()),
            ActivateDoc3=Mock(return_value=target_doc),
        )

        result = await adapter.export_image(
            {
                "file_path": str(output_file),
                "view_orientation": "front",
                "width": 640,
                "height": 480,
            }
        )

        assert result.is_success
        assert result.data["file_path"] == str(output_file)
        assert result.data["format"] == "PNG"
        assert result.data["dimensions"] == "640x480"
        assert result.data["requested_dimensions"] == "640x480"
        assert result.data["view"] == "front"
        assert output_file.read_bytes().startswith(b"\x89PNG")
        assert not (tmp_path / "shot.sizing.bmp").exists()
        target_doc.SaveBMP.assert_called_once_with(
            str(tmp_path / "shot.sizing.bmp"), 640, 480
        )
        target_doc.ShowNamedView2.assert_called_once_with("", 1)
        target_doc.ViewZoomtofit2.assert_called_once()
        adapter.swApp.ActivateDoc3.assert_called_once()
        assert adapter.swApp.ActivateDoc3.call_args[0][0] == "shot.SLDPRT"

    def test_prepare_stl_export_data_paths(self, monkeypatch) -> None:
        """_prepare_stl_export_data should handle missing app, missing data, and success."""
        adapter = self._build_adapter(monkeypatch)

        adapter.swApp = None
        assert adapter._prepare_stl_export_data() is None

        adapter.swApp = SimpleNamespace(GetExportFileData=Mock(return_value=None))
        assert adapter._prepare_stl_export_data() is None

        stl_data = SimpleNamespace(Merge=False, ExportBodiesAs=1)
        adapter.swApp = SimpleNamespace(GetExportFileData=Mock(return_value=stl_data))
        result = adapter._prepare_stl_export_data()
        assert result is stl_data
        assert stl_data.Merge is True
        assert stl_data.ExportBodiesAs == 0

    def test_save_stl_with_extension_passes_eight_arguments(
        self, monkeypatch, tmp_path
    ) -> None:
        """SaveAs2 gets its eight arguments, the export data included, once.

        The last two are the by-reference ``Errors`` and ``Warnings``; leaving
        ``Warnings`` out failed live with "Parameter not optional".
        """
        adapter = self._build_adapter(monkeypatch)
        out_file = tmp_path / "out.stl"
        stl_data = object()

        def _saveas2(path, *_args):
            out_file.write_text("solid", encoding="utf-8")
            return True

        extension = SimpleNamespace(SaveAs2=Mock(side_effect=_saveas2))
        saved = adapter._save_stl_with_extension(extension, stl_data, str(out_file))

        assert saved is True
        extension.SaveAs2.assert_called_once()
        args = extension.SaveAs2.call_args.args
        assert len(args) == 8
        assert args[:6] == (str(out_file), 0, 2, stl_data, "", False)

    def test_save_stl_with_extension_without_export_data_passes_a_null(
        self, monkeypatch, tmp_path
    ) -> None:
        """No ISTLExportData: ExportData is the VT_DISPATCH null, never None."""
        adapter = self._build_adapter(monkeypatch)
        extension = SimpleNamespace(SaveAs2=Mock(return_value=True))

        saved = adapter._save_stl_with_extension(
            extension, None, str(tmp_path / "never.stl")
        )

        assert saved is False  # SaveAs2 said True but wrote nothing
        assert extension.SaveAs2.call_args.args[3] is not None

    def test_save_stl_with_extension_returns_false_on_failure(
        self, monkeypatch
    ) -> None:
        """_save_stl_with_extension should return False when SaveAs2 keeps failing."""
        adapter = self._build_adapter(monkeypatch)
        extension = SimpleNamespace(SaveAs2=Mock(side_effect=RuntimeError("fail")))

        saved = adapter._save_stl_with_extension(
            extension, object(), "C:/tmp/missing.stl"
        )

        assert saved is False

    def test_save_stl_with_fallback_raises_when_file_not_created(
        self, monkeypatch
    ) -> None:
        """_save_stl_with_fallback should raise when SaveAs3 does not create output."""
        adapter = self._build_adapter(monkeypatch)
        target_doc = SimpleNamespace(SaveAs3=Mock(return_value=False))

        with pytest.raises(Exception, match="STL export failed"):
            adapter._save_stl_with_fallback(target_doc, "C:/tmp/missing.stl")

    @pytest.mark.asyncio
    async def test_execute_macro_returns_error_without_macro_path(
        self, monkeypatch
    ) -> None:
        """execute_macro should error when neither macro_path nor macro_file is provided."""
        adapter = self._build_adapter(monkeypatch)
        result = await adapter.execute_macro({})
        assert result.is_error
        assert result.error == "No macro_path provided"

    @pytest.mark.asyncio
    async def test_execute_macro_returns_error_when_file_missing(
        self, monkeypatch
    ) -> None:
        """execute_macro should error when macro file path does not exist."""
        adapter = self._build_adapter(monkeypatch)
        result = await adapter.execute_macro({"macro_path": "C:/missing/not_found.swp"})
        assert result.is_error
        assert "Macro file not found" in (result.error or "")

    @pytest.mark.asyncio
    async def test_execute_macro_success_with_macro_file_alias(
        self, monkeypatch, tmp_path
    ) -> None:
        """execute_macro should accept macro_file alias and parse module name from file."""
        adapter = self._build_adapter(monkeypatch)
        adapter.swApp = SimpleNamespace(RunMacro2=Mock(return_value=(True, 0)))

        macro_file = tmp_path / "my_macro.swp"
        macro_file.write_text('Attribute VB_Name = "MyMacroModule"\n', encoding="utf-8")

        result = await adapter.execute_macro(
            {
                "macro_file": str(macro_file),
                "proc_name": "main",
            }
        )

        assert result.is_success
        assert result.data["macro_path"] == str(macro_file)
        assert result.data["module_name"] == "MyMacroModule"
        assert result.data["errors"] == 0
        call = adapter.swApp.RunMacro2.call_args
        assert call.args[:4] == (str(macro_file), "MyMacroModule", "main", 0)
        # 5th arg is the ByRef Long retval out-param (VARIANT on Windows,
        # plain int on the mocked CI path).
        assert len(call.args) == 5

    @pytest.mark.asyncio
    async def test_export_file_stl_errors_when_extension_missing(
        self, monkeypatch, tmp_path
    ) -> None:
        """export_file should fail STL export when target document has no Extension."""
        adapter = self._build_adapter(monkeypatch)
        out_file = tmp_path / "missing_ext.stl"

        target_doc = SimpleNamespace(
            ResolveAllLightweightComponents=Mock(),
            Extension=None,
        )
        adapter.currentModel = target_doc
        adapter.swApp = SimpleNamespace(ActiveDoc=target_doc)

        result = await adapter.export_file(str(out_file), "stl")
        assert result.is_error
        assert "No Extension object available for STL export" in (result.error or "")

    @pytest.mark.asyncio
    async def test_export_file_stl_success_via_extension_path(
        self, monkeypatch, tmp_path
    ) -> None:
        """export_file should complete STL export when SaveAs2 path succeeds."""
        adapter = self._build_adapter(monkeypatch)
        out_file = tmp_path / "ok_ext.stl"

        extension = SimpleNamespace(SaveAs2=Mock())
        target_doc = SimpleNamespace(
            ResolveAllLightweightComponents=Mock(),
            Extension=extension,
            SaveAs3=Mock(),
        )
        adapter.currentModel = target_doc
        adapter.swApp = SimpleNamespace(ActiveDoc=target_doc)

        monkeypatch.setattr(
            adapter,
            "_prepare_stl_export_data",
            Mock(return_value=SimpleNamespace(Merge=True, ExportBodiesAs=0)),
        )
        monkeypatch.setattr(
            adapter, "_save_stl_with_extension", Mock(return_value=True)
        )
        monkeypatch.setattr(adapter, "_save_stl_with_fallback", Mock())

        result = await adapter.export_file(str(out_file), "stl")

        assert result.is_success
        assert result.data is None
        target_doc.ResolveAllLightweightComponents.assert_called_once_with(True)
        adapter._save_stl_with_extension.assert_called_once()
        adapter._save_stl_with_fallback.assert_not_called()

    @pytest.mark.asyncio
    async def test_export_file_stl_falls_back_to_saveas3(
        self, monkeypatch, tmp_path
    ) -> None:
        """export_file should use _save_stl_with_fallback when SaveAs2 path fails."""
        adapter = self._build_adapter(monkeypatch)
        out_file = tmp_path / "fallback_ok.stl"

        extension = SimpleNamespace(SaveAs2=Mock())
        target_doc = SimpleNamespace(
            ResolveAllLightweightComponents=Mock(),
            Extension=extension,
            SaveAs3=Mock(),
        )
        adapter.currentModel = target_doc
        adapter.swApp = SimpleNamespace(ActiveDoc=target_doc)

        monkeypatch.setattr(
            adapter,
            "_prepare_stl_export_data",
            Mock(return_value=SimpleNamespace(Merge=True, ExportBodiesAs=0)),
        )
        monkeypatch.setattr(
            adapter, "_save_stl_with_extension", Mock(return_value=False)
        )
        monkeypatch.setattr(adapter, "_save_stl_with_fallback", Mock(return_value=None))

        result = await adapter.export_file(str(out_file), "stl")

        assert result.is_success
        assert result.data == {"warning": STL_OPTIONS_NOT_APPLIED}
        adapter._save_stl_with_extension.assert_called_once()
        adapter._save_stl_with_fallback.assert_called_once_with(
            target_doc, str(out_file)
        )

    @pytest.mark.asyncio
    async def test_export_file_non_stl_accepts_false_when_file_written(
        self, monkeypatch, tmp_path
    ) -> None:
        """export_file should succeed if SaveAs3 is False but output file exists."""
        adapter = self._build_adapter(monkeypatch)
        out_file = tmp_path / "out.step"

        def _saveas3(path, *_args):
            out_file.write_text("ok", encoding="utf-8")
            return False

        target_doc = SimpleNamespace(SaveAs3=Mock(side_effect=_saveas3))
        adapter.currentModel = target_doc
        adapter.swApp = SimpleNamespace(ActiveDoc=target_doc)

        result = await adapter.export_file(str(out_file), "step")

        assert result.is_success
        target_doc.SaveAs3.assert_called_once()

    def test_save_stl_with_fallback_succeeds_when_file_exists(
        self, monkeypatch, tmp_path
    ) -> None:
        """_save_stl_with_fallback should return cleanly when output exists after SaveAs3."""
        adapter = self._build_adapter(monkeypatch)
        out_file = tmp_path / "fallback_success.stl"

        def _saveas3(path, *_args):
            out_file.write_text("solid", encoding="utf-8")
            return True

        target_doc = SimpleNamespace(SaveAs3=Mock(side_effect=_saveas3))

        adapter._save_stl_with_fallback(target_doc, str(out_file))
        target_doc.SaveAs3.assert_called_once_with(str(out_file), 0, 2)

    def test_save_stl_with_fallback_swallows_saveas3_error_if_file_exists(
        self, monkeypatch, tmp_path
    ) -> None:
        """_save_stl_with_fallback should not raise when SaveAs3 errors but file is present."""
        adapter = self._build_adapter(monkeypatch)
        out_file = tmp_path / "already_exists.stl"
        out_file.write_text("solid", encoding="utf-8")
        target_doc = SimpleNamespace(SaveAs3=Mock(side_effect=RuntimeError("COM fail")))

        adapter._save_stl_with_fallback(target_doc, str(out_file))
        target_doc.SaveAs3.assert_called_once_with(str(out_file), 0, 2)

    @pytest.mark.asyncio
    async def test_export_file_returns_error_without_active_model(
        self, monkeypatch
    ) -> None:
        """export_file should return a guard error when currentModel is missing."""
        adapter = self._build_adapter(monkeypatch)

        result = await adapter.export_file("C:/tmp/out.step", "step")

        assert result.is_error
        assert result.error == "No active model"

    @pytest.mark.asyncio
    async def test_dimension_methods_return_error_without_active_model(
        self, monkeypatch
    ) -> None:
        """get_dimension/set_dimension should guard when there is no current model."""
        adapter = self._build_adapter(monkeypatch)

        get_result = await adapter.get_dimension("D1@Sketch1")
        set_result = await adapter.set_dimension("D1@Sketch1", 12.5)

        assert get_result.is_error
        assert get_result.error == "No active model"
        assert set_result.is_error
        assert set_result.error == "No active model"

    @pytest.mark.asyncio
    async def test_save_file_raises_when_save3_none_and_save_missing(
        self, monkeypatch
    ) -> None:
        """save_file should error when Save3 returns None and no Save fallback exists."""
        adapter = self._build_adapter(monkeypatch)
        adapter.currentModel = SimpleNamespace(
            Save3=Mock(return_value=None),
            GetPathName=Mock(return_value=""),
        )

        result = await adapter.save_file()

        assert result.is_error
        assert "Failed to save file" in (result.error or "")

    @pytest.mark.asyncio
    async def test_model_info_and_list_features_return_error_without_model(
        self, monkeypatch
    ) -> None:
        """get_model_info/list_features should return guard errors when model is absent."""
        adapter = self._build_adapter(monkeypatch)

        info_result = await adapter.get_model_info()
        list_result = await adapter.list_features()

        assert info_result.is_error
        assert info_result.error == "No active model"
        assert list_result.is_error
        assert list_result.error == "No active model"

    @pytest.mark.asyncio
    async def test_get_model_info_syncs_currentmodel_from_active_doc(
        self, monkeypatch
    ) -> None:
        """get_model_info should resync currentModel to swApp.ActiveDoc.

        Regression coverage for the live-readback fix: a stale currentModel
        pointer (e.g. from a prior document) must not shadow whatever
        document is actually active in SolidWorks right now.
        """
        adapter = self._build_adapter(monkeypatch)

        active_doc = SimpleNamespace(
            GetTitle=Mock(return_value="LiveActive.sldprt"),
            GetPathName=Mock(return_value="C:/parts/LiveActive.sldprt"),
            GetType=Mock(return_value=1),
            GetSaveFlag=Mock(return_value=False),
            GetRebuildStatus=Mock(return_value=0),
            GetActiveConfiguration=None,
            FeatureManager=SimpleNamespace(GetFeatureCount=Mock(return_value=3)),
        )
        adapter.swApp = SimpleNamespace(ActiveDoc=active_doc)
        # A stale reference from a previously-open document.
        adapter.currentModel = SimpleNamespace(
            GetTitle=Mock(return_value="Stale.sldprt")
        )

        result = await adapter.get_model_info()

        assert result.is_success
        assert result.data["title"] == "LiveActive.sldprt"
        assert result.data["path"] == "C:/parts/LiveActive.sldprt"
        assert adapter.currentModel is active_doc

    @pytest.mark.asyncio
    async def test_connect_and_document_creation_not_connected_paths(
        self, monkeypatch
    ) -> None:
        """Cover connection/document creation branches when COM app is missing."""
        adapter = self._build_adapter(monkeypatch)

        adapter.swApp = None
        assert adapter._resolve_template_path([8, 0], ".prtdot") is None

        adapter.currentModel = SimpleNamespace(GetTitle=Mock(return_value="Part1"))
        close_result = await adapter.close_model()
        assert close_result.is_error
        assert "not connected" in (close_result.error or "").lower()

        monkeypatch.setattr(adapter, "is_connected", lambda: True)
        adapter.swApp = None
        part_result = await adapter.create_part()
        assembly_result = await adapter.create_assembly()
        drawing_result = await adapter.create_drawing()
        assert part_result.is_error
        assert assembly_result.is_error
        assert drawing_result.is_error
        assert "not connected" in (part_result.error or "").lower()
        assert "not connected" in (assembly_result.error or "").lower()
        assert "not connected" in (drawing_result.error or "").lower()

    @pytest.mark.asyncio
    async def test_export_image_and_stl_prep_failure_paths(
        self, monkeypatch, tmp_path
    ) -> None:
        """Cover export_image all-methods-failed and STL export-data exception branch."""
        adapter = self._build_adapter(monkeypatch)
        adapter.currentModel = SimpleNamespace()
        adapter.swApp = SimpleNamespace(
            ActiveDoc=None,
            Frame=SimpleNamespace(SetFocus=Mock()),
        )

        monkeypatch.setattr(
            adapter,
            "_save_screenshot_sized",
            lambda *_args, **_kwargs: False,
        )
        monkeypatch.setattr(
            adapter,
            "_save_screenshot_with_saveas3",
            lambda *_args, **_kwargs: None,
        )

        failed = await adapter.export_image(
            {
                "file_path": str(tmp_path / "never-created.png"),
                "orientation": "current",
                "width": 800,
                "height": 600,
            }
        )
        assert failed.is_error
        assert "All screenshot methods produced no output" in (failed.error or "")

        adapter.swApp = SimpleNamespace(
            GetExportFileData=Mock(side_effect=RuntimeError("COM failure"))
        )
        assert adapter._prepare_stl_export_data() is None

    @pytest.mark.asyncio
    async def test_set_dimension_setvalue_failure_branch(self, monkeypatch) -> None:
        """set_dimension should report error when SetValue3 returns False."""
        adapter = self._build_adapter(monkeypatch)
        adapter.currentModel = SimpleNamespace(
            Parameter=Mock(
                return_value=SimpleNamespace(SetValue3=Mock(return_value=False))
            )
        )

        result = await adapter.set_dimension("D1@Sketch1", 10.0)
        assert result.is_error
        assert "Failed to set dimension" in (result.error or "")

    @pytest.mark.parametrize(
        "select4_result,select2_result,select_result,expected",
        [
            (True, False, False, True),
            (False, True, False, True),
            (False, False, True, True),
            (False, False, False, False),
        ],
    )
    def test_sketch_geometry_select_entity_variants(
        self, monkeypatch, select4_result, select2_result, select_result, expected
    ) -> None:
        """select_entity should follow Select4 -> Select2 -> Select fallback order."""
        adapter = self._build_adapter(monkeypatch)
        entity = SimpleNamespace(
            Select4=Mock(return_value=select4_result),
            Select2=Mock(return_value=select2_result),
            Select=Mock(return_value=select_result),
        )
        assert adapter._select_sketch_entity(entity, append=False) is expected

    def test_sketch_geometry_set_display_dimension_value_fallbacks(
        self, monkeypatch
    ) -> None:
        """set_display_dimension_value should use SetSystemValue3, then SetSystemValue2, then SystemValue."""
        adapter = self._build_adapter(monkeypatch)

        dim3 = SimpleNamespace(
            SetSystemValue3=Mock(return_value=True),
            SetSystemValue2=Mock(return_value=True),
        )
        display3 = SimpleNamespace(
            GetDimension2=Mock(return_value=dim3), GetDimension=Mock(return_value=None)
        )
        adapter._set_display_dimension_value(display3, 12.0)
        dim3.SetSystemValue3.assert_called_once()

        dim2 = SimpleNamespace(
            SetSystemValue3=Mock(side_effect=RuntimeError("no v3")),
            SetSystemValue2=Mock(return_value=True),
        )
        display2 = SimpleNamespace(
            GetDimension2=Mock(return_value=dim2), GetDimension=Mock(return_value=None)
        )
        adapter._set_display_dimension_value(display2, 13.0)
        dim2.SetSystemValue2.assert_called_once()

        dim1 = SimpleNamespace(
            SetSystemValue3=Mock(side_effect=RuntimeError("no v3")),
            SetSystemValue2=Mock(side_effect=RuntimeError("no v2")),
            SystemValue=None,
        )
        display1 = SimpleNamespace(
            GetDimension2=Mock(return_value=dim1), GetDimension=Mock(return_value=None)
        )
        adapter._set_display_dimension_value(display1, 14.0)
        assert dim1.SystemValue == pytest.approx(0.014)

    @pytest.mark.parametrize(
        "point_obj,expected",
        [
            (None, None),
            (SimpleNamespace(X=1.0, Y=2.0, Z=3.0), (1.0, 2.0, 3.0)),
            (SimpleNamespace(GetCoords=lambda: [4.0, 5.0, 6.0]), (4.0, 5.0, 6.0)),
            (SimpleNamespace(GetCoords=lambda: [1.0, 2.0]), None),
        ],
    )
    def test_sketch_geometry_point_xyz_variants(
        self, monkeypatch, point_obj, expected
    ) -> None:
        """point_xyz should support direct XYZ, GetCoords fallback, and invalid payloads."""
        adapter = self._build_adapter(monkeypatch)
        assert adapter._sketch_geometry.point_xyz(point_obj) == expected

    @pytest.mark.parametrize(
        "mode,expected", [("setcoords", True), ("setcoords2", True), ("none", False)]
    )
    def test_sketch_geometry_set_point_xyz_variants(
        self, monkeypatch, mode, expected
    ) -> None:
        """set_point_xyz should try SetCoords then SetCoords2 and return False on full failure."""
        adapter = self._build_adapter(monkeypatch)

        if mode == "setcoords":
            point = SimpleNamespace(
                SetCoords=Mock(return_value=True), SetCoords2=Mock(return_value=True)
            )
        elif mode == "setcoords2":
            point = SimpleNamespace(
                SetCoords=Mock(side_effect=RuntimeError("no setcoords")),
                SetCoords2=Mock(return_value=True),
            )
        else:
            point = SimpleNamespace(
                SetCoords=Mock(side_effect=RuntimeError("no setcoords")),
                SetCoords2=Mock(side_effect=RuntimeError("no setcoords2")),
            )

        assert adapter._sketch_geometry.set_point_xyz(point, 1.0, 2.0, 3.0) is expected

    def test_sketch_geometry_segment_vertex_and_placement_paths(
        self, monkeypatch
    ) -> None:
        """Sketch geometry helpers should cover endpoint parsing, shared vertices, and placement edge cases."""
        adapter = self._build_adapter(monkeypatch)
        service = adapter._sketch_geometry

        segment = SimpleNamespace(
            GetStartPoint=(0.0, 0.0, 0.0), GetEndPoint=(10.0, 0.0, 0.0)
        )
        assert service.read_segment_endpoints(segment) == (
            (0.0, 0.0, 0.0),
            (10.0, 0.0, 0.0),
        )
        assert service.segment_point_objects(
            SimpleNamespace(GetStartPoint2="p1", GetEndPoint2="p2")
        ) == ("p1", "p2")

        shared_p = SimpleNamespace(X=0.0, Y=0.0, Z=0.0)
        other_p = SimpleNamespace(X=1.0, Y=0.0, Z=0.0)
        e1 = SimpleNamespace(GetStartPoint2=shared_p, GetEndPoint2=other_p)
        e2 = SimpleNamespace(
            GetStartPoint2=shared_p, GetEndPoint2=SimpleNamespace(X=0.0, Y=1.0, Z=0.0)
        )
        shared = service.shared_segment_vertex(e1, e2)
        assert shared is not None

        assert (
            service.smart_dimension_direction(1.0, 0.1)
            == adapter.constants["swSmartDimensionDirectionRight"]
        )
        assert (
            service.smart_dimension_direction(-1.0, 0.0)
            == adapter.constants["swSmartDimensionDirectionLeft"]
        )
        assert (
            service.smart_dimension_direction(0.0, 1.0)
            == adapter.constants["swSmartDimensionDirectionUp"]
        )

        assert (
            service.single_line_dimension_placement(
                SimpleNamespace(
                    GetStartPoint=(0.0, 0.0, 0.0), GetEndPoint=(0.0, 0.0, 0.0)
                )
            )
            is None
        )
        placement = service.single_line_dimension_placement(segment)
        assert placement is not None

        assert (
            service.angular_dimension_placement(
                segment,
                SimpleNamespace(
                    GetStartPoint=(20.0, 0.0, 0.0), GetEndPoint=(30.0, 0.0, 0.0)
                ),
            )
            is None
        )
        angle_ok = service.angular_dimension_placement(
            SimpleNamespace(
                GetStartPoint=(0.0, 0.0, 0.0), GetEndPoint=(10.0, 0.0, 0.0)
            ),
            SimpleNamespace(
                GetStartPoint=(0.0, 0.0, 0.0), GetEndPoint=(0.0, 10.0, 0.0)
            ),
        )
        assert angle_ok is not None

    @pytest.mark.parametrize(
        "current_path,current_title,active_path,active_title,expect_active",
        [
            (None, None, "C:/a.sldprt", "A", False),
            ("C:/a.sldprt", "A", "C:/a.sldprt", "B", True),
            (None, "A", None, "A", True),
            ("C:/a.sldprt", "A", "C:/b.sldprt", "A", False),
        ],
    )
    def test_document_routing_identity_and_resolution_variants(
        self,
        monkeypatch,
        current_path,
        current_title,
        active_path,
        active_title,
        expect_active,
    ) -> None:
        """Document routing should pick active or current model based on identity/path/title policy."""
        adapter = self._build_adapter(monkeypatch)

        def _doc(path, title):
            return SimpleNamespace(
                GetPathName=(lambda: path) if path is not None else (lambda: ""),
                GetTitle=(lambda: title) if title is not None else (lambda: ""),
            )

        current_doc = _doc(current_path, current_title)
        active_doc = _doc(active_path, active_title)
        adapter.currentModel = current_doc
        adapter.swApp = SimpleNamespace(ActiveDoc=active_doc)

        resolved = adapter._resolve_export_target_doc()
        assert (resolved is active_doc) is expect_active

        path_value, title_value = adapter._document_identity(current_doc)
        if current_path:
            assert path_value is not None
        if current_title:
            assert title_value == current_title

    def test_pywin32_wrapper_delegations(self, monkeypatch) -> None:
        """Thin pywin32 wrappers should delegate to coordinator/geometry/routing services."""
        adapter = self._build_adapter(monkeypatch)

        adapter._session_coordinator = SimpleNamespace(
            initialize_com_apartment=Mock(),
            uninitialize_com_apartment=Mock(),
            acquire_solidworks_application=AsyncMock(return_value="app"),
            wait_for_server_ready=AsyncMock(return_value=None),
            set_automation_preferences=Mock(),
        )
        adapter._sketch_geometry = SimpleNamespace(
            select_entity=Mock(return_value=True),
            set_display_dimension_value=Mock(),
        )
        adapter._document_routing = SimpleNamespace(
            document_identity=Mock(return_value=("C:/x.sldprt", "X")),
        )

        adapter._initialize_com_apartment()
        adapter._uninitialize_com_apartment()
        assert adapter._select_sketch_entity(SimpleNamespace(), append=False) is True
        adapter._set_display_dimension_value(SimpleNamespace(), 10.0)
        assert adapter._document_identity(SimpleNamespace()) == ("C:/x.sldprt", "X")


class TestPyWin32AdapterAdditionalCoverage:
    """Target additional edge paths for pywin32 adapter coverage."""

    @staticmethod
    def _build_adapter(monkeypatch) -> PyWin32Adapter:
        """Test helper for build adapter."""
        monkeypatch.setattr(
            "solidworks_mcp.adapters.pywin32_adapter.PYWIN32_AVAILABLE", True
        )
        monkeypatch.setattr(
            "solidworks_mcp.adapters.pywin32_adapter.platform.system",
            lambda: "Windows",
        )
        monkeypatch.setattr(
            "solidworks_mcp.adapters.pywin32_adapter.pywintypes",
            SimpleNamespace(com_error=RuntimeError),
            raising=False,
        )
        adapter = PyWin32Adapter({})
        mock_thread = MagicMock()
        mock_thread.is_alive.return_value = True
        mock_com = MagicMock()
        mock_com._thread = mock_thread
        mock_com.run = lambda fn, timeout=None: fn()
        adapter._com = mock_com
        return adapter

    @pytest.mark.asyncio
    async def test_open_create_and_feature_failure_paths(self, monkeypatch):
        """Test open create and feature failure paths."""
        adapter = self._build_adapter(monkeypatch)

        fake_app = SimpleNamespace(
            OpenDoc6=Mock(return_value=None),
            NewDocument=Mock(return_value=None),
            GetUserPreferenceStringValue=Mock(
                side_effect=lambda idx: {
                    0: "C:/Templates/Part.prtdot",
                    1: "",
                    2: "",
                }.get(idx, "")
            ),
        )
        adapter.swApp = fake_app

        monkeypatch.setattr(
            "solidworks_mcp.adapters.pywin32_adapter.pythoncom",
            SimpleNamespace(VT_BYREF=0x4000, VT_I4=3),
            raising=False,
        )
        monkeypatch.setattr(
            "solidworks_mcp.adapters.pywin32_adapter.win32com",
            SimpleNamespace(client=SimpleNamespace(VARIANT=lambda _kind, val: val)),
            raising=False,
        )

        failed_part_open = await adapter.open_model("C:/tmp/model.sldprt")
        failed_drawing_open = await adapter.open_model("C:/tmp/model.slddrw")
        assert failed_part_open.is_error
        assert failed_drawing_open.is_error

        failed_part_create = await adapter.create_part()
        failed_assembly_create = await adapter.create_assembly()
        failed_drawing_create = await adapter.create_drawing()
        assert failed_part_create.is_error
        assert failed_assembly_create.is_error
        assert failed_drawing_create.is_error

        adapter.swApp = SimpleNamespace(
            RevisionNumber=Mock(side_effect=[RuntimeError("x"), "Unknown"])
        )
        health = await adapter.health_check()
        assert health.healthy is False

        adapter.currentModel = SimpleNamespace(
            FeatureManager=SimpleNamespace(
                FeatureExtrusion2=Mock(return_value=None),
                FeatureExtruThin2=Mock(return_value=None),
                FeatureRevolve2=Mock(return_value=None),
            )
        )
        extrusion_failed = await adapter.create_extrusion(
            SimpleNamespace(
                depth=10.0,
                draft_angle=0.0,
                reverse_direction=False,
                thin_feature=False,
                thin_thickness=None,
            )
        )
        revolve_failed = await adapter.create_revolve(
            SimpleNamespace(
                angle=90.0,
                reverse_direction=False,
                both_directions=False,
                thin_feature=False,
                thin_thickness=None,
            )
        )
        assert extrusion_failed.is_error
        assert revolve_failed.is_error


def test_mock_mate_types_match_the_com_layer() -> None:
    """The mock's accepted mate types must match the COM implementation.

    The two lists are maintained separately, so a mate type added to the COM
    layer alone would be rejected in mock mode and accepted live -- and the
    whole test suite runs against the mock.
    """
    from solidworks_mcp.adapters.solidworks.io import _MATE_TYPES

    source = inspect.getsource(MockSolidWorksAdapter.add_mate)
    for mate_type in _MATE_TYPES:
        assert f'"{mate_type}"' in source, (
            f"the COM layer supports the {mate_type!r} mate but the mock "
            "rejects it, so no test can cover it"
        )


def test_the_obsolete_com_call_is_not_used() -> None:
    """``ToolsCheckInterference2`` must not come back.

    It is declared ``Sub`` with two ``ByRef`` out-parameters and on SW 2025
    could not be made to report anything through pywin32 late binding:
    ``pythoncom.Missing`` raises, a plain ``None`` or a typed array VARIANT
    raises ``Type mismatch``, a component array throws server-side, and a
    byref ``VT_VARIANT`` pair is accepted but leaves both out-parameters
    ``None`` on an assembly that demonstrably interferes.

    A reference implementation read its non-existent return value as a count
    (``int(raw[0])``), which would report "no interference" on an assembly
    that has some.
    """
    from pathlib import Path

    import solidworks_mcp.adapters.solidworks.io as io_module

    source = Path(io_module.__file__).read_text(encoding="utf-8")
    # Match the call syntax rather than the name, so the docstring explaining
    # why it is avoided does not trip its own guard.
    call_sites = [
        line.strip()
        for line in source.splitlines()
        if ".ToolsCheckInterference" in line and "(" in line
    ]
    assert not call_sites, (
        "ToolsCheckInterference2 is being called again; it cannot report a "
        f"result on SW 2025. Offending lines: {call_sites}"
    )


def test_tolerance_is_reported_as_unapplied() -> None:
    """The tool schema accepts a tolerance SolidWorks has no setting for.

    Dropping it silently would let a caller believe a tolerance was honoured,
    so the payload carries ``tolerance_applied`` explicitly.
    """
    from pathlib import Path

    import solidworks_mcp.adapters.solidworks.io as io_module

    source = Path(io_module.__file__).read_text(encoding="utf-8")
    assert '"tolerance_applied": None' in source


class _FakeDoc:
    """Stand-in for ``IModelDoc2`` exposing the three accessors used."""

    def __init__(self, title: str, path: str, doc_type: int) -> None:
        """Store the values the fake's accessors return.

        Args:
            title: Value for ``GetTitle``.
            path: Value for ``GetPathName``.
            doc_type: Value for ``GetType`` (``swDocumentTypes_e``).
        """
        self._title = title
        self._path = path
        self._type = doc_type

    def GetTitle(self) -> str:
        """Return the document's window title."""
        return self._title

    def GetPathName(self) -> str:
        """Return the document's full path (empty when unsaved)."""
        return self._path

    def GetType(self) -> int:
        """Return the ``swDocumentTypes_e`` code for the document."""
        return self._type


class _FakeAdapter:
    """Minimal adapter surface: ``_attempt`` and ``_get_attr_or_call``."""

    @staticmethod
    def _attempt(fn, default=None):  # noqa: ANN001
        """Run ``fn`` and return ``default`` if it raises.

        Args:
            fn: Zero-argument callable to invoke.
            default: Value returned on any exception.

        Returns:
            The callable's result, or ``default``.
        """
        try:
            return fn()
        except Exception:  # noqa: BLE001
            return default

    @staticmethod
    def _get_attr_or_call(obj, name):  # noqa: ANN001
        """Return ``obj.name``, calling it when it resolves to a method.

        Args:
            obj: Object to read the attribute from.
            name: Attribute name.

        Returns:
            The attribute value, or its call result when callable.
        """
        attr = getattr(obj, name)
        return attr() if callable(attr) else attr


@pytest.mark.parametrize(
    ("raw", "expected_len"),
    [
        (None, 0),
        ("single", 1),
        (["a", "b"], 2),
        (("a", None, "b"), 2),
        ([], 0),
    ],
)
def test_coerce_dispatch_sequence(raw: object, expected_len: int) -> None:
    """None, a bare dispatch and a tuple/list all normalise to a clean list."""
    assert len(_coerce_dispatch_sequence(raw)) == expected_len


def test_describe_open_document_marks_active_by_title() -> None:
    """A title that matches the active title yields the full active summary."""
    doc = _FakeDoc("bracket.SLDPRT", r"C:\p\bracket.SLDPRT", 1)
    out = _describe_open_document(_FakeAdapter(), doc, "bracket.SLDPRT", None)
    assert out == {
        "title": "bracket.SLDPRT",
        "path": r"C:\p\bracket.SLDPRT",
        "type": "Part",
        "is_active": True,
        "is_working": False,
    }


def test_describe_open_document_inactive_and_unknown_type() -> None:
    """A non-matching title is inactive; an unmapped type code is 'Unknown'."""
    doc = _FakeDoc("thing.SLDXXX", "", 99)
    out = _describe_open_document(_FakeAdapter(), doc, "other.SLDASM", None)
    assert out["is_active"] is False
    assert out["type"] == "Unknown"


def test_describe_open_document_falls_back_to_path_for_active_match() -> None:
    """With no active title, a case-insensitive path match marks the doc active."""
    doc = _FakeDoc("asm.SLDASM", r"C:\P\Asm.SLDASM", 2)
    out = _describe_open_document(_FakeAdapter(), doc, None, r"c:\p\asm.sldasm")
    assert out["is_active"] is True
    assert out["type"] == "Assembly"


class _FakeExt:
    """Minimal ``IModelDocExtension`` stand-in recording preference writes."""

    def __init__(self, readback: dict[int, int] | None = None) -> None:
        """Seed the readback map used by ``GetUserPreferenceInteger``.

        Args:
            readback: Optional starting ``{pref: value}`` map; writes update it.
        """
        self.writes: list[tuple[int, int, int]] = []
        self._readback = readback or {}

    def SetUserPreferenceInteger(self, pref: int, option: int, value: int) -> bool:
        """Record the write, update the readback map, and report success.

        Args:
            pref: ``swUserPreferenceIntegerValue_e`` slot.
            option: ``swUserPreferenceOption_e`` value.
            value: The integer to store.

        Returns:
            bool: Always ``True`` (tests override this to simulate rejection).
        """
        self.writes.append((pref, option, value))
        self._readback[pref] = value
        return True

    def GetUserPreferenceInteger(self, pref: int, option: int) -> int:
        """Return the stored value for ``pref``, or ``-1`` when unset.

        Args:
            pref: ``swUserPreferenceIntegerValue_e`` slot.
            option: ``swUserPreferenceOption_e`` value (ignored).

        Returns:
            int: The recorded value or ``-1``.
        """
        return self._readback.get(pref, -1)


class _FakeModel:
    """Stand-in for ``IModelDoc2`` with a fake ``Extension`` and rebuild count."""

    def __init__(self, ext: _FakeExt) -> None:
        """Attach the fake extension and zero the rebuild counter.

        Args:
            ext: The ``_FakeExt`` to expose as ``.Extension``.
        """
        self.Extension = ext
        self.rebuilt = 0

    def EditRebuild3(self) -> bool:
        """Count a rebuild request and report success."""
        self.rebuilt += 1
        return True

    def GraphicsRedraw2(self) -> None:
        """No-op stand-in for the graphics refresh call."""
        return None

    def SetSaveFlag(self) -> None:
        """No-op stand-in for marking the document dirty."""
        return None


class _FakeAdapter_set_units:
    """Just enough of the adapter surface for ``_apply_unit_system``."""

    @staticmethod
    def _attempt(fn, default=None):  # noqa: ANN001
        """Run ``fn`` and return ``default`` if it raises.

        Args:
            fn: Zero-argument callable to invoke.
            default: Value returned on any exception.

        Returns:
            The callable's result, or ``default``.
        """
        try:
            return fn()
        except Exception:  # noqa: BLE001
            return default


@pytest.mark.parametrize(
    ("token", "expected"),
    [
        ("mm", "mm"),
        ("MM", "mm"),
        ("millimeters", "mm"),
        (" Inch ", "in"),
        ("inches", "in"),
        ("feet", "ft"),
        ("m", "m"),
        ("centimeter", "cm"),
    ],
)
def test_normalise_unit_system_accepts_aliases(token: str, expected: str) -> None:
    """Case, whitespace and long-form aliases all map to a canonical token."""
    assert _normalise_unit_system(token) == expected


@pytest.mark.parametrize("token", ["", "furlong", "mmgs", None])
def test_normalise_unit_system_rejects_unknown(token: str) -> None:
    """Empty, unknown and preset-name tokens return ``None``."""
    assert _normalise_unit_system(token) is None


def test_apply_unit_system_preset_sets_only_the_system_slot_and_verifies() -> None:
    """A preset writes only swUnitSystem and verifies against slot 263."""
    ext = _FakeExt()
    model = _FakeModel(ext)

    out = _apply_unit_system(_FakeAdapter_set_units(), model, "in")

    # A preset (IPS = 3) sets swUnitSystem (263) only; the preset drives the
    # linear unit, so the swUnitsLinear slot (47) is left alone.
    assert (263, 0, 3) in ext.writes
    assert not any(pref == 47 for pref, _opt, _val in ext.writes)
    assert model.rebuilt == 1
    assert out["verified"] is True
    assert out["observed_unit_system"] == 3
    assert out["set_call_ok"] is True


def test_apply_unit_system_custom_sets_both_slots_for_feet() -> None:
    """``ft`` has no preset, so it writes swUnitSystem=Custom plus swUnitsLinear."""
    ext = _FakeExt()
    out = _apply_unit_system(_FakeAdapter_set_units(), _FakeModel(ext), "ft")

    # ft has no preset: swUnitSystem (263) -> Custom (4),
    # swUnitsLinear (47) -> swFEET (4)
    assert (263, 0, 4) in ext.writes
    assert (47, 0, 4) in ext.writes
    assert out["verified"] is True
    assert out["observed_length_unit"] == 4


def test_apply_unit_system_raises_when_document_keeps_its_unit_system() -> None:
    """When the readback shows the doc did not move, the helper raises."""
    # The document reports swUnitSystem 5 (MMGS) no matter what is written.
    ext = _FakeExt(readback={263: 5, 47: 0})

    def _no_op_write(pref, option, value):  # noqa: ANN001
        """Record the write but leave the readback map unchanged (SW ignored it).

        Args:
            pref: Preference slot.
            option: Option value.
            value: Value that would have been written.

        Returns:
            bool: ``False`` - SW "accepted" the call but changed nothing.
        """
        ext.writes.append((pref, option, value))
        return False

    ext.SetUserPreferenceInteger = _no_op_write  # type: ignore[method-assign]

    with pytest.raises(Exception, match="was not adopted"):
        _apply_unit_system(_FakeAdapter_set_units(), _FakeModel(ext), "in")


def test_apply_unit_system_verified_none_when_readback_unavailable() -> None:
    """When the readback itself fails, ``verified`` is ``None`` (not ``False``)."""
    ext = _FakeExt()

    def _raise(pref, option):  # noqa: ANN001
        """Raise to simulate ``GetUserPreferenceInteger`` being unavailable.

        Args:
            pref: Preference slot (unused).
            option: Option value (unused).

        Raises:
            RuntimeError: Always.
        """
        raise RuntimeError("no readback")

    ext.GetUserPreferenceInteger = _raise  # type: ignore[method-assign]

    out = _apply_unit_system(_FakeAdapter_set_units(), _FakeModel(ext), "cm")
    assert out["verified"] is None


def test_payload_helper_accepts_dicts_models_and_none() -> None:
    """Tools hand the adapter dicts; direct callers may hand it a model."""
    from solidworks_mcp.adapters.solidworks.io import _first, _payload

    class _Model:
        def __init__(self) -> None:
            self.model_path = "C:/parts/a.sldprt"

        def model_dump(self) -> dict[str, str]:
            return {"model_path": self.model_path}

    assert _payload(None) == {}
    assert _payload({"a": 1}) == {"a": 1}
    assert _payload(_Model())["model_path"] == "C:/parts/a.sldprt"

    # model_file and model_path are the same thing on different schemas.
    assert _first({"model_file": "x"}, "model_path", "model_file") == "x"
    assert _first({}, "model_path", default="fallback") == "fallback"


# ---- Branches previously reached only by the live suite ----------------------


def test_view_names_collects_every_named_view(monkeypatch) -> None:
    monkeypatch.setattr(_io_module, "_as_com", lambda _a, view, _i: view)
    drawing = SimpleNamespace(
        GetViews=lambda: [["Sheet1", _Named("Front"), _Named("")], _Named("Loose")]
    )

    assert _view_names(_IOHarness(None), drawing) == ["Front", "Loose"]


def test_interference_details_of_a_clean_assembly_is_empty() -> None:
    assert _interference_details(_IOHarness(None), None) == []


def test_variant_array_wraps_values_as_a_safearray(monkeypatch) -> None:
    monkeypatch.setattr(
        _io_module,
        "win32com",
        SimpleNamespace(client=SimpleNamespace(VARIANT=lambda vt, v: (vt, v))),
    )
    monkeypatch.setattr(_io_module, "pythoncom", SimpleNamespace(VT_ARRAY=0x2000))

    assert _io_module._variant_array(9, ("a", "b")) == (0x2000 | 9, ["a", "b"])


def test_resolve_drawing_view_without_a_match_is_none(monkeypatch) -> None:
    monkeypatch.setattr(_io_module, "_as_com", lambda _a, view, _i: view)
    drawing = SimpleNamespace(GetViews=lambda: [["Sheet1", None, _Named("Top")]])

    assert _io_module._resolve_drawing_view(_IOHarness(None), drawing, "front") is None


@pytest.mark.asyncio
async def test_set_units_validates_then_applies(monkeypatch) -> None:
    applied: list[str] = []
    monkeypatch.setattr(
        _io_module,
        "_apply_unit_system",
        lambda _a, _m, token: applied.append(token) or {"unit_system": token},
    )
    harness = _DocsHarness(SimpleNamespace(), object())

    unknown = await harness.set_units("furlong")
    done = await harness.set_units("MM")

    assert "Unrecognised unit system 'furlong'" in (unknown.error or "")
    assert done.data == {"unit_system": applied[0]}


def test_describe_open_document_marks_the_working_one() -> None:
    """The adapter's own document is marked working, by title or else by path."""
    doc = _FakeDoc("plate.SLDPRT", r"C:\p\plate.SLDPRT", 1)
    by_title = _describe_open_document(
        _FakeAdapter(), doc, "other.SLDPRT", None, "plate.SLDPRT", None
    )
    by_path = _describe_open_document(
        _FakeAdapter(), doc, None, None, None, r"c:\p\PLATE.sldprt"
    )
    assert (by_title["is_active"], by_title["is_working"]) == (False, True)
    assert by_path["is_working"] is True


@pytest.mark.asyncio
async def test_list_open_documents_marks_the_working_one() -> None:
    """A window switched outside the server: active and working differ."""
    bracket = _Doc("Bracket.SLDPRT", "C:/parts/bracket.sldprt")
    other = _Doc("Other.SLDPRT", "C:/parts/other.sldprt")
    app = SimpleNamespace(GetDocuments=lambda: [bracket, other], ActiveDoc=other)

    result = await _DocsHarness(bracket, app).list_open_documents()

    assert [(d["is_active"], d["is_working"]) for d in result.data] == [
        (False, True),
        (True, False),
    ]


@pytest.mark.asyncio
async def test_list_open_documents_marks_the_active_one() -> None:
    bracket = _Doc("Bracket.SLDPRT", "C:/parts/bracket.sldprt")
    other = _Doc("Other.SLDPRT", "C:/parts/other.sldprt")
    app = SimpleNamespace(GetDocuments=lambda: [bracket, None, other], ActiveDoc=other)

    result = await _DocsHarness(None, app).list_open_documents()

    assert [(d["title"], d["is_active"]) for d in result.data] == [
        ("Bracket.SLDPRT", False),
        ("Other.SLDPRT", True),
    ]


@pytest.mark.asyncio
async def test_activate_document_names_what_is_open_when_nothing_matches() -> None:
    bracket = _Doc("Bracket.SLDPRT", "C:/parts/bracket.sldprt")
    app = SimpleNamespace(GetDocuments=lambda: [bracket], ActiveDoc=None)

    result = await _DocsHarness(None, app).activate_document("ghost.sldprt")

    assert result.error == (
        "No open document matches 'ghost.sldprt'. Open: Bracket.SLDPRT"
    )


class TestAssemblyAndDrawingSuccessPaths:
    """Successful insert, mate, list, drawing, note and interference calls."""

    @staticmethod
    def _document(monkeypatch, doc_type: int) -> PyWin32Adapter:
        adapter = _build_adapter(monkeypatch)
        adapter.currentModel = MagicMock()
        adapter.currentModel.GetType.return_value = doc_type
        return adapter

    @pytest.mark.asyncio
    async def test_insert_component_reports_the_new_component(
        self, monkeypatch
    ) -> None:
        adapter = self._document(monkeypatch, 2)
        adapter.swApp = MagicMock()
        snapshots = iter([["base-1"], ["base-1", "bracket-1"]])
        monkeypatch.setattr(
            _io_module, "_component_names", lambda _a, _asm: next(snapshots)
        )

        result = await adapter.insert_component(__file__, 10.0, 0.0, -5.0)

        assert result.is_success, result.error
        assert result.data["component"] == "bracket-1"
        assert result.data["position"] == {"x": 10.0, "y": 0.0, "z": -5.0}
        assert (result.data["components_before"], result.data["components_after"]) == (
            1,
            2,
        )

    @pytest.mark.asyncio
    async def test_add_mate_reports_which_components_moved(self, monkeypatch) -> None:
        adapter = self._document(monkeypatch, 2)
        monkeypatch.setattr(
            _io_module, "_dynamic", SimpleNamespace(Dispatch=lambda obj: obj)
        )
        feature = SimpleNamespace(Select2=lambda append, mark: True)
        adapter.currentModel.GetComponents.return_value = [
            SimpleNamespace(Name2="part-1", FeatureByName=lambda e: feature),
            SimpleNamespace(Name2="part-2", FeatureByName=lambda e: feature),
        ]
        adapter.currentModel.SelectionManager.GetSelectedObjectCount2.return_value = 2
        adapter.currentModel.AddMate5.return_value = SimpleNamespace()
        monkeypatch.setattr(_io_module, "_byref_int", lambda: SimpleNamespace(value=1))
        transforms = iter(
            [
                {"part-1": [0.0] * 16, "part-2": [0.0] * 16},
                {"part-1": [0.0] * 16, "part-2": [1.0] * 16},
            ]
        )
        monkeypatch.setattr(
            _io_module, "_component_transforms", lambda _a, _asm: next(transforms)
        )

        result = await adapter.add_mate("part-1", "part-2")

        assert result.is_success, result.error
        assert result.data["mate_type"] == "coincident"
        assert result.data["moved_components"] == ["part-2"]
        assert result.data["geometry_moved"] is True

    @pytest.mark.asyncio
    async def test_a_mate_finds_each_components_own_default_plane(
        self, monkeypatch
    ) -> None:
        # #262: a French component's Front plane is "Plan de face".
        adapter = self._document(monkeypatch, 2)
        monkeypatch.setattr(
            _io_module, "_dynamic", SimpleNamespace(Dispatch=lambda obj: obj)
        )
        looked_up: list[str] = []

        def _component(name: str, planes: tuple[str, ...]) -> SimpleNamespace:
            first: Any = SimpleNamespace(
                GetTypeName2=lambda: "OriginProfileFeature",
                Name="Origine",
                GetNextFeature=lambda: None,
            )
            for plane in reversed(planes):
                first = SimpleNamespace(
                    GetTypeName2=lambda: "RefPlane",
                    Name=plane,
                    GetNextFeature=lambda n=first: n,
                )
            tree = first

            def _by_name(entity: str) -> Any:
                looked_up.append(entity)
                return SimpleNamespace(Select2=lambda append, mark: True)

            return SimpleNamespace(
                Name2=name, FirstFeature=lambda: tree, FeatureByName=_by_name
            )

        french = ("Plan de face", "Plan de dessus", "Plan de droite")
        adapter.currentModel.GetComponents.return_value = [
            _component("part-1", french),
            _component("part-2", ("Front", "Top", "Right")),
        ]
        adapter.currentModel.SelectionManager.GetSelectedObjectCount2.return_value = 2
        adapter.currentModel.AddMate5.return_value = SimpleNamespace()
        monkeypatch.setattr(_io_module, "_byref_int", lambda: SimpleNamespace(value=1))
        monkeypatch.setattr(_io_module, "_component_transforms", lambda _a, _asm: {})

        result = await adapter.add_mate(
            "part-1", "part-2", entity_a="Front Plane", entity_b="Top Plane"
        )

        assert result.is_success, result.error
        assert looked_up == ["Plan de face", "Top"]

    @staticmethod
    def _face_mate(monkeypatch, handle: Any, found: bool = True) -> PyWin32Adapter:
        """A two-component assembly whose 'pin-1' has one face, at ``handle``."""
        from solidworks_mcp.adapters.solidworks import face_selection

        adapter = TestAssemblyAndDrawingSuccessPaths._document(monkeypatch, 2)
        monkeypatch.setattr(
            _io_module, "_dynamic", SimpleNamespace(Dispatch=lambda obj: obj)
        )
        feature = SimpleNamespace(Select2=lambda append, mark: True)
        adapter.currentModel.GetComponents.return_value = [
            SimpleNamespace(Name2="bracket-1", FeatureByName=lambda e: feature),
            SimpleNamespace(Name2="pin-1", FeatureByName=lambda e: feature),
        ]
        adapter.currentModel.SelectionManager.GetSelectedObjectCount2.return_value = 2
        adapter.currentModel.AddMate5.return_value = SimpleNamespace()
        monkeypatch.setattr(_io_module, "_byref_int", lambda: SimpleNamespace(value=1))
        monkeypatch.setattr(_io_module, "_component_transforms", lambda _a, _asm: {})
        face = face_selection.FaceInfo(0, (0.0, 0.0, 0.0), (0.0,) * 6, 1.0, handle)

        class _Selector:
            def __init__(self, _adapter: Any) -> None:
                pass

            def component_faces(self, component: Any) -> list[Any]:
                assert component.Name2 == "pin-1"
                return [face]

            def face_at_point(self, faces: list[Any], point: list[float]) -> Any:
                if not found:
                    raise LookupError(f"No face found at point {point} mm.")
                return faces[0]

        monkeypatch.setattr(face_selection, "FaceEdgeSelector", _Selector)
        return adapter

    @pytest.mark.asyncio
    async def test_add_mate_selects_a_face_of_that_component(self, monkeypatch) -> None:
        picks: list[bool] = []
        handle = SimpleNamespace(
            Select4=lambda append, data: picks.append(append) or True
        )
        adapter = self._face_mate(monkeypatch, handle)

        result = await adapter.add_mate(
            "bracket-1", "pin-1", "Top Plane", mate_type="concentric", face_b=[0, 5, 0]
        )

        assert result.is_success, result.error
        assert picks == [True]  # the second side appends to the first
        assert result.data["entities"] == ["Top Plane", "face at [0.0, 5.0, 0.0] mm"]
        assert result.data["geometry_moved"] is None

    @pytest.mark.asyncio
    async def test_add_mate_names_a_missing_face(self, monkeypatch) -> None:
        adapter = self._face_mate(monkeypatch, None, found=False)

        result = await adapter.add_mate("bracket-1", "pin-1", face_b=[0, 99, 0])

        assert result.is_error
        assert "Face not found on pin-1 at [0, 99, 0] mm" in (result.error or "")

    @pytest.mark.asyncio
    async def test_add_mate_reports_a_face_that_will_not_select(
        self, monkeypatch
    ) -> None:
        handle = SimpleNamespace(Select4=lambda append, data: False)
        adapter = self._face_mate(monkeypatch, handle)

        result = await adapter.add_mate("bracket-1", "pin-1", face_b=[0, 5, 0])

        assert result.is_error
        assert "Failed to select the face of pin-1" in (result.error or "")

    @staticmethod
    def _state_adapter(
        monkeypatch, *, fixed: bool = True, applied: bool = True, selects: bool = True
    ) -> tuple[PyWin32Adapter, SimpleNamespace, list[Any]]:
        """An assembly holding 'crank-1', whose state the fakes track."""
        adapter = TestAssemblyAndDrawingSuccessPaths._document(monkeypatch, 2)
        monkeypatch.setattr(
            _io_module, "_dynamic", SimpleNamespace(Dispatch=lambda obj: obj)
        )
        calls: list[Any] = []
        comp = SimpleNamespace(
            Name2="crank-1",
            Visible=1,
            Solving=0,
            ReferencedConfiguration="Default",
            ExcludeFromBOM=False,
            IsEnvelope=lambda: False,
            GetSuppression2=lambda: 3,
            Select4=lambda append, data, popup: selects,
        )
        state = {"fixed": fixed}
        comp.IsFixed = lambda: state["fixed"]
        model = adapter.currentModel
        model.GetComponents.return_value = [comp]

        def fix() -> None:
            calls.append("fix")
            state["fixed"] = True

        def unfix() -> None:
            calls.append("unfix")
            state["fixed"] = False

        def config(*args: Any) -> bool:
            calls.append(("config", args))
            if applied:
                comp.Solving = args[1]
            return applied

        model.FixComponent = fix
        model.UnfixComponent = unfix
        model.CompConfigProperties5 = config
        return adapter, comp, calls

    @pytest.mark.asyncio
    async def test_set_component_state_floats_and_flexes(self, monkeypatch) -> None:
        adapter, _comp, calls = self._state_adapter(monkeypatch)

        result = await adapter.set_component_state(
            "crank-1", fixed=False, flexible=True
        )

        assert result.is_success, result.error
        assert calls[0] == "unfix"
        # Suppression, visibility, configuration, BOM and envelope go back as read.
        assert calls[1] == ("config", (3, 1, True, True, "Default", False, False))
        assert result.data["before"]["fixed"] is True
        assert result.data["after"]["fixed"] is False
        assert result.data["after"]["flexible"] is True
        assert result.data["after"]["referenced_configuration"] == "Default"

    @pytest.mark.asyncio
    async def test_set_component_state_fixes(self, monkeypatch) -> None:
        adapter, _comp, calls = self._state_adapter(monkeypatch, fixed=False)

        result = await adapter.set_component_state("crank-1", fixed=True)

        assert result.is_success, result.error
        assert calls == ["fix"]
        assert result.data["after"]["fixed"] is True

    @pytest.mark.asyncio
    async def test_a_part_cannot_be_flexible(self, monkeypatch) -> None:
        adapter, _comp, _calls = self._state_adapter(monkeypatch, applied=False)

        result = await adapter.set_component_state("crank-1", flexible=True)

        assert result.is_error
        assert "only a sub-assembly can be flexible" in (result.error or "")

    @pytest.mark.asyncio
    async def test_a_component_that_will_not_select_is_reported(
        self, monkeypatch
    ) -> None:
        adapter, _comp, _calls = self._state_adapter(monkeypatch, selects=False)

        result = await adapter.set_component_state("crank-1", fixed=False)

        assert result.is_error
        assert "Failed to select crank-1" in (result.error or "")

    @pytest.mark.asyncio
    async def test_a_fix_that_does_not_take_is_reported(self, monkeypatch) -> None:
        adapter, _comp, _calls = self._state_adapter(monkeypatch, fixed=False)
        adapter.currentModel.FixComponent = lambda: None  # SolidWorks ignores it

        result = await adapter.set_component_state("crank-1", fixed=True)

        assert result.is_error
        assert "crank-1 is still floating" in (result.error or "")

    @pytest.mark.asyncio
    async def test_set_component_state_refusals(self, monkeypatch) -> None:
        part = self._document(monkeypatch, 1)
        adapter, _comp, _calls = self._state_adapter(monkeypatch)

        wrong_doc = await part.set_component_state("crank-1", fixed=True)
        nothing = await adapter.set_component_state("crank-1")
        missing = await adapter.set_component_state("ghost-1", fixed=True)

        assert "requires an assembly document" in (wrong_doc.error or "")
        assert "Nothing to change" in (nothing.error or "")
        assert "Component(s) not found: ghost-1" in (missing.error or "")

    @pytest.mark.asyncio
    async def test_list_components_returns_their_names(self, monkeypatch) -> None:
        adapter = self._document(monkeypatch, 2)
        monkeypatch.setattr(
            _io_module, "_component_names", lambda _a, _asm: ["base-1", "pin-1"]
        )

        result = await adapter.list_components()

        assert result.data == ["base-1", "pin-1"]

    @pytest.mark.asyncio
    async def test_technical_drawing_reports_the_new_views(self, monkeypatch) -> None:
        adapter = self._document(monkeypatch, 3)
        snapshots = iter([[], ["Drawing View1", "Drawing View2", "Drawing View3"]])
        monkeypatch.setattr(_io_module, "_view_names", lambda _a, _d: next(snapshots))

        result = await adapter.create_technical_drawing({"model_path": __file__})

        assert result.is_success, result.error
        assert result.data["views"] == [
            "Drawing View1",
            "Drawing View2",
            "Drawing View3",
        ]
        assert result.data["projection"] == "third_angle"
        assert (result.data["views_before"], result.data["views_after"]) == (0, 3)

    @pytest.mark.asyncio
    async def test_add_note_positions_and_sizes_the_note(self, monkeypatch) -> None:
        adapter = self._document(monkeypatch, 3)
        note = MagicMock()
        annotation = note.GetAnnotation.return_value
        annotation.SetPosition.return_value = True
        adapter.currentModel.InsertNote.return_value = note

        result = await adapter.add_note(
            {"text": "MATERIAL: AISI 1018", "position": [120.0, 40.0], "font_size": 12}
        )

        assert result.data == {
            "text": "MATERIAL: AISI 1018",
            "position": {"x": 120.0, "y": 40.0},
            "positioned": True,
            "extent_mm": None,  # a MagicMock has no extent
            "font_size_points": 12.0,
        }
        annotation.SetPosition.assert_called_once_with(0.12, 0.04, 0.0)
        note.SetTextFormat.assert_called_once()

    @staticmethod
    def _note(extents: list, position: Any = (0.03, 0.04, 0.0)) -> Any:
        """A note whose extent reads ``extents`` in turn (metres)."""
        moves: list[tuple] = []
        annotation = SimpleNamespace(
            SetPosition=lambda *a: moves.append(a) or True,
            GetPosition=lambda: position,
        )
        reads = iter(extents)
        return SimpleNamespace(
            GetAnnotation=lambda: annotation,
            GetExtent=lambda: next(reads),
            SetTextFormat=lambda *_a: True,
            moves=moves,
        )

    @pytest.mark.asyncio
    async def test_a_note_already_at_its_top_left_is_left(self, monkeypatch) -> None:
        # Live on SW 2026: SetPosition puts the top-left at the point.
        adapter = self._document(monkeypatch, 3)
        note = self._note([(0.0299, 0.0356, 0.0, 0.0964, 0.0402, 0.0)])
        adapter.currentModel.InsertNote.return_value = note

        result = await adapter.add_note({"text": "X", "position": [30.0, 40.0]})

        assert result.data["extent_mm"] == [29.9, 35.6, 96.4, 40.2]
        assert note.moves == [(0.03, 0.04, 0.0)]

    @pytest.mark.asyncio
    async def test_a_centred_note_is_moved_to_its_top_left(self, monkeypatch) -> None:
        # #275 on SW 2024: the note was centred on the point.
        adapter = self._document(monkeypatch, 3)
        note = self._note(
            [
                (-0.0033, 0.0378, 0.0, 0.0633, 0.0422, 0.0),
                (0.03, 0.0356, 0.0, 0.0966, 0.04, 0.0),
            ]
        )
        adapter.currentModel.InsertNote.return_value = note

        result = await adapter.add_note({"text": "X", "position": [30.0, 40.0]})

        assert note.moves[1] == pytest.approx((0.0633, 0.0378, 0.0))
        assert result.data["extent_mm"] == [30.0, 35.6, 96.6, 40.0]

    @pytest.mark.asyncio
    async def test_a_note_whose_position_cant_be_read_is_left(
        self, monkeypatch
    ) -> None:
        adapter = self._document(monkeypatch, 3)
        note = self._note([(-0.0033, 0.0378, 0.0, 0.0633, 0.0422, 0.0)], position=None)
        adapter.currentModel.InsertNote.return_value = note

        result = await adapter.add_note({"text": "X", "position": [30.0, 40.0]})

        assert len(note.moves) == 1
        assert result.data["extent_mm"] == [-3.3, 37.8, 63.3, 42.2]

    @pytest.mark.asyncio
    async def test_list_drawing_views_returns_the_view_names(self, monkeypatch) -> None:
        adapter = self._document(monkeypatch, 3)
        monkeypatch.setattr(_io_module, "_view_names", lambda _a, _d: ["Front", "Top"])

        result = await adapter.list_drawing_views()

        assert result.data == ["Front", "Top"]

    @pytest.mark.asyncio
    async def test_check_interference_needs_an_assembly(self, monkeypatch) -> None:
        adapter = self._document(monkeypatch, 1)

        result = await adapter.check_interference()

        assert "requires an assembly document" in (result.error or "")
        assert "type is 1" in (result.error or "")


@pytest.mark.asyncio
async def test_auto_center_marks_names_the_views_when_one_is_missing(
    monkeypatch,
) -> None:
    monkeypatch.setattr(_io_module, "_as_com", lambda _a, obj, _i: obj)
    drawing = SimpleNamespace(
        GetType=lambda: 3,
        GetViews=lambda: [["Sheet1", _CenterMarkView([])]],
        EditRebuild3=lambda: 1,
    )

    result = await _DocsHarness(drawing, object()).auto_center_marks("Side")

    assert result.error == "No view named 'Side' on the active drawing. Views: Front"


@pytest.mark.asyncio
async def test_auto_center_marks_counts_existing_center_marks(monkeypatch) -> None:
    monkeypatch.setattr(_io_module, "_as_com", lambda _a, obj, _i: obj)
    mark = SimpleNamespace(GetType=lambda: _io_module._SW_ANNOTATION_CENTER_MARK)
    view = _CenterMarkView([mark, SimpleNamespace(GetType=lambda: 0)])
    drawing = SimpleNamespace(
        GetType=lambda: 3, GetViews=lambda: [["Sheet1", view]], EditRebuild3=lambda: 1
    )

    result = await _DocsHarness(drawing, object()).auto_center_marks("Front")

    assert result.data["center_marks_before"] == 1


@pytest.mark.asyncio
async def test_save_body_as_part_names_the_bodies_when_one_is_missing(
    tmp_path,
) -> None:
    part = _part_with([SimpleNamespace(Name="Body2"), SimpleNamespace(Name=None)])

    result = await _DocsHarness(part, object()).save_body_as_part(
        "Body1", str(tmp_path / "b.sldprt")
    )

    assert result.error == "Body 'Body1' not found. Solid bodies: Body2"


@pytest.mark.asyncio
async def test_save_body_as_part_writes_the_file(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(
        _io_module, "pythoncom", SimpleNamespace(VT_DISPATCH=9, VT_BSTR=8)
    )
    target = tmp_path / "body.sldprt"
    part = _part_with([SimpleNamespace(Name="Body1")], writes=target)

    result = await _DocsHarness(part, object()).save_body_as_part("Body1", str(target))

    assert result.data == {
        "body": "Body1",
        "file_path": str(target),
        "feature": None,
        "solid_bodies": ["Body1"],
        "closed_documents": [],
    }
    assert target.read_bytes() == b"body"


class _SaveBodiesApp:
    """An application whose Save Bodies call opens a new unsaved assembly."""

    def __init__(self, part) -> None:
        self.docs = [
            part,
            SimpleNamespace(
                GetTitle=lambda: "Assem1",
                GetPathName=lambda: "C:/a.SLDASM",
                GetType=lambda: 2,
            ),
            SimpleNamespace(
                GetTitle=lambda: "Assem2", GetPathName=lambda: "", GetType=lambda: 2
            ),
        ]
        self.closed: list[str] = []
        self.activated: list[str] = []

    def GetDocuments(self):
        return list(self.docs)

    def CloseDoc(self, title):
        self.closed.append(title)
        self.docs = [d for d in self.docs if d.GetTitle() != title]

    def ActivateDoc3(self, title, *_a):
        self.activated.append(title)


@pytest.mark.asyncio
async def test_save_body_as_part_closes_the_assembly_it_left_open(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setattr(
        _io_module, "pythoncom", SimpleNamespace(VT_DISPATCH=9, VT_BSTR=8)
    )
    monkeypatch.setattr(_io_module, "_byref_int", lambda: 0)
    target = tmp_path / "body.sldprt"
    part = _part_with([SimpleNamespace(Name="Body1")], writes=target)
    part.GetTitle = lambda: "Part1"
    part.GetPathName = lambda: "C:/p.SLDPRT"
    app = _SaveBodiesApp(part)
    saved_assembly, stray = app.docs[1], app.docs[2]
    app.docs = [part, saved_assembly]  # open before the call
    original = part.FeatureManager.CreateSaveBodyFeature

    def _save(*args):
        app.docs.append(stray)  # Save Bodies opens a new, unsaved assembly
        return original(*args)

    part.FeatureManager.CreateSaveBodyFeature = _save

    result = await _DocsHarness(part, app).save_body_as_part("Body1", str(target))

    assert result.data["closed_documents"] == ["Assem2"]
    assert app.closed == ["Assem2"]  # not Assem1, which was open and saved
    assert app.activated == ["Part1"]


# ---- export_image: SaveBMP at the requested size --------------------------------


def _bmp_doc(writes: bool | str = True) -> SimpleNamespace:
    """A doc whose SaveBMP writes a real BMP (True), junk ("junk") or nothing."""

    def _save(path, width, height):
        if writes == "junk":
            Path(path).write_bytes(b"not a bitmap")
        elif writes:
            _write_bmp(path, width, height)
        return bool(writes)

    return SimpleNamespace(SaveBMP=Mock(side_effect=_save))


@pytest.mark.parametrize(
    ("frame", "rendered"),
    [
        ((2273, 1324), (320, 186)),  # wide window: render 320x186, pad rows
        ((1000, 1000), (200, 200)),  # square window: render 200x200, pad columns
        ((0, 1324), (320, 200)),  # unreadable frame: render as asked
    ],
)
def test_sized_screenshot_renders_at_the_window_aspect(
    monkeypatch, tmp_path, frame, rendered
) -> None:
    """SaveBMP keeps the window's framing, so it renders at that aspect and
    the picture is padded to the requested size instead of cropping."""
    adapter = _build_adapter(monkeypatch)
    out = tmp_path / "shot.bmp"
    doc = _bmp_doc()
    doc.ActiveView = SimpleNamespace(FrameWidth=frame[0], FrameHeight=frame[1])

    assert adapter._save_screenshot_sized(doc, str(out), 320, 200)

    doc.SaveBMP.assert_called_once_with(str(tmp_path / "shot.sizing.bmp"), *rendered)
    assert _io_bitmap.image_size(out) == (320, 200)
    assert [p.name for p in tmp_path.iterdir()] == ["shot.bmp"]


@pytest.mark.parametrize(
    ("name", "writes", "pillow"),
    [
        ("shot.tif", True, True),  # no sized path for this format
        ("shot.png", False, True),  # SaveBMP refused
        ("shot.png", "junk", True),  # SaveBMP wrote something unreadable
        ("shot.jpg", True, False),  # JPEG needs Pillow
    ],
)
def test_sized_screenshot_falls_back_cleanly(
    monkeypatch, tmp_path, name, writes, pillow
) -> None:
    adapter = _build_adapter(monkeypatch)
    if not pillow:
        monkeypatch.setitem(sys.modules, "PIL", None)
    doc = _bmp_doc(writes)

    assert not adapter._save_screenshot_sized(doc, str(tmp_path / name), 320, 200)
    assert list(tmp_path.iterdir()) == []  # no output, no temporary BMP left


@pytest.mark.asyncio
async def test_export_image_reports_the_size_actually_written(
    monkeypatch, tmp_path
) -> None:
    """When SaveBMP fails, SaveAs3 writes the window's size - say so."""
    adapter = _build_adapter(monkeypatch)
    output_file = tmp_path / "shot.bmp"

    def _save_as(path, *_args):
        _write_bmp(path, 2273, 1324)
        return True

    target_doc = SimpleNamespace(
        SaveBMP=Mock(return_value=False), SaveAs3=Mock(side_effect=_save_as)
    )
    adapter.currentModel = target_doc
    adapter.swApp = SimpleNamespace(ActiveDoc=None, Frame=SimpleNamespace())

    result = await adapter.export_image(
        {"file_path": str(output_file), "width": 640, "height": 480}
    )

    assert result.is_success, result.error
    assert result.data["dimensions"] == "2273x1324"
    assert result.data["requested_dimensions"] == "640x480"


@pytest.mark.asyncio
async def test_export_image_with_an_unreadable_size(monkeypatch, tmp_path) -> None:
    adapter = _build_adapter(monkeypatch)
    output_file = tmp_path / "shot.tif"

    target_doc = SimpleNamespace(
        SaveAs3=Mock(side_effect=lambda path, *_a: Path(path).write_bytes(b"II*"))
    )
    adapter.currentModel = target_doc
    adapter.swApp = SimpleNamespace(ActiveDoc=None, Frame=SimpleNamespace())

    result = await adapter.export_image({"file_path": str(output_file)})

    assert result.is_success, result.error
    assert result.data["dimensions"] == "unknown"


@pytest.mark.parametrize(
    ("kind", "system_value", "expected"),
    [
        (0, 0.01, {"value": 10.0, "units": "mm"}),
        (1, 4.71238898038469, {"value": 270.0, "units": "deg"}),
        (2, 6.0, {"value": 6.0, "units": None}),  # a count
        (-1, 0.5, {"value": 0.5, "units": None}),  # unknown: never guessed
        (None, 0.5, {"value": 0.5, "units": None}),  # type unreadable
    ],
)
def test_a_dimension_takes_the_unit_its_type_gives_it(kind, system_value, expected):
    from solidworks_mcp.adapters.solidworks.io import _dimension_reading

    reading = _dimension_reading(kind, system_value)

    assert reading["units"] == expected["units"]
    assert reading["value"] == pytest.approx(expected["value"])


@pytest.mark.asyncio
async def test_a_dimension_whose_value_cant_be_read_fails() -> None:
    """No guessed number: an unreadable SystemValue is an error."""
    model = SimpleNamespace(Parameter=lambda _name: SimpleNamespace(GetType=lambda: 0))
    harness = _IOHarness(model)

    result = await harness.get_dimension("D1@Sketch1")

    assert result.status == AdapterResultStatus.ERROR
    assert "Failed to read dimension 'D1@Sketch1'" in (result.error or "")


@pytest.mark.asyncio
async def test_a_missing_dimension_points_at_the_lister() -> None:
    harness = _IOHarness(SimpleNamespace(Parameter=lambda _name: None))

    result = await harness.get_dimension("D9@Sketch1")

    assert "not found; list the names with list_model_dimensions" in (
        result.error or ""
    )


class _ConfiguredModel(SimpleNamespace):
    """A model with configurations, a dimension and a rebuild."""

    def GetConfigurationNames(self) -> tuple[str, ...]:
        return ("Default", "Long")

    def GetActiveConfiguration(self) -> Any:
        return SimpleNamespace(Name="Default")

    def EditRebuild3(self) -> bool:
        return True


@pytest.mark.asyncio
async def test_set_dimension_in_named_configurations(monkeypatch) -> None:
    """A list goes through SetSystemValue3 with option 3 and the names."""
    adapter = _build_adapter(monkeypatch)
    monkeypatch.setattr(
        "solidworks_mcp.adapters.solidworks.configurations.string_array",
        lambda names: ("ARRAY", *names),
    )
    dimension = SimpleNamespace(SetSystemValue3=Mock(return_value=0))
    adapter.currentModel = _ConfiguredModel(Parameter=Mock(return_value=dimension))

    done = await adapter.set_dimension("D1@Boss-Extrude1", 80.0, ["Long"])
    dimension.SetSystemValue3.return_value = 2
    refused = await adapter.set_dimension("D1@Boss-Extrude1", 80.0, "all")
    unknown = await adapter.set_dimension("D1@Boss-Extrude1", 80.0, ["Short"])

    dimension.SetSystemValue3.assert_any_call(0.08, 3, ("ARRAY", "Long"))
    assert done.data == {
        "configurations": ["Long"],
        "old_value": None,
        "new_value": 80.0,
    }
    assert "SetSystemValue3 refused D1@Boss-Extrude1 in Default, Long" in (
        refused.error or ""
    )
    assert "No configuration named 'Short'" in (unknown.error or "")


@pytest.mark.asyncio
async def test_this_configuration_names_the_active_one_when_there_are_several(
    monkeypatch,
) -> None:
    """#266: a SystemValue write went to every configuration."""
    adapter = _build_adapter(monkeypatch)
    monkeypatch.setattr(_io_module, "string_array", lambda names: ("ARRAY", *names))
    dimension = SimpleNamespace(SetSystemValue3=Mock(return_value=0), SystemValue=0.01)
    adapter.currentModel = _ConfiguredModel(Parameter=Mock(return_value=dimension))

    done = await adapter.set_dimension("D1@Boss-Extrude1", 25.0)

    dimension.SetSystemValue3.assert_called_once_with(0.025, 3, ("ARRAY", "Default"))
    assert dimension.SystemValue == 0.01  # not written directly
    assert done.data == {
        "configurations": ["Default"],
        "old_value": 10.0,
        "new_value": 25.0,
    }


class TestExplodedDrawingView:
    @pytest.mark.asyncio
    @pytest.mark.parametrize(("shows", "expected"), [(True, True), (False, False)])
    async def test_a_view_shows_the_exploded_assembly(
        self, monkeypatch, shows: bool, expected: bool
    ) -> None:
        adapter = _build_adapter(monkeypatch)
        adapter.currentModel = MagicMock()
        adapter.currentModel.GetType.return_value = 3
        adapter.swApp = MagicMock()
        adapter.swApp.OpenDoc6.return_value = MagicMock()
        monkeypatch.setattr(
            "solidworks_mcp.adapters.solidworks.io._dynamic",
            SimpleNamespace(Dispatch=lambda obj: obj),
        )
        names = iter([[], ["Drawing View1"]])
        monkeypatch.setattr(
            "solidworks_mcp.adapters.solidworks.io._view_names",
            lambda adapter, drawing: next(names),
        )
        view = SimpleNamespace(ShowExploded=lambda show: shows)
        adapter.currentModel.CreateDrawViewFromModelView3.return_value = view

        result = await adapter.create_drawing_view(
            {"model_path": __file__, "orientation": "isometric", "exploded": True}
        )

        assert result.data["exploded"] is expected

    @pytest.mark.asyncio
    async def test_a_view_that_came_back_empty_isnt_exploded(self, monkeypatch) -> None:
        adapter = _build_adapter(monkeypatch)
        adapter.currentModel = MagicMock()
        adapter.currentModel.GetType.return_value = 3
        adapter.swApp = MagicMock()
        adapter.swApp.OpenDoc6.return_value = MagicMock()
        names = iter([[], ["Drawing View1"]])
        monkeypatch.setattr(
            "solidworks_mcp.adapters.solidworks.io._view_names",
            lambda adapter, drawing: next(names),
        )
        adapter.currentModel.CreateDrawViewFromModelView3.return_value = None

        result = await adapter.create_drawing_view(
            {"model_path": __file__, "exploded": True}
        )

        assert result.data["exploded"] is False


def _view_adapter(monkeypatch, view: object):  # noqa: ANN202
    """A drawing that places ``view`` and reports one new view."""
    adapter = _build_adapter(monkeypatch)
    adapter.currentModel = MagicMock()
    adapter.currentModel.GetType.return_value = 3
    adapter.swApp = MagicMock()
    adapter.swApp.OpenDoc6.return_value = MagicMock()
    monkeypatch.setattr(
        "solidworks_mcp.adapters.solidworks.io._dynamic",
        SimpleNamespace(Dispatch=lambda obj: obj),
    )
    names = iter([[], ["Drawing View1"]])
    monkeypatch.setattr(
        "solidworks_mcp.adapters.solidworks.io._view_names",
        lambda adapter, drawing: next(names),
    )
    adapter.currentModel.CreateDrawViewFromModelView3.return_value = view
    return adapter


class TestViewScaleAndViewType:
    """#256: a view's own scale is set and read back; view_type names the view."""

    @pytest.mark.asyncio
    async def test_a_half_scale_view_reads_back(self, monkeypatch) -> None:
        view = SimpleNamespace(UseSheetScale=1, ScaleDecimal=1.0)
        adapter = _view_adapter(monkeypatch, view)

        result = await adapter.create_drawing_view(
            {"model_path": __file__, "orientation": "top", "scale": 0.5}
        )

        assert view.UseSheetScale == 0
        assert result.data["scale_applied"] is True
        assert result.data["scale_read"] == 0.5

    @pytest.mark.asyncio
    async def test_a_scale_solidworks_doesnt_keep_is_reported(
        self, monkeypatch
    ) -> None:
        class _SheetScaled:
            UseSheetScale = 1

            @property
            def ScaleDecimal(self) -> float:
                return 1.0

            @ScaleDecimal.setter
            def ScaleDecimal(self, _value: float) -> None:
                pass

        adapter = _view_adapter(monkeypatch, _SheetScaled())

        result = await adapter.create_drawing_view(
            {"model_path": __file__, "scale": 0.75}
        )

        assert result.data["scale_applied"] is False
        assert result.data["scale_read"] == 1.0

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("payload", "orientation"),
        [
            ({"view_type": "isometric"}, "*Isometric"),
            ({"view_type": "orthographic"}, "*Front"),
            ({"view_type": "isometric", "orientation": "top"}, "*Top"),
            ({}, "*Front"),
        ],
    )
    async def test_view_type_names_the_view_when_orientation_is_left_out(
        self, monkeypatch, payload: dict, orientation: str
    ) -> None:
        adapter = _view_adapter(monkeypatch, SimpleNamespace())

        result = await adapter.create_drawing_view({"model_path": __file__, **payload})

        assert result.data["orientation"] == orientation
        assert result.data["scale_read"] is None


#: A German model's view list: the ten standard views first, then its own.
_GERMAN_VIEWS = (
    "*Normal auf",
    "*Vorne",
    "*Hinten",
    "*Links",
    "*Rechts",
    "*Oben",
    "*Unten",
    "*Isometrisch",
    "*Trimetrisch",
    "*Dimetrisch",
    "*Meine Ansicht",
)


class TestViewsInAnyLanguage:
    """#262: on a German install every English view name failed."""

    @pytest.mark.asyncio
    async def test_a_standard_view_takes_the_models_own_name(self, monkeypatch) -> None:
        adapter = _view_adapter(monkeypatch, SimpleNamespace())
        adapter.swApp.OpenDoc6.return_value = SimpleNamespace(
            GetModelViewNames=lambda: _GERMAN_VIEWS
        )

        result = await adapter.create_drawing_view(
            {"model_path": __file__, "orientation": "isometric"}
        )

        assert result.is_success
        placed = adapter.currentModel.CreateDrawViewFromModelView3.call_args.args
        assert placed[1] == "*Isometrisch"

    @pytest.mark.asyncio
    @pytest.mark.parametrize("field", ["view_type", "orientation"])
    async def test_a_starred_name_is_used_as_given(self, monkeypatch, field) -> None:
        adapter = _view_adapter(monkeypatch, SimpleNamespace())

        result = await adapter.create_drawing_view(
            {"model_path": __file__, field: "*Meine Ansicht"}
        )

        assert result.data["orientation"] == "*Meine Ansicht"
        placed = adapter.currentModel.CreateDrawViewFromModelView3.call_args.args
        assert placed[1] == "*Meine Ansicht"


class _RescaledSheet:
    """A Letter sheet at 1:2 that SolidWorks rescales to 2:1 on the first view."""

    def __init__(self) -> None:
        self.scale = (1.0, 2.0)
        self.reads = 0
        self.set_to: list[tuple[float, float]] = []

    def GetProperties2(self) -> list[float]:
        self.reads += 1
        if self.reads == 2 and not self.set_to:
            self.scale = (2.0, 1.0)  # what the automatic scaling did
        return [12, 12, *self.scale, 0, 0.2794, 0.2159, 0]

    def SetScale(self, top: float, bottom: float, _first: bool, _third: bool) -> bool:
        self.set_to.append((top, bottom))
        self.scale = (top, bottom)
        return True


def _sheet_adapter(monkeypatch, outline: object):  # noqa: ANN202
    """A drawing whose sheet is rescaled when a view with ``outline`` lands."""
    view = SimpleNamespace(GetOutline=lambda: outline)
    adapter = _view_adapter(monkeypatch, view)
    sheet = _RescaledSheet()
    adapter.currentModel.GetCurrentSheet.return_value = sheet
    return adapter, sheet


class TestTheSheetKeepsItsScale:
    """A first view no longer rescales the sheet (1:2 read 2:1, 2026-11-28)."""

    @pytest.mark.asyncio
    async def test_the_scale_is_set_back(self, monkeypatch) -> None:
        adapter, sheet = _sheet_adapter(monkeypatch, [0.1, 0.1, 0.13, 0.12])

        result = await adapter.create_drawing_view({"model_path": __file__})

        assert sheet.set_to == [(1.0, 2.0)]
        assert result.data["sheet_scale"] == "1:2"
        assert result.data["sheet_rescale_undone"] == "2:1"
        assert result.data["fits_sheet"] is True

    @pytest.mark.asyncio
    async def test_fit_sheet_scale_keeps_solidworks_choice(self, monkeypatch) -> None:
        adapter, sheet = _sheet_adapter(monkeypatch, [0.2, 0.1, 0.3, 0.12])

        result = await adapter.create_drawing_view(
            {"model_path": __file__, "fit_sheet_scale": True}
        )

        assert sheet.set_to == []
        assert result.data["sheet_scale"] == "2:1"
        assert result.data["sheet_rescale_undone"] is None
        assert result.data["fits_sheet"] is False

    @pytest.mark.asyncio
    async def test_an_unread_outline_is_unknown(self, monkeypatch) -> None:
        adapter, _ = _sheet_adapter(monkeypatch, None)

        result = await adapter.create_drawing_view({"model_path": __file__})

        assert result.data["fits_sheet"] is None

    @pytest.mark.asyncio
    async def test_an_unread_sheet_is_left_alone(self, monkeypatch) -> None:
        adapter = _view_adapter(monkeypatch, None)

        result = await adapter.create_drawing_view({"model_path": __file__})

        assert result.data["sheet_scale"] is None
        assert result.data["fits_sheet"] is None
