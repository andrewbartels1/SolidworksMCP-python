"""Files are measured through the tools and always closed (spec: agents/skill-evaluation)."""

from __future__ import annotations

from pathlib import Path

import pytest

from solidworks_mcp.evals import measure
from tests.solidworks_mcp.evals.fakes import ASSEMBLY_KEY, BLOCK_KEY, mass_properties
from tests.solidworks_mcp.selftest.caller_stub import CallerStub


def _part(bodies: int = 1) -> CallerStub:
    return CallerStub(
        {
            "verify_model": {
                "measured": {"document_type": "part", "solid_body_count": bodies}
            },
            "get_mass_properties": {"mass_properties": mass_properties()},
        }
    )


@pytest.mark.asyncio
async def test_close_all_closes_assemblies_first() -> None:
    documents = [
        {"title": "pin.SLDPRT", "type": "Part"},
        {"title": "UJoint.SLDASM", "type": "Assembly"},
        {"title": "Draw1", "type": "Drawing"},
    ]
    call = CallerStub({"list_open_documents": {"documents": documents}})

    closed = await measure.close_all(call)

    assert closed == ["Draw1", "UJoint.SLDASM", "pin.SLDPRT"]
    assert [entry[1] for entry in call.log if entry[0] == "activate_document"] == [
        {"title_or_path": "Draw1"},
        {"title_or_path": "UJoint.SLDASM"},
        {"title_or_path": "pin.SLDPRT"},
    ]
    assert call.calls == []


@pytest.mark.asyncio
async def test_nothing_open_closes_nothing() -> None:
    assert await measure.close_all(CallerStub()) == []


@pytest.mark.asyncio
async def test_a_part_is_measured_and_closed(tmp_path: Path) -> None:
    call = _part()

    signature = await measure.measure(call, tmp_path / "block.SLDPRT")

    assert signature["gyration_mm"] == pytest.approx(BLOCK_KEY["gyration_mm"])
    assert call.log[-1] == ("close_model", {"save": False}, False)


@pytest.mark.asyncio
async def test_an_assembly_is_measured_by_its_counts(tmp_path: Path) -> None:
    measured = {"document_type": "assembly", "component_count": 3, "mate_count": 5}
    call = CallerStub({"verify_model": {"measured": measured}})

    assert await measure.measure(call, tmp_path / "a.SLDASM") == ASSEMBLY_KEY
    assert "get_mass_properties" not in [entry[0] for entry in call.log]


@pytest.mark.asyncio
async def test_a_part_with_no_body_is_refused_and_closed(tmp_path: Path) -> None:
    call = _part(bodies=0)

    with pytest.raises(ValueError, match="no solid body"):
        await measure.measure(call, tmp_path / "empty.SLDPRT")
    assert call.log[-1][0] == "close_model"


@pytest.mark.asyncio
async def test_a_saved_part_is_graded(tmp_path: Path) -> None:
    path = tmp_path / "block.SLDPRT"
    path.write_bytes(b"")

    result = await measure.grade_file(_part(), path, BLOCK_KEY, 0.01)

    assert result.passed


@pytest.mark.asyncio
async def test_an_unsaved_file_fails(tmp_path: Path) -> None:
    result = await measure.grade_file(_part(), tmp_path / "x.SLDPRT", BLOCK_KEY, 0.01)

    assert (result.passed, result.reason) == (False, "not saved")


@pytest.mark.asyncio
async def test_a_file_that_will_not_open_fails_with_the_reason(tmp_path: Path) -> None:
    path = tmp_path / "bad.SLDPRT"
    path.write_bytes(b"")
    call = CallerStub(failures={"open_model": "cannot open"})

    result = await measure.grade_file(call, path, BLOCK_KEY, 0.01)

    assert not result.passed and "cannot open" in str(result.reason)
