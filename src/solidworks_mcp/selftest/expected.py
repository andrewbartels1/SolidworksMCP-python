"""The selftest's hand calculations: every value it expects, and why.

Lengths are mm, volumes mm³. The block is sketched on the Top Plane, so in
a Y-up part it spans x -20..20, y 0..10 (the extrude) and z -10..10. Every
size and point here is written for a Y-up part; :func:`in_template` turns it
onto the axes of the part template in use (a Z-up template's Top Plane faces
+Z), found by :func:`up_axis` from where the block was extruded.
"""

from __future__ import annotations

import math

#: Volume within 0.01 % of the hand calculation.
VOLUME_TOLERANCE = 1e-4
#: Lengths within 0.01 mm.
LENGTH_TOLERANCE_MM = 0.01

# The block: a 40 x 20 mm rectangle centred on the origin, extruded 10 mm.
BLOCK_X_MM, BLOCK_Z_MM, BLOCK_HEIGHT_MM = 40.0, 20.0, 10.0
BLOCK_BOX_MM = [BLOCK_X_MM, BLOCK_HEIGHT_MM, BLOCK_Z_MM]
BLOCK_VOLUME_MM3 = BLOCK_X_MM * BLOCK_Z_MM * BLOCK_HEIGHT_MM  # 8,000

# The hole: a Ø10 circle at the origin, cut through all.
HOLE_RADIUS_MM = 5.0
HOLE_VOLUME_MM3 = BLOCK_VOLUME_MM3 - math.pi * HOLE_RADIUS_MM**2 * BLOCK_HEIGHT_MM
# = 8,000 - π·5²·10 = 7,214.60

# The fillet: r 2 on the 40 mm top edge at z = 10, picked by its midpoint
# (in metres, as the tool takes edge points). A fillet of radius r along an
# edge of length L removes the corner square less a quarter circle:
# (1 - π/4)·r²·L.
FILLET_RADIUS_MM = 2.0
FILLET_EDGE_M = [0.0, 0.01, 0.01]
FILLET_VOLUME_MM3 = (
    HOLE_VOLUME_MM3 - (1 - math.pi / 4) * FILLET_RADIUS_MM**2 * BLOCK_X_MM
)
# = 7,214.602 - 34.336 = 7,180.27

# The pin: a Ø9.5 circle extruded 20 mm; 0.25 mm clearance in the Ø10 hole.
PIN_RADIUS_MM = 4.75
PIN_LENGTH_MM = 20.0
PIN_BOX_MM = [2 * PIN_RADIUS_MM, PIN_LENGTH_MM, 2 * PIN_RADIUS_MM]
PIN_VOLUME_MM3 = math.pi * PIN_RADIUS_MM**2 * PIN_LENGTH_MM  # 1,417.64

# The assembly: the pin concentric in the hole, its bottom flush with the
# block's. Face points are in each part's own coordinates, in mm.
HOLE_WALL_POINT = [HOLE_RADIUS_MM, BLOCK_HEIGHT_MM / 2, 0.0]
PIN_SIDE_POINT = [PIN_RADIUS_MM, PIN_LENGTH_MM / 2, 0.0]
BLOCK_BOTTOM_POINT = [-15.0, 0.0, 0.0]  # clear of the hole
PIN_BOTTOM_POINT = [0.0, 0.0, 0.0]
COMPONENT_COUNT = 2
MATE_COUNT = 2

# The drawing: one isometric view of the block.
DRAWING_VIEW_COUNT = 1


#: The up axis of a Y-up part: index 1 (y), facing +.
Y_UP = (1, 1)
_AXIS_NAMES = "XYZ"


def up_axis(low: list[float], high: list[float]) -> tuple[int, int] | None:
    """The axis the block was extruded along, from its box; None if none fits.

    The block's sketch is centred on the origin, so only the extrude's axis
    runs from 0 to the block's height (or from minus the height to 0).

    Args:
        low: The block's box corner nearest minus infinity, in mm.
        high: The opposite corner, in mm.

    Returns:
        tuple[int, int] | None: The axis index (0 x, 1 y, 2 z) and its sign.
    """
    for index, (lo, hi) in enumerate(zip(low, high, strict=True)):
        for sign, start, end in ((1, lo, hi), (-1, -hi, -lo)):
            if (
                abs(start) <= LENGTH_TOLERANCE_MM
                and abs(end - BLOCK_HEIGHT_MM) <= LENGTH_TOLERANCE_MM
            ):
                return index, sign
    return None


def axis_name(up: tuple[int, int]) -> str:
    """The up axis in words, e.g. ``+Z``."""
    index, sign = up
    return ("+" if sign > 0 else "-") + _AXIS_NAMES[index]


def in_template(
    values: list[float], up: tuple[int, int], size: bool = False
) -> list[float]:
    """A Y-up point or size, on the axes of a part whose up axis is ``up``.

    The axes turn in a cycle, so they stay right-handed: y lands on the up
    axis, and on a Z-up part (x, y, z) becomes (z, x, y). The selftest's parts
    are symmetric about their up axis, so a point's other signs don't matter.

    Args:
        values: A point or a size, written for a Y-up part.
        up: The part's up axis, from :func:`up_axis`.
        size: True for a size, which keeps its sign.

    Returns:
        list[float]: The same point or size on the part's axes.
    """
    index, sign = up
    shift = index - 1
    turned = [0.0, 0.0, 0.0]
    for axis, value in enumerate(values):
        turned[(axis + shift) % 3] = value
    if not size:
        turned[index] *= sign
    return [value + 0.0 for value in turned]


def edge_name(point_m: list[float]) -> str:
    """An edge point as ``add_fillet`` takes it: ``"x,y,z"`` in metres."""
    return ",".join(f"{value + 0.0:g}" for value in point_m)
