"""Short face and edge ids over SolidWorks references (queue item 45).

Spec: tools/entity-ids.
"""

from __future__ import annotations

import pytest

from solidworks_mcp.adapters import entity_ids as ids
from solidworks_mcp.exceptions import InputRefused

BLOCK = ids.Document("block", "Block")
BRACKET = ids.Document("bracket", "Bracket")
TOP = ids.Signature.of("plane", 1600, [0, 10, 0])
SIDE = ids.Signature.of("plane", 400, [20, 5, 0])


def never(_a: bytes, _b: bytes) -> bool:
    """SolidWorks says: not the same entity."""
    return False


def always(_a: bytes, _b: bytes) -> bool:
    """SolidWorks says: the same entity."""
    return True


@pytest.fixture
def registry() -> ids.EntityIdRegistry:
    """A registry that has issued F1, the block's top."""
    made = ids.EntityIdRegistry()
    assert made.identify("face", b"top", TOP, BLOCK, never) == "F1"
    return made


def test_equal_bytes_are_the_same_id(registry: ids.EntityIdRegistry) -> None:
    assert registry.identify("face", b"top", SIDE, BLOCK, never) == "F1"


def test_new_bytes_are_recognised_by_asking_solidworks(
    registry: ids.EntityIdRegistry,
) -> None:
    assert registry.identify("face", b"top, rebuilt", TOP, BLOCK, always) == "F1"
    # The newest bytes are kept, so the next listing needs no question.
    assert registry.find("F1", BLOCK).reference == b"top, rebuilt"


def test_solidworks_is_only_asked_about_matching_geometry(
    registry: ids.EntityIdRegistry,
) -> None:
    assert registry.identify("face", b"side", SIDE, BLOCK, always) == "F2"


def test_a_different_entity_with_matching_geometry_gets_its_own_id(
    registry: ids.EntityIdRegistry,
) -> None:
    assert registry.identify("face", b"other", TOP, BLOCK, never) == "F2"


def test_edges_count_separately(registry: ids.EntityIdRegistry) -> None:
    line = ids.Signature.of("line", 40, [0, 10, 20])
    assert registry.identify("edge", b"top", line, BLOCK, always) == "E1"


def test_equal_bytes_in_another_document_are_another_entity(
    registry: ids.EntityIdRegistry,
) -> None:
    assert registry.identify("face", b"top", TOP, BRACKET, always) == "F2"
    with pytest.raises(InputRefused, match="F1 belongs to another document, Block"):
        registry.find("F1", BRACKET)


def test_a_renamed_document_keeps_its_ids(registry: ids.EntityIdRegistry) -> None:
    renamed = ids.Document("block", "Plate")
    assert registry.identify("face", b"top", TOP, renamed, never) == "F1"
    assert registry.find("F1", renamed, "face").document.title == "Plate"


@pytest.mark.parametrize(
    ("entity_id", "kind", "words"),
    [
        ("F999", "face", "F999 was never issued; list_faces"),
        ("E1", "", "E1 was never issued; list_edges"),
        ("Face<1>", "face", "'Face<1>' is not an id"),
        ("F0", "", "'F0' is not an id"),
        ("F1", "edge", "F1 is an id of a face, and this takes an edge"),
        ("E1", "face", "E1 is an id of an edge, and this takes a face"),
    ],
)
def test_bad_ids_are_refused(
    registry: ids.EntityIdRegistry, entity_id: str, kind: str, words: str
) -> None:
    with pytest.raises(InputRefused, match=words):
        registry.find(entity_id, BLOCK, kind)


@pytest.mark.parametrize(
    ("state", "words"),
    [
        (ids.REFERENCE_DELETED, "a later feature removed or split it"),
        (ids.REFERENCE_SUPPRESSED, "is suppressed or rolled back"),
        (6, "a later feature removed or split it"),
        (1, "no longer names a face in this part"),
    ],
)
def test_stale_reasons(registry: ids.EntityIdRegistry, state: int, words: str) -> None:
    reason = ids.stale_reason(registry.find("F1", BLOCK), state)
    assert words in reason
    assert "list the faces again" in reason


def test_a_value_either_side_of_a_rounding_step_still_matches() -> None:
    below = ids.Signature.of("plane", 1600.4, [0, 10.0049, 0])
    above = ids.Signature.of("plane", 1600.6, [0, 10.0051, 0])
    assert below != above
    assert below.matches(above)


def test_the_same_face_moved_resembles_but_does_not_match() -> None:
    lower = ids.Signature.of("plane", 1600, [0, 8, 0])
    assert TOP.resembles(lower)
    assert not TOP.matches(lower)
