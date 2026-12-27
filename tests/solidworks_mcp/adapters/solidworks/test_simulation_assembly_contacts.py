"""Contact sets on assembly studies (simulation_assembly.py), over fake COM.

The fakes follow the probe (the author's pitfall #56): ``CreateContactSet`` takes
0 no penetration, 1 bonded, 2 free, and ``ContactSetType`` reads them back as
0, 1 and 3.

From Anoymoboy's SolidworksMCP-python (MIT), with thanks:
https://github.com/Anoymoboy/SolidworksMCP-python,
``tests/solidworks_mcp/adapters/solidworks/test_simulation_assembly_contacts.py`` @ 1671cee5.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from solidworks_mcp.adapters.solidworks import simulation as sim
from solidworks_mcp.adapters.solidworks import simulation_assembly as asm

from .test_simulation_com import _Adapter, _Model, _Out, _plain  # noqa: F401

_A = {"component": "PlateA-1", "point_mm": [0.0, 0.0, 5.0]}
_B = {"component": "PlateB-1", "point_mm": [0.0, 0.0, -5.0]}
_READ_BACK = {0: 0, 1: 1, 2: 3}


class _ContactSet:
    def __init__(self, code: int, number: int) -> None:
        self.ContactSetType = _READ_BACK[code]
        self.ContactName = f"Contact Set-{number}"


class _ContactManager:
    def __init__(self) -> None:
        self.sets: list[_ContactSet] = []
        self.calls: list[tuple[Any, ...]] = []
        self.err = 0

    @property
    def ContactSetCount(self) -> int:  # noqa: N802
        return len(self.sets)

    def CreateContactSet(self, code: int, a: Any, b: Any, err: _Out) -> Any:  # noqa: N802
        self.calls.append((code, a, b))
        err.value = self.err
        if self.err:
            return None
        self.sets.append(_ContactSet(code, len(self.sets) + 1))
        return self.sets[-1]


class _AssemblyAdapter(asm.SolidWorksSimulationAssemblyMixin, _Adapter):
    pass


@pytest.fixture
def resolved(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    """Component faces resolve to ``<component>`` handles."""
    seen: list[Any] = []

    def resolve(adapter: Any, items: list[dict[str, Any]]) -> Any:
        seen.append(items)
        return (
            [f"<{i['component']}>" for i in items],
            [{"component": i["component"], "surface": "plane"} for i in items],
        )

    monkeypatch.setattr(asm, "resolve_component_items", resolve)
    return seen


async def _assembly(study_type: str = "static") -> tuple[_AssemblyAdapter, Any]:
    adapter = _AssemblyAdapter(model=_Model(doc_type=2))
    assert (await adapter.create_study("S", study_type)).is_success
    study = adapter.swApp.manager.studies[0]
    study.ContactManager = _ContactManager()
    return adapter, study


def test_contact_type_helpers() -> None:
    assert asm.normalize_contact_type(" No-Penetration ") == "no_penetration"
    assert asm.normalize_contact_type("bonded") == "bonded"
    with pytest.raises(ValueError, match="contact_type must be one of"):
        asm.normalize_contact_type("glued")
    assert [asm.contact_type_name(c) for c in (0, 1, 3, 7, None)] == [
        "no_penetration",
        "bonded",
        "free",
        None,
        None,
    ]


def test_contact_groups_and_study_checks() -> None:
    asm.check_contact_components([_A], [_B])
    with pytest.raises(ValueError, match="both on PlateA-1: a contact set joins"):
        asm.check_contact_components([_A], [_B, _A])
    asm.check_contact_for_study("bonded", "frequency")
    asm.check_contact_for_study("free", "static")
    with pytest.raises(ValueError, match="buckling study takes bonded contact sets"):
        asm.check_contact_for_study("no_penetration", "buckling")


def test_contact_set_count_reads_zero_when_unreadable() -> None:
    sess = SimpleNamespace(_try=lambda fn, default=None: default)
    assert asm.contact_set_count(sess, SimpleNamespace(ContactManager=None)) == 0


@pytest.mark.asyncio
async def test_add_contact_set_on_an_assembly(resolved: list[Any]) -> None:
    adapter, study = await _assembly()

    result = await adapter.add_contact_set([_A], [_B])
    free = await adapter.add_contact_set([_A], [_B], "free", study="S")

    assert result.is_success, result.error
    assert result.data == {
        "study": "S",
        "name": "Contact Set-1",
        "contact_type": "no_penetration",
        "faces_a": [{"component": "PlateA-1", "surface": "plane"}],
        "faces_b": [{"component": "PlateB-1", "surface": "plane"}],
        "contact_set_count": 1,
    }
    assert (free.data["contact_type"], free.data["contact_set_count"]) == ("free", 2)
    assert study.ContactManager.calls == [
        (0, ["<PlateA-1>"], ["<PlateB-1>"]),
        (2, ["<PlateA-1>"], ["<PlateB-1>"]),
    ]
    listed = (await adapter.list_studies()).data["studies"][0]
    assert listed["contact_set_count"] == 2


@pytest.mark.asyncio
async def test_a_contact_set_without_a_read_back(resolved: list[Any]) -> None:
    adapter, study = await _assembly()

    def bare(code: int, a: Any, b: Any, err: _Out) -> Any:
        err.value = 0
        return SimpleNamespace()  # no name or type to read back

    study.ContactManager.CreateContactSet = bare

    result = await adapter.add_contact_set([_A], [_B], "bonded")

    assert result.is_success, result.error
    assert (result.data["name"], result.data["contact_type"]) == (None, "bonded")


@pytest.mark.asyncio
async def test_add_contact_set_refusals(resolved: list[Any]) -> None:
    adapter, study = await _assembly()

    bad_type = await adapter.add_contact_set([_A], [_B], "glued")
    bad_faces = await adapter.add_contact_set([], [_B])
    point = await adapter.add_contact_set([[0, 0, 5]], [_B])
    same = await adapter.add_contact_set([_A], [_A])
    study.ContactManager.err = 11
    refused = await adapter.add_contact_set([_A], [_B])

    assert "contact_type must be one of" in (bad_type.error or "")
    assert bad_faces.error
    assert "has no component" in (point.error or "")
    assert "a contact set joins two components" in (same.error or "")
    assert "did not add the contact set (error 11)" in (refused.error or "")
    assert resolved == [[_A], [_B]]  # only the refused SOLIDWORKS call resolved


@pytest.mark.asyncio
async def test_a_frequency_study_takes_bonded_sets_only(resolved: list[Any]) -> None:
    adapter, study = await _assembly("frequency")

    refused = await adapter.add_contact_set([_A], [_B])
    bonded = await adapter.add_contact_set([_A], [_B], "bonded")

    assert "frequency study takes bonded contact sets only" in (refused.error or "")
    assert bonded.is_success and len(study.ContactManager.sets) == 1


@pytest.mark.asyncio
async def test_add_contact_set_needs_an_assembly() -> None:
    part = _AssemblyAdapter()
    on_part = await part.add_contact_set([_A], [_B])
    drawing = _AssemblyAdapter(model=_Model(doc_type=3))
    on_drawing = await drawing.add_contact_set([_A], [_B])

    assert "contacts and connectors join components of an assembly" in (
        on_part.error or ""
    )
    assert "requires an active part or assembly document" in (on_drawing.error or "")


@pytest.mark.asyncio
async def test_part_studies_list_no_contact_count() -> None:
    adapter = _AssemblyAdapter()
    await adapter.create_study("S")
    assert "contact_set_count" not in (await adapter.list_studies()).data["studies"][0]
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
            contact_set_count=0,
        )["contact_set_count"]
        == 0
    )
