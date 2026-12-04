"""Short face and edge ids over SolidWorks references (queue item 45).

Spec: tools/entity-ids.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from solidworks_mcp.adapters import entity_ids as ids
from solidworks_mcp.exceptions import InputRefused

TOP = [0.0, 10.0, 0.0]


def gone(_entity: ids.KnownEntity) -> bytes | None:
    """SolidWorks no longer finds the entity."""
    return None


def listing(
    registry: ids.EntityIdRegistry,
    document: ids.Document,
    follow: Callable[[ids.KnownEntity], bytes | None] = gone,
) -> ids.IdListing:
    """One call's listing."""
    return ids.IdListing(registry, document, follow)


@pytest.fixture
def registry() -> ids.EntityIdRegistry:
    """An empty registry."""
    return ids.EntityIdRegistry()


@pytest.fixture
def block(registry: ids.EntityIdRegistry) -> ids.Document:
    """An open part with one id issued: F1, its top."""
    document = registry.document("monday", "Block", list)
    assert listing(registry, document).identify("face", b"top", TOP, "Boss1") == "F1"
    return document


def test_equal_bytes_are_the_same_id(
    registry: ids.EntityIdRegistry, block: ids.Document
) -> None:
    assert listing(registry, block).identify("face", b"top", TOP, "Boss1") == "F1"


def test_new_bytes_are_recognised_by_re_reading_the_old_reference(
    registry: ids.EntityIdRegistry, block: ids.Document
) -> None:
    asked: list[str] = []

    def follow(entity: ids.KnownEntity) -> bytes:
        asked.append(entity.id)
        return b"top, cut into"

    call = listing(registry, block, follow)

    assert call.identify("face", b"top, cut into", [1, 10, 0], "Boss1") == "F1"
    assert call.identify("face", b"side", [20, 5, 0], "Boss1") == "F2"
    assert asked == ["F1"]  # once per call, whatever is new
    assert registry.find("F1", block).point_mm == (1, 10, 0)


def test_a_face_that_is_gone_keeps_its_reference_for_its_return(
    registry: ids.EntityIdRegistry, block: ids.Document
) -> None:
    assert listing(registry, block).identify("face", b"new", TOP, "Cut1") == "F2"
    assert listing(registry, block).identify("face", b"top", TOP, "Boss1") == "F1"


def test_edges_count_separately(
    registry: ids.EntityIdRegistry, block: ids.Document
) -> None:
    assert listing(registry, block).identify("edge", b"top", TOP, "Boss1") == "E1"


def test_another_document_has_its_own_ids(
    registry: ids.EntityIdRegistry, block: ids.Document
) -> None:
    bracket = registry.document("tuesday", "Bracket", list)

    # Following is never asked about another document's ids.
    call = listing(registry, bracket, lambda e: pytest.fail(e.id))
    assert call.identify("face", b"top", TOP, "Boss1") == "F2"
    with pytest.raises(InputRefused, match="F1 belongs to another document, Block"):
        registry.find("F1", bracket)


def test_a_save_as_keeps_the_ids(
    registry: ids.EntityIdRegistry, block: ids.Document
) -> None:
    saved = registry.document("monday", "Plate", lambda: ["Plate"])

    assert saved.key == block.key
    assert registry.find("F1", saved, "face").id == "F1"
    other = registry.document("tuesday", "Bracket", list)
    with pytest.raises(InputRefused, match="another document, Plate"):
        registry.find("F1", other)


def test_a_copy_open_beside_its_original_is_another_document(
    registry: ids.EntityIdRegistry, block: ids.Document
) -> None:
    copy = registry.document("monday", "Copy", lambda: ["Block", "Copy"])

    assert copy.key != block.key
    assert registry.document("monday", "Block", list).key == block.key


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
    registry: ids.EntityIdRegistry,
    block: ids.Document,
    entity_id: str,
    kind: str,
    words: str,
) -> None:
    with pytest.raises(InputRefused, match=words):
        registry.find(entity_id, block, kind)


@pytest.mark.parametrize(
    ("suppressed", "words"),
    [
        (False, "F1 no longer exists: a later feature removed or split it"),
        (True, "F1 can't be reached: Boss1, which made it, is suppressed"),
    ],
)
def test_stale_reasons(
    registry: ids.EntityIdRegistry, block: ids.Document, suppressed: bool, words: str
) -> None:
    reason = ids.stale_reason(registry.find("F1", block), suppressed)

    assert words in reason
    assert "list the faces again" in reason


def test_a_pick_is_a_point_or_an_id() -> None:
    ids.check_pick("E12", "edge_point")
    ids.check_pick([0, 1, 2], "edge_point")
    with pytest.raises(InputRefused, match=r"edge_point must be \[x, y, z\] in mm"):
        ids.check_pick([0, 1], "edge_point")
    assert ids.pick_name("E12") == "E12"
    assert ids.pick_name((0, 1, 2)) == "[0, 1, 2] mm"
