"""The ``expect_document`` rules. Spec: tools/document-target."""

from __future__ import annotations

from typing import Any

import pytest

from solidworks_mcp.tools.document_target import (
    DocumentInput,
    document_matches,
    expected_document,
    refusal,
)

_PLATE = r"C:\parts\Plate.SLDPRT"


@pytest.mark.parametrize(
    "expected",
    [
        "Plate.SLDPRT",
        "plate.sldprt",
        _PLATE,
        "c:/parts/plate.sldprt",
        "  Plate.SLDPRT  ",
    ],
)
def test_a_document_is_named_by_title_path_or_file_name(expected: str) -> None:
    assert document_matches(expected, "Plate.SLDPRT", _PLATE)


@pytest.mark.parametrize(
    ("expected", "title", "path"),
    [
        ("Plate", "Plate.SLDPRT", _PLATE),
        ("Bracket.SLDPRT", "Plate.SLDPRT", _PLATE),
        ("Part1", None, ""),
        (r"C:\other\Plate.SLDPRT", None, _PLATE),
    ],
)
def test_other_names_do_not_match(expected: str, title: Any, path: Any) -> None:
    assert not document_matches(expected, title, path)


def test_an_unsaved_document_is_named_by_its_title() -> None:
    assert document_matches("Part3", "Part3", "")


def _doc(title: str, active: bool, working: bool) -> dict[str, Any]:
    return {
        "title": title,
        "path": rf"C:\parts\{title}",
        "is_active": active,
        "is_working": working,
    }


def test_the_expected_document_active_and_working_runs() -> None:
    documents = [_doc("Bracket.SLDPRT", False, False), _doc("Plate.SLDPRT", True, True)]

    assert refusal("Plate.SLDPRT", documents) is None


@pytest.mark.parametrize(
    ("documents", "words"),
    [
        (
            [_doc("Plate.SLDPRT", False, True), _doc("Bracket.SLDPRT", True, False)],
            "active document is 'Bracket.SLDPRT' and the server works on "
            "'Plate.SLDPRT'; nothing was changed. Open: Plate.SLDPRT, Bracket.SLDPRT.",
        ),
        (
            [_doc("Plate.SLDPRT", True, False), _doc("Bracket.SLDPRT", False, True)],
            "the server works on 'Bracket.SLDPRT'",
        ),
        (
            [_doc("Plate.SLDPRT", False, False)],
            "active document is none and the server works on none",
        ),
        ([], "Open: none."),
    ],
)
def test_another_document_is_refused(
    documents: list[dict[str, Any]], words: str
) -> None:
    message = refusal("Plate.SLDPRT", documents)

    assert message is not None
    assert message.startswith("Expected document 'Plate.SLDPRT' but")
    assert words in str(message)


def test_an_untitled_document_is_labelled_by_its_path() -> None:
    documents = [{"title": None, "path": "C:/x.SLDPRT", "is_active": True}]

    assert "active document is 'C:/x.SLDPRT'" in str(refusal("y", documents))


class _Input(DocumentInput):
    """A tool input with the shared field."""

    depth: float = 1.0


def test_the_field_is_read_from_an_input_model() -> None:
    arguments: dict[str, Any] = {"input_data": _Input(expect_document=" Plate.SLDPRT ")}

    assert expected_document(arguments) == "Plate.SLDPRT"


def test_the_key_is_taken_out_of_a_free_dictionary() -> None:
    arguments: dict[str, Any] = {
        "input_data": {"sides": 6, "expect_document": "Plate.SLDPRT"}
    }

    assert expected_document(arguments) == "Plate.SLDPRT"
    assert arguments == {"input_data": {"sides": 6}}


@pytest.mark.parametrize(
    "arguments",
    [
        {},
        {"input_data": _Input()},
        {"input_data": {"expect_document": "  "}},
        {"input_data": {"sides": 6}},
        {"name": "Plate"},
    ],
)
def test_no_document_is_expected(arguments: dict[str, Any]) -> None:
    assert expected_document(arguments) is None
