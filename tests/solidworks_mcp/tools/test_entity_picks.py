"""One face or edge, by a point or by its id (queue item 45). Spec: tools/entity-ids."""

from __future__ import annotations

import pytest
from pydantic import BaseModel

from solidworks_mcp.tools.entity_picks import (
    dump_with_pick,
    id_field,
    pick,
    require_one_pick,
)


class Picked(BaseModel):
    """An input that takes a face."""

    face_point: list[float] | None = None
    face_id: str | None = id_field("face")


def test_the_id_or_the_point() -> None:
    assert pick(Picked(face_id="F3"), "face") == "F3"
    assert pick(Picked(face_point=[0, 1, 2]), "face") == [0, 1, 2]
    assert pick(Picked(), "face") is None
    assert dump_with_pick(Picked(face_id="F3"), "face")["face_point"] == "F3"


@pytest.mark.parametrize(
    ("given", "optional", "fine"),
    [
        ({"face_id": "F3"}, False, True),
        ({"face_point": [0, 1, 2]}, False, True),
        ({"face_id": "F3", "face_point": [0, 1, 2]}, True, False),
        ({}, False, False),
        ({}, True, True),
    ],
)
def test_exactly_one(given: dict[str, object], optional: bool, fine: bool) -> None:
    data = Picked.model_validate(given)
    if fine:
        require_one_pick(data, "face", optional)
    else:
        with pytest.raises(ValueError, match="exactly one of face_point and face_id"):
            require_one_pick(data, "face", optional)
