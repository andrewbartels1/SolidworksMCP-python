"""What SolidWorks's sketch numbers mean, and the maths of sketch curves (item 46).

No COM here: the real and mock adapters share these rules. The numbers are from
the SolidWorks 2026 type library.
"""

from __future__ import annotations

import ast
import math
import operator
import re
from collections.abc import Callable
from typing import Any

from ..exceptions import InputRefused

#: ``swSketchSegments_e``.
LINE, ARC, ELLIPSE, SPLINE, TEXT, PARABOLA = range(6)
SEGMENT_TYPES = {
    LINE: "line",
    ARC: "arc",
    ELLIPSE: "ellipse",
    SPLINE: "spline",
    TEXT: "text",
    PARABOLA: "parabola",
}
#: ``swConstraintType_e``: the relations a person meets. The rest go by number.
RELATION_TYPES = {
    1: "distance",
    2: "angle",
    3: "radius",
    4: "horizontal",
    5: "vertical",
    6: "tangent",
    7: "parallel",
    8: "perpendicular",
    9: "coincident",
    10: "concentric",
    11: "symmetric",
    12: "midpoint",
    13: "intersection",
    14: "equal",
    15: "diameter",
    16: "offset edge",
    17: "fix",
    25: "horizontal points",
    26: "vertical points",
    27: "collinear",
    28: "coradial",
    32: "on edge",
    40: "pierce",
    41: "double distance",
    42: "merged points",
    44: "arc length",
    47: "offset",
    57: "patterned",
    70: "block fixed",
    74: "fixed slot",
}
#: The relations that pin geometry where it was drawn instead of sizing it.
FIX_RELATIONS = frozenset({"fix", "block fixed", "fixed slot"})
#: The ``swConstraintType_e`` whose dimension is an angle.
ANGLE = 2
#: ``swAutodimStatus_e`` (0 is success).
FULLY_DEFINE_FAILURES = {
    4: "no sketch is open",
    5: "it doesn't work in a 3D sketch",
    6: "the sketch is empty",
    7: "the sketch is already over-defined; undo the last relation or dimension",
    8: "there is nothing to define",
    11: "it was given no point to measure from",
    12: "it was given more than one point to measure from",
    13: "it can't measure from the origin",
    17: "its solver failed",
    18: "it found no solution",
}


def fixed_entities(relations: list[dict[str, Any]]) -> list[str]:
    """The entities a Fix relation holds, in order, each once.

    Args:
        relations: The sketch's relations, as the read-back lists them.

    Returns:
        list[str]: Their labels.
    """
    held = [
        name
        for relation in relations
        if relation.get("type") in FIX_RELATIONS
        for name in relation.get("entities", [])
    ]
    return list(dict.fromkeys(held))


def defined_by_design(state: str, fixed: list[str]) -> bool:
    """Whether dimensions and relations, not Fix relations, define the sketch."""
    return state == "fully_defined" and not fixed


def fix_note(fixed: list[str]) -> str:
    """What to do about the Fix relations holding a sketch."""
    return (
        f"Fully defined only by a Fix on {', '.join(fixed)}: replace each with a "
        "dimension (add_sketch_dimension) or a relation to other geometry, so the "
        "sketch follows its variables."
    )


_OPERATORS: dict[type, Callable[[float, float], float]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: math.pow,
}
_FUNCTIONS: dict[str, Callable[[float], float]] = {
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "sqrt": math.sqrt,
    "exp": math.exp,
    "abs": abs,
}


def relation_name(kind: int) -> str:
    """A relation's name from its ``swConstraintType_e``."""
    return RELATION_TYPES.get(kind, f"type {kind}")


def _value(node: ast.AST, t: float) -> float:
    """A parsed expression's value at ``t``.

    Raises:
        InputRefused: For anything but arithmetic, ``t``, ``pi`` and the functions.
    """
    match node:
        case ast.Constant(value=int() | float() as number):
            return float(number)
        case ast.Name(id="t"):
            return t
        case ast.Name(id="pi"):
            return math.pi
        case ast.BinOp(left=left, op=op, right=right) if type(op) in _OPERATORS:
            return _OPERATORS[type(op)](_value(left, t), _value(right, t))
        case ast.UnaryOp(op=ast.USub(), operand=inner):
            return -_value(inner, t)
        case ast.Call(func=ast.Name(id=name), args=[inner], keywords=[]) if (
            name in _FUNCTIONS
        ):
            return _FUNCTIONS[name](_value(inner, t))
    raise InputRefused(
        f"Can't work out '{ast.unparse(node)}'. Use t, pi, numbers, + - * / ^, "
        f"brackets and {', '.join(_FUNCTIONS)} (angles in radians)."
    )


def curve_value(expression: str, t: float) -> float:
    """What an equation curve's expression gives at ``t``.

    Args:
        expression: Such as ``5*sin(t/5)``; ``^`` is a power.
        t: The parameter.

    Returns:
        float: The value, in mm.

    Raises:
        InputRefused: The expression can't be worked out there.

    Example:
        >>> curve_value("2*t^2", 3)
        18.0
    """
    try:
        tree = ast.parse(expression.replace("^", "**").strip(), mode="eval")
        return _value(tree.body, t)
    except SyntaxError:
        raise InputRefused(f"'{expression}' isn't an expression in t.") from None
    except InputRefused:
        raise
    except (ArithmeticError, ValueError) as error:
        raise InputRefused(
            f"'{expression}' has no value at t = {t:g} ({error})."
        ) from None


def curve_ends(
    x: str, y: str, t_start: float, t_end: float
) -> tuple[list[float], list[float]]:
    """Where an equation curve starts and ends, in mm.

    Raises:
        InputRefused: An expression can't be worked out, or the curve closes on
            itself, which SolidWorks draws only in parts.
    """
    start, end = (
        [round(curve_value(x, t), 4) + 0.0, round(curve_value(y, t), 4) + 0.0]
        for t in (t_start, t_end)
    )
    if start == end:
        raise InputRefused(
            f"The curve starts and ends at {start}. Draw a closed one in two halves."
        )
    return start, end


def curve_expression(expression: str, scale: float) -> str:
    """An expression as SolidWorks writes it, its value multiplied by ``scale``."""
    text = re.sub(r"\bsqrt\b", "sqr", expression.replace("**", "^").strip())
    return text if scale == 1 else f"({text})*{scale:.10g}"


def ellipse_point(
    center: tuple[float, float], axes: tuple[float, float], turn: float, angle: float
) -> tuple[float, float]:
    """The point of an ellipse in a direction from its centre.

    Args:
        center: The centre.
        axes: The whole major and minor axes.
        turn: The major axis's turn from +x, in degrees.
        angle: The direction, in degrees anticlockwise from the major axis.

    Returns:
        tuple[float, float]: The point, in the same unit.
    """
    major, minor = axes[0] / 2, axes[1] / 2
    along, across = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    reach = major * minor / math.hypot(minor * along, major * across)
    way = math.radians(turn + angle)
    return center[0] + reach * math.cos(way), center[1] + reach * math.sin(way)
