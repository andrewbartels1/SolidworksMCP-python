"""The shared rule for whether a feature changed the part's volume."""

from __future__ import annotations

import pytest

from solidworks_mcp.adapters.volume_rules import volume_changed


@pytest.mark.parametrize(
    ("before", "after", "changed"),
    [
        (54082.8, 54047.7, True),  # a mirrored slot, 0.065 %
        (100000.0, 99993.72, True),  # a 2 mm hole in a plate, 0.006 %
        (1e9, 1e9 - 283.0, True),  # a 6 mm hole in a cubic metre
        (0.01, 0.0099, True),  # a tiny part
        (0.0, 12.0, True),  # the first feature
        (54082.8, 54082.8, False),
        (54082.8, 54082.8 * (1 + 1e-9), False),  # rounding
        (0.0, 0.0, False),
        (0.0, 1e-7, False),
    ],
)
def test_volume_changed(before: float, after: float, changed: bool) -> None:
    assert volume_changed(before, after) is changed
    assert volume_changed(after, before) is changed
