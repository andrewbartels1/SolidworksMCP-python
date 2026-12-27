"""Pure helpers of the static simulation module (add-static-simulation).

From Anoymoboy's SolidworksMCP-python (MIT), with thanks:
https://github.com/Anoymoboy/SolidworksMCP-python,
``tests/solidworks_mcp/adapters/solidworks/test_simulation.py`` @ 1671cee5.
"""

from __future__ import annotations

import math

import pytest

from solidworks_mcp.adapters.solidworks import simulation as sim


def test_choices_normalise_and_default() -> None:
    assert sim.normalize_study_type(None) == "static"
    assert sim.normalize_study_type(" Static ") == "static"
    assert sim.normalize_fixture_type(None) == "fixed"
    assert sim.normalize_fixture_type(" Immovable ") == "immovable"
    assert sim.normalize_fixture_type("Hinge") == "hinge"
    # swsRestraintType_e
    assert sim.FIXTURE_TYPES == {
        "fixed": 0,
        "immovable": 1,
        "symmetry": 2,
        "roller": 3,
        "hinge": 4,
    }
    assert sim.normalize_quality("DRAFT") == "draft"
    assert sim.normalize_quality(None) == "high"
    assert sim.normalize_study_type(" Frequency ") == "frequency"
    assert sim.normalize_study_type("BUCKLING") == "buckling"
    with pytest.raises(ValueError, match="study_type must be one of static"):
        sim.normalize_study_type("nonlinear")
    with pytest.raises(ValueError, match="fixture_type"):
        sim.normalize_fixture_type("cyclic")
    with pytest.raises(ValueError, match="quality"):
        sim.normalize_quality("fine")


def test_study_name() -> None:
    assert sim.validate_study_name("  Static 1 ") == "Static 1"
    for bad in ("", "   ", None):
        with pytest.raises(ValueError, match="study name is required"):
            sim.validate_study_name(bad)


def test_faces_accept_ids_and_points() -> None:
    assert sim.validate_faces(["pr1:abc ", [1, 2.5, 3]]) == ["pr1:abc", [1.0, 2.5, 3.0]]
    for bad in ([], None, "pr1:x"):
        with pytest.raises(ValueError, match="non-empty list"):
            sim.validate_faces(bad)
    for item in ("  ", [1, 2], [1, "a", 3], [True, 0, 0], 7):
        with pytest.raises(ValueError, match="neither a face_id"):
            sim.validate_faces([item])


def test_load_rules() -> None:
    assert sim.normalize_load("Force", 1000, None) == ("force", 1000.0, "normal")
    assert sim.normalize_load("force", 5.5, " Top Plane ") == (
        "force",
        5.5,
        "Top Plane",
    )
    assert sim.normalize_load("pressure", 10, "NORMAL") == ("pressure", 10.0, "normal")
    assert sim.normalize_load("pressure", 10, "") == ("pressure", 10.0, "normal")
    with pytest.raises(ValueError, match="load_type"):
        sim.normalize_load("moment", 1, None)
    for value in (0, -3, math.inf, "10", True):
        with pytest.raises(ValueError, match="positive number"):
            sim.normalize_load("force", value, None)
    with pytest.raises(ValueError, match="normal to its faces"):
        sim.normalize_load("pressure", 1, "Top Plane")


def test_element_size() -> None:
    assert sim.validate_element_size(None) is None
    assert sim.validate_element_size(2) == 2.0
    for bad in (0, -1, math.nan, False, "2"):
        with pytest.raises(ValueError, match="element_size_mm"):
            sim.validate_element_size(bad)


def test_units_and_sign() -> None:
    assert sim.mpa_to_pa(10) == 10e6
    assert sim.pa_to_mpa(2.1e11) == pytest.approx(210000.0)
    assert sim.pa_to_mpa(None) is None
    assert sim.signed(5.0, False) == 5.0
    assert sim.signed(5.0, True) == -5.0


def test_min_max_and_results_payload() -> None:
    assert sim.min_max((4.0, -0.0047488, 1.0, 0.0)) == {
        "min": {"value": -0.0047488, "node": 4},
        "max": {"value": 0.0, "node": 1},
    }
    assert sim.min_max(None) is None
    assert sim.min_max([1, 2]) is None
    assert sim.min_max(["a", 1, 2, 3]) is None

    payload = sim.results_payload(
        {
            "ux": (4, -0.0047488, 1, 0),
            "uy": (1, -1e-5, 2, 1e-5),
            "uz": None,
            "ures": (1, 0, 4, 0.0047498),
        },
        (8601, 5.38615, 7, 14.19543),
        [15.5398, 40.9557],
    )
    assert payload["displacement_mm"]["max_resultant"] == {
        "value": 0.0047498,
        "node": 4,
    }
    assert payload["displacement_mm"]["uz"] is None
    assert payload["von_mises_mpa"]["max"] == {"value": 14.1954, "node": 7}
    assert payload["factor_of_safety"] == {"min": 15.5398, "criterion": "automatic"}

    empty = sim.results_payload({}, None, None)
    assert empty["displacement_mm"]["max_resultant"] is None
    assert empty["factor_of_safety"]["min"] is None
    assert sim.results_payload({}, None, ["x"])["factor_of_safety"]["min"] is None
    assert empty["reaction_force_n"] is None and empty["mesh"] is None


def test_results_payload_reactions_and_mesh() -> None:
    # Live layout: nine values per node (node, Fx, Fy, Fz, five more).
    raw = [1, -4.0, -6.0, -1.0, 0, 0, 0, 0, 0, 2, -6.0, -4.0, -9.0, 0, 0, 0, 0, 0]
    mesh = {"adaptive": "h", "node_count": 39807, "element_count": 23084}

    payload = sim.results_payload({}, None, None, reactions=raw, mesh=mesh)

    assert payload["reaction_force_n"] == {"x": -10.0, "y": -10.0, "z": -10.0}
    assert payload["mesh"] == mesh


def test_reaction_totals_needs_whole_rows() -> None:
    assert sim.reaction_totals(None) is None
    assert sim.reaction_totals([]) is None
    assert sim.reaction_totals([1.0] * 7) is None  # not nine per node
    assert sim.reaction_totals(["a"] * 9) is None
    assert sim.reaction_totals([1, 0, 0, 0, 0, 0, 0, 0, 0]) == {
        "x": 0.0,
        "y": 0.0,
        "z": 0.0,
    }


def test_fixture_surfaces() -> None:
    cyl = {"face_id": "pr1:c", "surface": "cylinder"}
    plane = {"face_id": "pr1:p", "surface": "plane"}
    sim.check_fixture_surfaces("hinge", [cyl, cyl])
    sim.check_fixture_surfaces("roller", [plane])
    sim.check_fixture_surfaces("fixed", [cyl, plane])  # any surface
    with pytest.raises(ValueError, match="hinge fixture needs cylinder faces"):
        sim.check_fixture_surfaces("hinge", [cyl, plane])
    with pytest.raises(ValueError, match="'pr1:c' is a cylinder"):
        sim.check_fixture_surfaces("roller", [cyl])
    assert set(sim.FIXTURE_LABELS) == set(sim.FIXTURE_TYPES)


def test_adaptive_and_mesher_choices() -> None:
    assert sim.normalize_adaptive(None) == "none"
    assert sim.normalize_adaptive(" H ") == "h"
    assert sim.normalize_adaptive("H-Adaptive") == "h"
    assert sim.normalize_adaptive("off") == "none"
    assert sim.ADAPTIVE_METHODS == {"none": 0, "h": 1}  # swsSimAdaptiveMethodType_e
    with pytest.raises(ValueError, match="adaptive must be one of none, h"):
        sim.normalize_adaptive("p")
    assert sim.normalize_mesher(None) is None
    assert sim.normalize_mesher("Standard") == "standard"
    assert sim.MESHERS["blended_curvature"] == 2  # swsMesherTypeNew_e
    with pytest.raises(ValueError, match="mesher"):
        sim.normalize_mesher("tet")


def test_remote_load_rules() -> None:
    assert sim.normalize_remote_load(
        [10, 10, 10], (50, -50, 50.5), " Distributed "
    ) == (
        [10.0, 10.0, 10.0],
        [50.0, -50.0, 50.5],
        "distributed",
    )
    assert sim.REMOTE_CONNECTIONS == {"rigid": 0, "distributed": 1}
    with pytest.raises(ValueError, match="force_n must not be zero"):
        sim.normalize_remote_load([0, 0, 0], [0, 0, 0], "rigid")
    for bad in (None, [1, 2], [1, "a", 3], [True, 0, 0], [math.inf, 0, 0]):
        with pytest.raises(ValueError, match="force_n must be three numbers"):
            sim.normalize_remote_load(bad, [0, 0, 0], "rigid")
    with pytest.raises(ValueError, match="location_mm must be three numbers"):
        sim.normalize_remote_load([1, 0, 0], [0, 0], "rigid")
    with pytest.raises(ValueError, match="connection must be one of rigid"):
        sim.normalize_remote_load([1, 0, 0], [0, 0, 0], "bonded")


def test_body_treatment() -> None:
    assert sim.body_treatment(1) == "shell"
    assert sim.body_treatment(0) == "solid"
    assert sim.body_treatment(None) is None
    assert sim.body_treatment("x") is None


def test_solid_copy_paths(tmp_path) -> None:  # noqa: ANN001
    source = tmp_path / "SheetMetal1.SLDPRT"
    path, parasolid = sim.solid_copy_paths(str(source), None)
    assert path == str(tmp_path / "SheetMetal1_solid.sldprt")
    assert parasolid == str(tmp_path / "SheetMetal1_solid.x_t")

    named = tmp_path / "copy.SLDPRT"
    assert sim.solid_copy_paths("", str(named)) == (
        str(named),
        str(tmp_path / "copy.x_t"),
    )
    with pytest.raises(ValueError, match="never been saved"):
        sim.solid_copy_paths("", None)
    with pytest.raises(ValueError, match="must end in .sldprt"):
        sim.solid_copy_paths(str(source), str(tmp_path / "copy.step"))
    with pytest.raises(ValueError, match="does not exist"):
        sim.solid_copy_paths(str(source), str(tmp_path / "nope" / "c.sldprt"))
    with pytest.raises(ValueError, match="must differ"):
        sim.solid_copy_paths(str(source), str(source))


def test_missing_for_run() -> None:
    assert sim.missing_for_run("AISI 1020", 1, 2) == []
    assert sim.missing_for_run(None, 0, 0) == [
        "a material (set_study_material)",
        "a fixture (add_fixture)",
        "a load (add_load)",
    ]


def test_error_names() -> None:
    assert sim.error_name(sim.RUN_ERRORS, 19) == "MaterialNotDefined (19)"
    assert sim.error_name(sim.MESH_ERRORS, "3") == "ElementSizeTooSmall (3)"
    assert sim.error_name(sim.RUN_ERRORS, 99) == "unknown error (99)"
    assert sim.error_name(sim.RUN_ERRORS, None) == "None"


def test_study_summary_and_types() -> None:
    meshed = sim.study_summary(
        "S",
        active=True,
        material="AISI 1020",
        fixture_count=1,
        load_count=1,
        mesh_state=1,
        node_count=11769,
        element_count=7294,
        has_results=True,
    )
    assert meshed["study_type"] == "static" and meshed["node_count"] == 11769
    bare = sim.study_summary(
        "T",
        analysis_type=1,
        active=False,
        material="",
        fixture_count=0,
        load_count=0,
        mesh_state=0,
        node_count=5,
        element_count=None,
        has_results=False,
    )
    assert bare["study_type"] == "frequency" and bare["material"] is None
    assert meshed["adaptive"] == "none" and meshed["body_treatment"] == "solid"
    assert bare["node_count"] is None and bare["element_count"] is None
    assert sim.study_type_name(13) == "other"
    assert sim.study_type_name("x") == "other"


def test_unavailable_error_message() -> None:
    err = sim.SimulationUnavailableError("add-in not loaded")
    assert str(err).startswith(sim.UNAVAILABLE_PREFIX)
