"""A part is graded by invariants, however it was oriented (spec: agents/skill-evaluation)."""

from __future__ import annotations

import pytest

from solidworks_mcp.evals import shape
from tests.solidworks_mcp.evals.fakes import ASSEMBLY_KEY, BLOCK_KEY, mass_properties


def test_radii_of_gyration_are_sorted() -> None:
    assert shape.gyration_radii_mm([4.0, 1.0, 9.0], 1.0) == [1.0, 2.0, 3.0]


@pytest.mark.parametrize(
    ("moments", "mass", "message"),
    [
        ([1.0, 1.0, 1.0], 0.0, "mass must be positive"),
        ([-1.0, 1.0, 1.0], 1.0, "negative"),
    ],
)
def test_impossible_values_are_refused(moments, mass, message) -> None:
    with pytest.raises(ValueError, match=message):
        shape.gyration_radii_mm(moments, mass)


def test_a_part_signature_divides_out_the_material() -> None:
    signature = shape.part_signature(mass_properties())

    assert signature["kind"] == "part"
    assert signature["gyration_mm"] == pytest.approx(BLOCK_KEY["gyration_mm"])


@pytest.mark.parametrize("principal", [None, {"values": []}])
def test_a_part_signature_needs_the_principal_moments(principal) -> None:
    props = {**mass_properties(), "principal_moments_of_inertia": principal}
    with pytest.raises(ValueError, match="no principal moments"):
        shape.part_signature(props)


def test_an_assembly_signature_is_its_counts() -> None:
    measured = {"component_count": 3, "mate_count": 5, "volume_mm3": 1.0}
    assert shape.assembly_signature(measured) == ASSEMBLY_KEY


def test_a_part_within_tolerance_passes() -> None:
    measured = shape.part_signature(mass_properties(volume=6030.0))

    result = shape.grade("block.SLDPRT", measured, BLOCK_KEY)

    assert result.passed
    assert [c.name for c in result.checks] == [
        "volume_mm3",
        "surface_area_mm2",
        "gyration_mm[0]",
        "gyration_mm[1]",
        "gyration_mm[2]",
    ]


def test_a_wrong_size_fails_and_names_the_values() -> None:
    measured = shape.part_signature(mass_properties(scale=1.05))

    result = shape.grade("block.SLDPRT", measured, BLOCK_KEY).as_dict()

    assert result["passed"] is False
    failed = [c for c in result["checks"] if not c["passed"]]
    assert {c["name"] for c in failed} >= {"surface_area_mm2", "gyration_mm[0]"}
    assert failed[0]["expected"] == 2200.0


def test_an_assembly_is_graded_on_its_counts() -> None:
    short = {"kind": "assembly", "component_count": 3, "mate_count": 4}

    result = shape.grade("crank sub.SLDASM", short, ASSEMBLY_KEY)

    assert not result.passed
    assert [(c.name, c.passed) for c in result.checks] == [
        ("component_count", True),
        ("mate_count", False),
    ]


def test_a_part_where_an_assembly_was_asked_for_fails() -> None:
    result = shape.grade("x.SLDPRT", {"kind": "part"}, ASSEMBLY_KEY)

    assert not result.passed
    assert result.reason == "expected a assembly, measured a part"


def test_a_missing_file_fails_with_the_reason() -> None:
    assert shape.missing("pin.SLDPRT", "not saved").as_dict() == {
        "file": "pin.SLDPRT",
        "passed": False,
        "reason": "not saved",
        "checks": [],
    }
