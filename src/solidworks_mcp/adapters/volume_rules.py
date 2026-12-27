"""When a feature counts as having changed a part's volume.

SolidWorks can return a feature that built nothing, so several tools read the
volume before and after and refuse a result that didn't change. The limit is
one shared rule, because a limit set too high refuses real work: a ring of
shallow teeth or a mirrored slot removes well under 0.1 % of a part.
"""

from __future__ import annotations

#: The share of the volume below which a difference is rounding, not a change.
#: Reading an unchanged body twice gives the same number to about 1e-12;
#: ``add_fillet`` has used this limit on real parts since 2.0.0.
UNCHANGED = 1e-7
#: The same limit for a part too small for a share of its volume, in mm³.
UNCHANGED_MM3 = 1e-6


def volume_changed(before: float, after: float) -> bool:
    """Whether a feature really changed the volume.

    Args:
        before: The volume before, in mm³.
        after: The volume after, in mm³.

    Returns:
        bool: False when the two differ by no more than rounding.

    Example:
        >>> volume_changed(54082.8, 54047.7)
        True
        >>> volume_changed(54082.8, 54082.8)
        False
    """
    limit = max(UNCHANGED * max(abs(before), abs(after)), UNCHANGED_MM3)
    return abs(after - before) > limit
