"""Tests for the tool error classifier (spec: tools/error-boundary)."""

from __future__ import annotations

import pytest

from solidworks_mcp.tools.error_classifier import (
    DISP_E_MEMBERNOTFOUND,
    DISP_E_TYPEMISMATCH,
    INTERNAL,
    OPERATION_FAILED,
    RPC_E_DISCONNECTED,
    RPC_S_CALL_FAILED,
    RPC_S_SERVER_UNAVAILABLE,
    ErrorClassifier,
    ErrorRule,
    extract_hresult,
)


class _ComError(Exception):
    """Stand-in for ``pywintypes.com_error`` (args[0] is the HRESULT)."""


@pytest.fixture
def classifier() -> ErrorClassifier:
    return ErrorClassifier()


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        (
            "COM error in add_line: (-2147023174, 'The RPC server is unavailable.', None, None)",
            "solidworks_unavailable",
        ),
        (
            f"COM error in close_model: ({RPC_E_DISCONNECTED}, 'disconnected', None, None)",
            "solidworks_unavailable",
        ),
        (
            f"COM error in create_part: ({RPC_S_CALL_FAILED}, 'call failed', None, None)",
            "solidworks_unavailable",
        ),
        ("Not connected to SolidWorks", "solidworks_unavailable"),
        ("SolidWorks application is not connected", "solidworks_unavailable"),
        ("SolidWorks is not running in this session", "solidworks_unavailable"),
        ("SOLIDWORKS Simulation is not available: no add-in", "license_missing"),
        ("SOLIDWORKS Motion is not available: refused", "license_missing"),
        ("Circuit breaker is open for select_feature", "circuit_open"),
        ("Circuit breaker is half_open for add_line", "circuit_open"),
        (
            f"COM error in x: ({DISP_E_MEMBERNOTFOUND}, 'Member not found.', None, None)",
            "com_member_not_found",
        ),
        ("Error in get_model_info: Member not found", "com_member_not_found"),
        (
            "SolidWorks built no feature from sketch 'Sketch2' (tried: the "
            "requested direction; direction flipped)",
            "feature_not_built",
        ),
        (
            "Failed to create sweep feature: SolidWorks swept nothing from "
            "'Sketch2' along 'Helix/Spiral1'.",
            "feature_not_built",
        ),
        (
            "create_cut_sweep should remove material but added 4.0 mm³",
            "feature_not_built",
        ),
        (
            "Failed to create the helix: Error in create_helix: A helix's base "
            "sketch must hold exactly one circle (...); 'Sketch4' holds 4 lines.",
            "invalid_input",
        ),
        (
            "Error in create_cut_sweep: The profile 'Helix/Spiral1' is the path "
            "itself; name another sketch.",
            "invalid_input",
        ),
        ("Found no sketch named 'Sketch9' for the profile.", "invalid_input"),
        ("A sweep needs a 'path': a sketch or a curve's name.", "invalid_input"),
        (
            "Error in combine_bodies: SolidWorks combined (add) nothing; the "
            "bodies are unchanged.",
            "feature_not_built",
        ),
        (
            "split_body should make more bodies and keep the volume but the part "
            "went from 1 bodies, 8000.0 mm³ to 1 bodies, 8000.0 mm³; the feature "
            "was removed.",
            "feature_not_built",
        ),
        ("No body named 'Nope'. Bodies in the part: Block.", "invalid_input"),
        ("No sheet named 'Nope'; the drawing has Sheet1.", "invalid_input"),
        ("The drawing has a sheet named 'D' already; its sheets", "invalid_input"),
        ("A new sheet needs a name.", "invalid_input"),
        ("projection must be 'first' or 'third'.", "invalid_input"),
        ("SolidWorks added no sheet 'D'.", "feature_not_built"),
        ("SolidWorks did not activate sheet 'D'.", "feature_not_built"),
        ("No thread size 'M7x1.0' in the profile; nearest: M6x1.0", "invalid_input"),
        ("No edge at [1, 2, 3] mm; give a point on the circular edge", "invalid_input"),
        ("The edge at [1] mm is not a circle; a thread starts", "invalid_input"),
        ("SolidWorks can't start a thread at E1: it stores that rim", "invalid_input"),
        (
            "The edge is 6 mm across but M10x1.5 external wants a rod of about",
            "invalid_input",
        ),
        ("hand must be 'right' or 'left'.", "invalid_input"),
        ("length must be greater than 0 mm.", "invalid_input"),
        (
            "SolidWorks made no thread (Metric Die M6x1.0 on the 6 mm edge).",
            "feature_not_built",
        ),
        ("Give one target, not feature and body: a feature", "invalid_input"),
        ("No feature named 'X'; list_features names them.", "invalid_input"),
        ("No face at [1, 2, 3] mm; give a point on the face's", "invalid_input"),
        ("color '#12' is not '#rrggbb'.", "invalid_input"),
        ("color [1, 2] must be [r, g, b], each 0 to 255.", "invalid_input"),
        ("Give a color, [r, g, b] 0-255 or '#rrggbb'", "invalid_input"),
        ("reset removes a feature's, body's or face's own colour", "invalid_input"),
        ("transparency must be 0 (opaque) to 1 (clear), not 2.", "invalid_input"),
        ("origin must be [x, y, z] in mm.", "invalid_input"),
        ("The part has no solid body to box.", "invalid_input"),
        ("The part has a bounding box already ('Bounding Box')", "invalid_input"),
        ("SolidWorks couldn't take a section of that face (status 1)", "invalid_input"),
        ("SolidWorks made no coordinate system.", "feature_not_built"),
        (
            "SolidWorks drew no origin point for the coordinate system.",
            "feature_not_built",
        ),
        ("SolidWorks did not keep the colour on the face.", "feature_not_built"),
        ("Give a translate or a rotate, not both", "invalid_input"),
        ("That would delete every body in the part", "invalid_input"),
        ("A scale of 1 on every axis does nothing.", "invalid_input"),
        ("No plane or sketch named 'P9' to split with.", "invalid_input"),
        ("The body tools read a part's solid bodies; make a part", "invalid_input"),
        (
            f"COM error in x: ({DISP_E_TYPEMISMATCH}, 'Type mismatch.', None, None)",
            "com_type_mismatch",
        ),
        ("No active sketch", "no_active_sketch"),
        ("No active sketch to exit", "no_active_sketch"),
        ("No active model", "no_active_document"),
        ("No active document", "no_active_document"),
        ("Feature not found: Boss-Extrude9", "not_found"),
        ("Model file not found: C:/x.sldprt", "not_found"),
        ("Configuration 'X' does not exist", "not_found"),
        (
            "The selected face has no circular edges (face centre [30, 10, 20] mm).",
            "not_found",
        ),
        ("The selected face has no edges", "not_found"),
        ("No face found at point [1000, 1000, 1000] mm.", "not_found"),
        (
            "Error in create_sketch: face_point [5.0, 60.0, 5.0] mm is not on a "
            "flat face of the active part (No face found at point [5, 60, 5] mm.)",
            "invalid_input",
        ),
        ("The active part has no solid body faces.", "not_found"),
        (
            "Error in add_sketch_fillet: SolidWorks refused the fillet at corner "
            "[0, 0] mm: it isn't where two entities meet",
            "invalid_input",
        ),
        ("No sketch point at corner [9, 9] mm in the open sketch", "invalid_input"),
        ("No view named 'Side'. Views: Front, Top", "not_found"),
        ("No drawing views found to dimension (pictorial ...)", "not_found"),
        (
            "This operation requires a drawing document (active document type is 1).",
            "wrong_document_type",
        ),
        ("select_face_edges requires an active part document", "wrong_document_type"),
        ("save_body_as_part requires an active part document", "wrong_document_type"),
        (
            "get_material needs an active part document (active document is drawing).",
            "wrong_document_type",
        ),
        (
            "add_edge_flange needs a sheet-metal part; this part has no "
            "sheet-metal body.",
            "wrong_document_type",
        ),
        (
            "Failed to run the macro: The macro waited for the user: after 30 s "
            "a dialog was still open, 'SOLIDWORKS': 'Done' (answered 'OK').",
            "macro_waited_for_user",
        ),
        (
            "A SolidWorks dialog is open and was left for the user: 'Save?'.",
            "dialog_waiting",
        ),
        (
            "list_model_dimensions needs an active part or assembly document",
            "wrong_document_type",
        ),
        ("No dimensions found on feature 'Fillet9'", "not_found"),
        ("No entity found for 'Edge<9>'; check the name", "not_found"),
        ("No .sldmat libraries found in: C:/x", "not_found"),
        ("The active part has no sheet-metal body", "not_found"),
        (
            "A lead-in chamfers an external thread's free end (ISO 4753); a "
            "tapped hole's lead-in is a countersink at its opening.",
            "invalid_input",
        ),
        (
            "SolidWorks made no lead-in: the revolved cut of Sketch3 failed. "
            "The thread was removed again.",
            "feature_not_built",
        ),
    ],
)
def test_known_messages_are_categorised(
    classifier: ErrorClassifier, message: str, expected: str
) -> None:
    result = classifier.classify(message)

    assert result.error_type == expected
    assert result.hint


def test_hresult_from_exception_wins_over_unrelated_text(
    classifier: ErrorClassifier,
) -> None:
    exc = _ComError(RPC_S_SERVER_UNAVAILABLE, "text", None, None)

    result = classifier.classify("something odd", exc)

    assert result.error_type == "solidworks_unavailable"


def test_unrecognised_adapter_error_falls_back_to_operation_failed(
    classifier: ErrorClassifier,
) -> None:
    result = classifier.classify("Failed to create extrusion")

    assert result.error_type == OPERATION_FAILED
    assert "retry" in result.hint


def test_unrecognised_exception_uses_the_internal_fallback(
    classifier: ErrorClassifier,
) -> None:
    result = classifier.classify(
        "division by zero", ZeroDivisionError(), fallback=INTERNAL
    )

    assert result.error_type == INTERNAL
    assert "bug" in result.hint


def test_member_not_found_hint_names_unflagged_method_before_gen_py(
    classifier: ErrorClassifier,
) -> None:
    result = classifier.classify("Error in get_model_info: Member not found")

    # The common cause (an unflagged method) comes first; the stale gen_py
    # cache is only the fallback after a SolidWorks upgrade (#155).
    assert result.error_type == "com_member_not_found"
    assert result.hint.index("flagged") < result.hint.index("gen_py")
    assert "upgrade" in result.hint


def test_first_matching_rule_wins() -> None:
    rules = (
        ErrorRule("first", "h1", patterns=(r"boom",)),
        ErrorRule("second", "h2", patterns=(r"boom",)),
    )

    assert ErrorClassifier(rules).classify("boom").error_type == "first"


@pytest.mark.parametrize(
    ("message", "exc", "expected"),
    [
        ("COM error in a: (-2147352573, 'x', None, None)", None, DISP_E_MEMBERNOTFOUND),
        ("no code here", None, None),
        ("ignored", _ComError(-5, "x"), -5),
        (
            "COM error in a: (-2147352571, 'x')",
            _ComError("not-an-int"),
            DISP_E_TYPEMISMATCH,
        ),
    ],
)
def test_extract_hresult(
    message: str, exc: BaseException | None, expected: int | None
) -> None:
    assert extract_hresult(message, exc) == expected


def test_wrong_thread_is_its_own_category() -> None:
    from solidworks_mcp.tools.error_classifier import ErrorClassifier

    found = ErrorClassifier().classify(
        "get_model_info was called from thread 'w', but SolidWorks COM objects "
        "belong to the thread that called connect()."
    )

    assert found.error_type == "com_wrong_thread"
    assert "restart the MCP server" in found.hint


def test_a_feature_tree_refusal_points_at_the_features_not_the_views() -> None:
    found = ErrorClassifier().classify(
        "Error in move_feature: No feature to edit named 'Nope'. The part's "
        "features: Sketch1, Boss-Extrude1."
    )

    assert found.error_type == "invalid_input"
    assert "list_features" in found.hint
    assert "get_model_view" not in found.hint
