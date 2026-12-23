"""Overlap-free placement of drawing dimensions (pure geometry, no COM).

Rule enforced: **nothing on the sheet may overlap.** A dimension's text box must
not intersect another dimension's text, be crossed by another dimension's lines,
sit on any view's geometry, touch an obstacle (title block, view captions, note
blocks) or leave the working area of the frame. A dimension's lines must not
cross another view, and its extension lines must not run across its own view to
the far side.

``InsertModelAnnotations3`` places imported dimensions where they sit in the
model sketch, which on a drawing view lands them *inside* the view outline, on
top of the part and of each other (measured live on SW 2025).

:func:`plan_layout` moves each dimension outside its view, following the
A3 drafting standard
(``drawing_standard.py``): horizontal dimensions in rows above/below the part, rows 7 mm
apart; vertical dimensions in columns left/right, 9 mm apart; the first row
8 mm from the outline, on the side its extension lines start from. Others
(diameters, radii, angles) keep their leader on the feature and step their
text outward from it. Rows are filled shortest span first, so the extension lines of longer
outer dimensions clear the inner text. Every candidate position is checked
against everything already placed; the first free one wins, and one that leaves
the longer dimensions' extension lines a way out is preferred. A short
dimension's text that sits beside its extension lines may change sides.

All coordinates are sheet metres; boxes and segments are ``(x0, y0, x1, y1)``.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any

Box = tuple[float, float, float, float]
Segment = tuple[float, float, float, float]

#: Clearance kept around every text box when testing overlaps (0.75 mm).
TEXT_PADDING = 0.00075
#: First row of dimensions: 8 mm from the part outline.
FIRST_OFFSET = 0.008
#: Horizontal-dimension rows 7 mm apart.
ROW_PITCH = 0.007
#: Vertical-dimension columns 9 mm apart.
COLUMN_PITCH = 0.009
#: Gap used when a text box is bigger than the standard pitch allows.
STACK_GAP = 0.0035
#: Outward steps tried per side before giving up on that side.
MAX_STEPS = 12
#: A leader's text is tried every 4 mm outward from its feature.
LEADER_STEP = 0.004
#: Another view's outline is grown by 0.2 mm, so a line along its edge counts.
EDGE_TOLERANCE = 0.0002
#: More than 1 mm of a line on another view is a crossing; touching is not.
MIN_CROSSING = 0.001
#: A leader is planned at least 2 mm from any text. SolidWorks attaches it to
#: its text a little differently from the model here, and a leader planned to
#: just miss a "10" grazed it (seen live on SW 2026); the check stays exact.
LEADER_CLEARANCE = 0.002
#: A leader's text may sit inside its own view (a hole note on a plate) when
#: it is this far inside the view's outline ...
INSIDE_MARGIN = 0.008
#: ... and this far from every point a dimension starts from (hole centres,
#: edge points, the leader's own hole), the features the view shows there.
FEATURE_CLEARANCE = 0.006


def _grown(box: Box, by: float) -> Box:
    """``box`` grown by ``by`` on every side."""
    return (box[0] - by, box[1] - by, box[2] + by, box[3] + by)


def shown_length(text: str) -> int:
    """Characters a dimension's text shows: each SolidWorks code is one symbol.

    ``IDisplayData::GetTextAtIndex`` returns codes such as ``<MOD-DIAM>``
    for the Ø sign; counted as typed, they make the text look three times
    wider than it is drawn.
    """
    return len(re.sub(r"<[^<>]*>", "X", text).strip())


def text_box(x: float, y: float, width: float, height: float, angle: float) -> Box:
    """Sheet box of a text run anchored at its lower-left corner and turned.

    ``IDisplayData`` gives each text's lower-left corner, length, height and
    angle. A vertical dimension's text is turned 90 degrees, so it runs up the
    sheet from that corner and lies to its left (measured live on SW 2026).

    Args:
        x: Lower-left corner x.
        y: Lower-left corner y.
        width: Text length along its baseline.
        height: Text height.
        angle: Baseline angle in radians, counter-clockwise.

    Returns:
        Box: The axis-aligned box around the turned text.
    """
    c, s = math.cos(angle), math.sin(angle)
    corners = [(0.0, 0.0), (width, 0.0), (0.0, height), (width, height)]
    xs = [x + u * c - v * s for u, v in corners]
    ys = [y + u * s + v * c for u, v in corners]
    return (min(xs), min(ys), max(xs), max(ys))


def crosses_other_view(
    lines: list[Segment], own_view: str, outlines: dict[str, Box]
) -> str | None:
    """Return the first other view any of ``lines`` runs across or along.

    A dimension's extension lines start on its own view's geometry, so its own
    outline is exempt. On any other view, more than :data:`MIN_CROSSING` of a
    line inside that outline (grown by :data:`EDGE_TOLERANCE`, so a line lying
    along its edge counts) is a crossing; a line ending at the edge is not.
    Measured live on SW 2026: a front view's height dimension parked beyond
    the side view drew its extension lines along the side view's top and
    bottom edges, straight across it.

    Args:
        lines: The dimension's line segments.
        own_view: The view the dimension belongs to.
        outlines: View name -> view outline.

    Returns:
        str | None: The crossed view's name, or ``None`` when clear.
    """
    t = EDGE_TOLERANCE
    for view, o in outlines.items():
        if view == own_view:
            continue
        grown = (o[0] - t, o[1] - t, o[2] + t, o[3] + t)
        if any(length_inside(s, grown) > MIN_CROSSING for s in lines):
            return view
    return None


@dataclass
class DimensionGeometry:
    """One drawing dimension as read from ``IAnnotation::GetDisplayData``.

    Attributes:
        key: Stable identifier (view name + index).
        view: Owning view name.
        text_box: Current text box on the sheet.
        position: ``IAnnotation::GetPosition`` (x, y) - what ``SetPosition`` moves.
        lines: Every line segment of the dimension (extension + dimension lines).
        orientation: ``"h"``, ``"v"`` or ``None``; set by :func:`plan_layout`.
        span: Distance between the extension lines (0 when unknown).
    """

    key: str
    view: str
    text_box: Box
    position: tuple[float, float]
    lines: list[Segment] = field(default_factory=list)
    orientation: str | None = None
    span: float = 0.0


def attach_boxes(dims: list[DimensionGeometry], attached: dict[str, Box]) -> None:
    """Grow each dimension's text box by what hangs off it, such as a GD&T frame.

    A frame attached to a dimension moves with it, so its box is given
    relative to the dimension's position and counts as part of its text.

    Args:
        dims: Dimensions as read; updated in place.
        attached: Dimension key -> box relative to that dimension's position.
    """
    for dim in dims:
        rel = attached.get(dim.key)
        if rel is None:
            continue
        x, y = dim.position
        tb = dim.text_box
        dim.text_box = (
            min(tb[0], x + rel[0]),
            min(tb[1], y + rel[1]),
            max(tb[2], x + rel[2]),
            max(tb[3], y + rel[3]),
        )


def box_overlap(a: Box, b: Box, pad: float = 0.0) -> bool:
    """Return True when two boxes intersect (after growing each by ``pad``)."""
    return not (
        a[2] + pad <= b[0] - pad
        or b[2] + pad <= a[0] - pad
        or a[3] + pad <= b[1] - pad
        or b[3] + pad <= a[1] - pad
    )


def inside(box: Box, area: Box) -> bool:
    """Return True when ``box`` lies entirely within ``area``."""
    return (
        area[0] <= box[0]
        and box[2] <= area[2]
        and area[1] <= box[1]
        and box[3] <= area[3]
    )


def segment_hits_box(seg: Segment, box: Box) -> bool:
    """Liang-Barsky clip: True when the segment passes through the box."""
    x0, y0, x1, y1 = seg
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for p, q in (
        (-dx, x0 - box[0]),
        (dx, box[2] - x0),
        (-dy, y0 - box[1]),
        (dy, box[3] - y0),
    ):
        if abs(p) < 1e-12:
            if q < 0:
                return False
            continue
        t = q / p
        if p < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return False
    return True


def length_inside(seg: Segment, box: Box) -> float:
    """Length of the part of a segment that lies inside a box (Liang-Barsky).

    Args:
        seg: The segment.
        box: The box.

    Returns:
        float: 0.0 when the segment misses the box.
    """
    x0, y0, x1, y1 = seg
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for p, q in (
        (-dx, x0 - box[0]),
        (dx, box[2] - x0),
        (-dy, y0 - box[1]),
        (dy, box[3] - y0),
    ):
        if abs(p) < 1e-12:
            if q < 0:
                return 0.0
            continue
        t = q / p
        if p < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return 0.0
    return float((t1 - t0) * (dx * dx + dy * dy) ** 0.5)


def shift_box(box: Box, dx: float, dy: float) -> Box:
    """Translate a box."""
    return (box[0] + dx, box[1] + dy, box[2] + dx, box[3] + dy)


def classify(lines: list[Segment]) -> tuple[str | None, float, list[float]]:
    """Work out orientation, span and extension-line coordinates.

    SolidWorks returns a linear dimension's two extension lines first. Both
    vertical means a horizontal dimension (their x values are the span ends);
    both horizontal means a vertical one.

    Returns:
        tuple: orientation, span, and the two extension-line coordinates.
    """
    if len(lines) >= 2:
        a, b = lines[0], lines[1]
        tol = 1e-6
        if abs(a[0] - a[2]) < tol and abs(b[0] - b[2]) < tol and abs(a[0] - b[0]) > tol:
            return "h", abs(a[0] - b[0]), sorted([a[0], b[0]])
        if abs(a[1] - a[3]) < tol and abs(b[1] - b[3]) < tol and abs(a[1] - b[1]) > tol:
            return "v", abs(a[1] - b[1]), sorted([a[1], b[1]])
    return None, 0.0, []


def extension_origins(dim: DimensionGeometry) -> list[float]:
    """Where each extension line starts on the part, across the dimension.

    An extension line runs from the part to just past the dimension line, so
    its start is the end farther from the text: a y for a horizontal
    dimension, an x for a vertical one.

    Args:
        dim: The dimension.

    Returns:
        list[float]: One coordinate per extension line; empty for a leader.
    """
    orient = classify(dim.lines)[0]
    if orient is None:
        return []
    axis = 1 if orient == "h" else 0
    centre = (dim.text_box[axis] + dim.text_box[axis + 2]) / 2.0
    return [
        max((s[axis], s[axis + 2]), key=lambda c: abs(c - centre))
        for s in dim.lines[:2]
    ]


def describe_conflicts(
    dims: list[DimensionGeometry],
    outlines: dict[str, Box],
    overlaps: list[dict[str, str]],
) -> list[dict[str, Any]]:
    """The geometry behind each dimension that is still in conflict, in mm.

    ``arrange_dimensions`` reports this with an error, so a failure can be
    diagnosed from the reply alone: which way the dimension runs, where its
    lines and text are, where its extension lines start, and its view's
    outline. Added in 2.2.0, to diagnose a section dimension whose extension
    line crossed its own view in some runs only.

    Args:
        dims: Every dimension, as read back after arranging.
        outlines: View name -> outline.
        overlaps: :func:`find_overlaps`' result.

    Returns:
        list[dict[str, Any]]: One entry per dimension named in ``overlaps``,
        in the order first named: ``key``, ``view``, ``orientation``,
        ``text_box_mm``, ``lines_mm``, ``extension_origins_mm`` and
        ``view_outline_mm``.

    Example:
        >>> describe_conflicts(dims, outlines, find_overlaps(dims, outlines))  # doctest: +SKIP
        [{'key': 'Section View A-A#0', 'orientation': 'h', ...}]
    """
    by_key = {d.key: d for d in dims}
    named = list(dict.fromkeys(o["dimension"] for o in overlaps))

    def mm(values: Any) -> list[float]:
        return [round(float(v) * 1000.0, 3) for v in values]

    out: list[dict[str, Any]] = []
    for key in named:
        dim = by_key.get(key)
        if dim is None:
            # A conflict can name something that isn't a dimension (a view,
            # the frame); only dimensions have geometry to describe.
            continue
        outline = outlines.get(dim.view)
        out.append(
            {
                "key": key,
                "view": dim.view,
                "orientation": classify(dim.lines)[0],
                "text_box_mm": mm(dim.text_box),
                "lines_mm": [mm(line) for line in dim.lines],
                "extension_origins_mm": mm(extension_origins(dim)),
                "view_outline_mm": mm(outline) if outline is not None else None,
            }
        )
    return out


def _starts_on_both_halves(dim: DimensionGeometry, outline: Box) -> bool:
    """Whether the extension lines start on both halves of the view.

    Seen live on SW 2026 (2.2.0): a section's auto-dimension can attach one
    extension line to a point in the top half and the other to a point in
    the bottom half. Then the dimension crosses its view on whichever side
    it goes, so that crossing is the drawing's, not a misplaced dimension.

    Args:
        dim: A linear dimension.
        outline: Its view's outline.

    Returns:
        bool: ``True`` when one extension line starts below the view's middle
        and another above it (left and right for a vertical dimension).
    """
    origins = extension_origins(dim)
    if not origins:
        return False
    axis = 1 if classify(dim.lines)[0] == "h" else 0
    middle = (outline[axis] + outline[axis + 2]) / 2.0
    return min(origins) < middle < max(origins)


def crosses_own_view(dim: DimensionGeometry, outline: Box) -> bool:
    """True when an extension line runs across its own view to the far side
    and the dimension had a side where it would not.

    Measured live on SW 2026: a height dimension moved from the left of the
    top view to its right drew both extension lines straight across the view.
    When the extension lines start on both halves of the view
    (:func:`_starts_on_both_halves`), every side crosses it, so the crossing
    isn't reported; the planner puts such a dimension on the side where the
    lines cross least (:func:`_side_order`). Fixed in 2.2.0: before, that
    case was an overlap no pass could clear.

    Args:
        dim: The dimension.
        outline: Its view's outline.

    Returns:
        bool: ``False`` for leaders, which have no extension lines.
    """
    if _starts_on_both_halves(dim, outline):
        return False
    axis = 1 if classify(dim.lines)[0] == "h" else 0
    low, high = outline[axis], outline[axis + 2]
    middle = (low + high) / 2.0
    for start, line in zip(extension_origins(dim), dim.lines, strict=False):
        end = line[axis + 2] if line[axis] == start else line[axis]
        if (start < middle and end > high) or (start > middle and end < low):
            return True
    return False


def _side_order(
    origins: list[float], low: float, high: float, near: str, far: str
) -> list[str]:
    """The sides to try for a linear dimension, best first.

    Each extension line starts on the side nearer its origin. When they
    start on both halves of the view, both sides are possible and both
    cross the view; the side where the extension lines cross less of it
    comes first (Added in 2.2.0).

    Args:
        origins: Where the extension lines start, along the measuring axis.
        low: The view's low edge on that axis (bottom or left).
        high: The view's high edge (top or right).
        near: The side name past ``high`` (``"above"`` or ``"right"``).
        far: The side name past ``low`` (``"below"`` or ``"left"``).

    Returns:
        list[str]: One or two side names, the one to try first first.

    Example:
        >>> _side_order([0.356, 0.336], 0.3266, 0.3634, "above", "below")
        ['above', 'below']
    """
    middle = (low + high) / 2.0
    sides = list(dict.fromkeys(near if o >= middle else far for o in origins))
    if len(sides) < 2:
        return sides
    # Length of view each side's extension lines would cross: going past
    # `high`, a line runs from its origin up to `high`; past `low`, down.
    crossing = {
        near: sum(high - o for o in origins),
        far: sum(o - low for o in origins),
    }
    return sorted(sides, key=lambda side: crossing[side])


def leader_anchor(dim: DimensionGeometry) -> tuple[float, float] | None:
    """Where a leader (diameter, radius) meets the part: the line end farthest from the text.

    Args:
        dim: The dimension.

    Returns:
        tuple[float, float] | None: The anchor, or ``None`` with no lines.
    """
    cx = (dim.text_box[0] + dim.text_box[2]) / 2.0
    cy = (dim.text_box[1] + dim.text_box[3]) / 2.0
    ends = [(s[0], s[1]) for s in dim.lines] + [(s[2], s[3]) for s in dim.lines]
    if not ends:
        return None
    return max(ends, key=lambda p: (p[0] - cx) ** 2 + (p[1] - cy) ** 2)


def feature_points(
    dims: list[DimensionGeometry], view: str, outline: Box, skip: str | None = None
) -> list[tuple[float, float]]:
    """Points inside a view where its dimensions start: its features.

    Every line end of the view's dimensions (but ``skip``'s) that lies inside
    the outline: extension lines start on holes and edges, leaders on the
    feature they point at.
    """
    inner = _grown(outline, -0.0005)
    return [
        p
        for d in dims
        if d.view == view and d.key != skip
        for s in d.lines
        for p in ((s[0], s[1]), (s[2], s[3]))
        if inner[0] < p[0] < inner[2] and inner[1] < p[1] < inner[3]
    ]


def clear_inside(box: Box, outline: Box, points: list[tuple[float, float]]) -> bool:
    """True when ``box`` sits well inside ``outline`` and clear of ``points``."""
    room = _grown(outline, -INSIDE_MARGIN)
    if not (
        room[0] <= box[0]
        and room[1] <= box[1]
        and box[2] <= room[2]
        and box[3] <= room[3]
    ):
        return False
    near = _grown(box, FEATURE_CLEARANCE)
    return not any(
        near[0] <= x <= near[2] and near[1] <= y <= near[3] for x, y in points
    )


def _leader_inside(
    dim: DimensionGeometry, dims: list[DimensionGeometry], outline: Box
) -> bool:
    """A leader whose text sits clear inside its own view (see :func:`clear_inside`)."""
    anchor = leader_anchor(dim)
    if classify(dim.lines)[0] is not None or anchor is None:
        return False
    points = [*feature_points(dims, dim.view, outline, skip=dim.key), anchor]
    return clear_inside(dim.text_box, outline, points)


def _inside_candidates(
    dim: DimensionGeometry, outline: Box, anchor: tuple[float, float]
) -> list[tuple[str, float, float]]:
    """Moves putting a leader's text inside its view, toward the view's centre.

    ``anchor`` is where the leader meets the part (:func:`leader_anchor`).
    """
    tb = dim.text_box
    w, h = tb[2] - tb[0], tb[3] - tb[1]
    cx, cy = (tb[0] + tb[2]) / 2.0, (tb[1] + tb[3]) / 2.0
    ox, oy = (outline[0] + outline[2]) / 2.0, (outline[1] + outline[3]) / 2.0
    ux, uy = ox - anchor[0], oy - anchor[1]
    length = math.hypot(ux, uy) or 1.0
    ux, uy = ux / length, uy / length
    out = []
    for step in range(2 * MAX_STEPS):
        reach = FIRST_OFFSET + step * LEADER_STEP
        tx = anchor[0] + ux * reach + math.copysign(w / 2.0, ux)
        ty = anchor[1] + uy * reach + math.copysign(h / 2.0, uy)
        out.append(("inside", tx - cx, ty - cy))
    return out


def _leader_to(anchor: tuple[float, float], box: Box) -> Segment:
    """The leader from ``anchor`` to the nearest point of the text ``box``."""
    x = min(max(anchor[0], box[0]), box[2])
    y = min(max(anchor[1], box[1]), box[3])
    return (anchor[0], anchor[1], x, y)


def _flip(dim: DimensionGeometry) -> float | None:
    """The move taking a short dimension's text to its other side.

    When the text doesn't fit between the extension lines SolidWorks puts it
    beside them; it can sit beside either one.

    Args:
        dim: The dimension.

    Returns:
        float | None: The move along the dimension, or ``None`` when the text
        sits between the extension lines or the dimension is a leader.
    """
    orient, _span, ends = classify(dim.lines)
    if orient is None:
        return None
    axis = 0 if orient == "h" else 1
    low, high = dim.text_box[axis], dim.text_box[axis + 2]
    if high > ends[0] and low < ends[1]:
        return None
    return ends[0] + ends[1] - low - high


def _moved_arrows(dim: DimensionGeometry, dx: float, dy: float) -> list[Segment]:
    """The dimension line and arrows as they are drawn, after a move.

    A dimension too short for its arrows has them outside, reaching past the
    extension lines, so they can run through a neighbour's text (measured
    live on SW 2027: 6.4 mm past on a 6 mm dimension). They move with the
    text away from the view, and swap sides when the text does.

    Args:
        dim: A linear dimension.
        dx: The text's move in x.
        dy: The text's move in y.

    Returns:
        list[Segment]: Every line after the two extension lines, moved.
    """
    orient, _span, ends = classify(dim.lines)
    drawn = dim.lines[2:]
    total = sum(ends)
    if orient == "h":
        if dx:
            drawn = [(total - a, b, total - c, d) for a, b, c, d in drawn]
        return [(a, b + dy, c, d + dy) for a, b, c, d in drawn]
    if dy:
        drawn = [(a, total - b, c, total - d) for a, b, c, d in drawn]
    return [(a + dx, b, c + dx, d) for a, b, c, d in drawn]


def _reserved_lines(
    dim: DimensionGeometry, outlines: dict[str, Box], sheet: Box | None
) -> list[Segment]:
    """Where a linear dimension's extension lines will run, wherever it lands.

    Text placed here blocks the dimension from every row on its side.

    Args:
        dim: A dimension still to be placed.
        outlines: View name -> view outline.
        sheet: Working area of the frame, when known.

    Returns:
        list[Segment]: Its extension lines carried out from the view to the
        edge of the sheet (or the farthest row); empty for a leader.
    """
    outline = outlines.get(dim.view)
    orient, _span, ends = classify(dim.lines)
    if outline is None or orient is None:
        return []
    axis = 1 if orient == "h" else 0
    low, high = outline[axis], outline[axis + 2]
    side = _side_order(extension_origins(dim), low, high, "high", "low")[0]
    reach = FIRST_OFFSET + MAX_STEPS * COLUMN_PITCH
    if side == "high":
        start, stop = high, sheet[axis + 2] if sheet else high + reach
    else:
        start, stop = low, sheet[axis] if sheet else low - reach
    if orient == "h":
        return [(e, start, e, stop) for e in ends]
    return [(start, e, stop, e) for e in ends]


def _projected_segments(
    dim: DimensionGeometry, dx: float, dy: float, outline: Box
) -> list[Segment]:
    """Approximate a moved dimension's new dimension and extension lines.

    The extension lines still start where they did on the part and now reach
    the moved dimension line; arrows outside them are kept
    (:func:`_moved_arrows`). A leader stays fixed to the feature it points
    at and runs from there to the moved text; moving it with the text, as
    before, hid a diameter leader drawn across the part and two neighbouring
    dimensions (measured live on SW 2026).
    """
    orient, _span, ends = classify(dim.lines)
    box = shift_box(dim.text_box, dx, dy)
    origins = extension_origins(dim)
    if orient == "h":
        y = (box[1] + box[3]) / 2.0
        return [
            (ends[0], y, ends[1], y),
            *((s[0], o, s[0], y) for s, o in zip(dim.lines, origins, strict=False)),
            *_moved_arrows(dim, dx, dy),
        ]
    if orient == "v":
        x = (box[0] + box[2]) / 2.0
        return [
            (x, ends[0], x, ends[1]),
            *((o, s[1], x, s[1]) for s, o in zip(dim.lines, origins, strict=False)),
            *_moved_arrows(dim, dx, dy),
        ]
    anchor = leader_anchor(dim)
    return [] if anchor is None else [_leader_to(anchor, box)]


def find_overlaps(
    dims: list[DimensionGeometry],
    outlines: dict[str, Box],
    sheet: Box | None = None,
    obstacles: dict[str, Box] | None = None,
) -> list[dict[str, str]]:
    """List every rule violation among dimensions as they currently sit.

    Args:
        dims: Dimensions with their real (read-back) geometry.
        outlines: View name -> view outline box.
        sheet: Working area of the frame, when known.
        obstacles: Named boxes nothing may touch (title block, captions, notes).

    Returns:
        list[dict[str, str]]: ``{"dimension", "conflicts_with", "kind"}`` entries.
    """
    problems: list[dict[str, str]] = []
    for i, dim in enumerate(dims):
        for view, outline in outlines.items():
            if view == dim.view and _leader_inside(dim, dims, outline):
                continue
            if box_overlap(dim.text_box, outline, -TEXT_PADDING / 2):
                problems.append(
                    {
                        "dimension": dim.key,
                        "conflicts_with": view,
                        "kind": "on_view_geometry",
                    }
                )
        crossed = crosses_other_view(dim.lines, dim.view, outlines)
        if crossed is not None:
            problems.append(
                {
                    "dimension": dim.key,
                    "conflicts_with": crossed,
                    "kind": "line_through_view",
                }
            )
        own = outlines.get(dim.view)
        if own is not None and crosses_own_view(dim, own):
            problems.append(
                {
                    "dimension": dim.key,
                    "conflicts_with": dim.view,
                    "kind": "line_through_own_view",
                }
            )
        for label, obstacle in (obstacles or {}).items():
            if box_overlap(dim.text_box, obstacle, TEXT_PADDING / 2) or any(
                segment_hits_box(s, obstacle) for s in dim.lines
            ):
                problems.append(
                    {
                        "dimension": dim.key,
                        "conflicts_with": label,
                        "kind": "on_obstacle",
                    }
                )
        if sheet is not None and not inside(dim.text_box, sheet):
            problems.append(
                {
                    "dimension": dim.key,
                    "conflicts_with": "frame",
                    "kind": "outside_working_area",
                }
            )
        for j, other in enumerate(dims):
            if j == i:
                continue
            if j > i and box_overlap(dim.text_box, other.text_box, TEXT_PADDING):
                problems.append(
                    {
                        "dimension": dim.key,
                        "conflicts_with": other.key,
                        "kind": "text_on_text",
                    }
                )
            if any(segment_hits_box(s, dim.text_box) for s in other.lines):
                problems.append(
                    {
                        "dimension": dim.key,
                        "conflicts_with": other.key,
                        "kind": "line_through_text",
                    }
                )
    return problems


def _candidates(dim: DimensionGeometry, outline: Box) -> list[tuple[str, float, float]]:
    """Ordered (side, dx, dy) moves to try for one dimension.

    A linear dimension only goes to the side its extension lines start from;
    on the far side they would cross its own view. Rows and columns are tried
    from the innermost out, so dimensions that do not touch share a row; the
    caller's checks push one outward when its text or lines would collide.
    Text beside a short dimension is tried on both sides of it in each row.
    """
    tb = dim.text_box
    w, h = tb[2] - tb[0], tb[3] - tb[1]
    cx, cy = (tb[0] + tb[2]) / 2.0, (tb[1] + tb[3]) / 2.0
    ox, oy = (outline[0] + outline[2]) / 2.0, (outline[1] + outline[3]) / 2.0
    origins = extension_origins(dim)
    out: list[tuple[str, float, float]] = []
    flip = _flip(dim)
    along = [0.0] if flip is None else [0.0, flip]
    if dim.orientation == "h":
        sides = _side_order(origins, outline[1], outline[3], "above", "below")
        pitch = max(ROW_PITCH, h + STACK_GAP)
        for side in sides:
            for step in range(MAX_STEPS):
                off = FIRST_OFFSET + step * pitch
                target = outline[3] + off if side == "above" else outline[1] - off
                out.extend((side, slide, target - cy) for slide in along)
    elif dim.orientation == "v":
        sides = _side_order(origins, outline[0], outline[2], "right", "left")
        pitch = max(COLUMN_PITCH, w + STACK_GAP)
        for side in sides:
            for step in range(MAX_STEPS):
                off = FIRST_OFFSET + step * pitch
                target = outline[2] + off if side == "right" else outline[0] - off
                out.extend((side, target - cx, slide) for slide in along)
    else:
        # A leader: step the text outward from the feature it points at,
        # along each of eight directions, away from the view's centre first.
        ax, ay = leader_anchor(dim) or (cx, cy)
        root = 0.5**0.5
        directions = [
            (1.0, 0.0), (-1.0, 0.0), (0.0, 1.0), (0.0, -1.0),
            (root, root), (-root, root), (root, -root), (-root, -root),
        ]  # fmt: skip
        directions.sort(key=lambda d: -((ax - ox) * d[0] + (ay - oy) * d[1]))
        for ux, uy in directions:
            for step in range(2 * MAX_STEPS):
                reach = FIRST_OFFSET / 2.0 + step * LEADER_STEP
                tx = ax + ux * reach + math.copysign(w / 2.0, ux or 1.0) * abs(ux)
                ty = ay + uy * reach + math.copysign(h / 2.0, uy or 1.0) * abs(uy)
                out.append((f"leader{ux:+.1f}{uy:+.1f}", tx - cx, ty - cy))
    return out


def plan_layout(
    dims: list[DimensionGeometry],
    outlines: dict[str, Box],
    sheet: Box | None = None,
    obstacles: dict[str, Box] | None = None,
    fixed: set[str] | None = None,
    inside_first: set[str] | None = None,
) -> tuple[dict[str, tuple[float, float]], list[str]]:
    """Choose a move for every dimension so the overlap rule holds.

    Args:
        dims: Dimensions with their current geometry.
        outlines: View name -> view outline.
        sheet: Working area of the frame, when known.
        obstacles: Named boxes nothing may touch.
        fixed: Keys of dimensions that stay where they are: their real text
            and lines are obstacles. Used to re-plan only what a first pass
            left in conflict.
        inside_first: Leader dimensions to try inside their own view first,
            near the feature (a hole note with its GD&T frame), before
            outside it; see :func:`clear_inside`.

    Returns:
        tuple: ``{key: (dx, dy)}`` moves, and keys that found no free spot
        (left in place and reported by the caller's final check).
    """
    blocked = list((obstacles or {}).values())
    for dim in dims:
        dim.orientation, dim.span, _ = classify(dim.lines)
    keep = fixed or set()
    placed_boxes: list[Box] = []
    placed_lines: list[Segment] = []
    for dim in dims:
        if dim.key in keep:
            placed_boxes.append(dim.text_box)
            placed_lines.extend(dim.lines)
    order = sorted(
        (d for d in dims if d.key not in keep),
        key=lambda d: (d.view, d.orientation or "z", d.span),
    )
    moves: dict[str, tuple[float, float]] = {}
    unplaced: list[str] = []
    for index, dim in enumerate(order):
        outline = outlines.get(dim.view)
        if outline is None:
            unplaced.append(dim.key)
            continue
        chosen = None
        candidates = _candidates(dim, outline)
        anchor = leader_anchor(dim)
        try_inside = dim.key in (inside_first or set()) and dim.orientation is None
        if try_inside and anchor is not None:
            candidates = _inside_candidates(dim, outline, anchor) + candidates
            features = [
                *feature_points(dims, dim.view, outline, skip=dim.key),
                anchor,
            ]
        # A spot across the way out of a dimension still to come is a last
        # resort (a stable sort: otherwise the order stays as it was).
        reserved = [
            s
            for later in order[index + 1 :]
            if later.view == dim.view
            for s in _reserved_lines(later, outlines, sheet)
        ]
        candidates.sort(
            key=lambda c: any(
                segment_hits_box(s, shift_box(dim.text_box, c[1], c[2]))
                for s in reserved
            )
        )
        for side, dx, dy in candidates:
            box = shift_box(dim.text_box, dx, dy)
            others = [
                o for v, o in outlines.items() if side != "inside" or v != dim.view
            ]
            if any(box_overlap(box, o, TEXT_PADDING) for o in others):
                continue
            if side == "inside" and not clear_inside(box, outline, features):
                continue
            if any(box_overlap(box, o, TEXT_PADDING) for o in blocked):
                continue
            if sheet is not None and not inside(box, sheet):
                continue
            if any(box_overlap(box, p, TEXT_PADDING) for p in placed_boxes):
                continue
            if any(segment_hits_box(s, box) for s in placed_lines):
                continue
            segs = _projected_segments(dim, dx, dy, outline)
            if crosses_other_view(segs, dim.view, outlines) is not None:
                continue
            clear = LEADER_CLEARANCE if dim.orientation is None else 0.0
            if any(
                segment_hits_box(s, _grown(p, clear))
                for s in segs
                for p in placed_boxes + blocked
            ):
                continue
            chosen = (side, dx, dy, box, segs)
            break
        if chosen is None:
            unplaced.append(dim.key)
            placed_boxes.append(dim.text_box)
            placed_lines.extend(dim.lines)
            continue
        _side, dx, dy, box, segs = chosen
        moves[dim.key] = (dx, dy)
        placed_boxes.append(box)
        placed_lines.extend(segs)
    return moves, unplaced


def find_annotation_overlaps(
    notes: dict[str, Box],
    dims: list[DimensionGeometry],
    outlines: dict[str, Box],
    sheet: Box | None = None,
    obstacles: dict[str, Box] | None = None,
) -> list[dict[str, str]]:
    """Check sheet notes and captions against everything else on the sheet.

    Args:
        notes: Label -> measured text box of each note or caption.
        dims: Dimensions with their real geometry.
        outlines: View outlines.
        sheet: Working area of the frame.
        obstacles: Named boxes notes may not touch (title block).

    Returns:
        list[dict[str, str]]: ``{"dimension", "conflicts_with", "kind"}`` entries
        (``dimension`` holds the note label, for one report format).
    """
    problems: list[dict[str, str]] = []
    labels = list(notes)
    for i, label in enumerate(labels):
        box = notes[label]
        for other in labels[i + 1 :]:
            if box_overlap(box, notes[other], TEXT_PADDING / 2):
                problems.append(
                    {
                        "dimension": label,
                        "conflicts_with": other,
                        "kind": "note_on_note",
                    }
                )
        for view, outline in outlines.items():
            if box_overlap(box, outline, 0.0):
                problems.append(
                    {"dimension": label, "conflicts_with": view, "kind": "note_on_view"}
                )
        for name, obstacle in (obstacles or {}).items():
            if box_overlap(box, obstacle, 0.0):
                problems.append(
                    {
                        "dimension": label,
                        "conflicts_with": name,
                        "kind": "note_on_obstacle",
                    }
                )
        if sheet is not None and not inside(box, sheet):
            problems.append(
                {
                    "dimension": label,
                    "conflicts_with": "frame",
                    "kind": "note_outside_working_area",
                }
            )
        for dim in dims:
            if box_overlap(box, dim.text_box, TEXT_PADDING / 2) or any(
                segment_hits_box(s, box) for s in dim.lines
            ):
                problems.append(
                    {
                        "dimension": label,
                        "conflicts_with": dim.key,
                        "kind": "note_on_dimension",
                    }
                )
    return problems
