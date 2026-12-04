"""The views and display modes SolidWorks has, and what a view request may name."""

from __future__ import annotations

from ..exceptions import InputRefused
from .base import ModelViewParameters

#: ``swStandardViews_e``.
STANDARD_VIEWS: dict[str, int] = {
    "front": 1,
    "back": 2,
    "left": 3,
    "right": 4,
    "top": 5,
    "bottom": 6,
    "isometric": 7,
    "trimetric": 8,
    "dimetric": 9,
}
#: ``swViewDisplayMode_e``.
DISPLAY_MODES: dict[str, int] = {
    "wireframe": 1,
    "hidden_lines_removed": 2,
    "hidden_lines_visible": 3,
    "shaded": 4,
    "shaded_with_edges": 5,
}


def check_view(params: ModelViewParameters, saved: list[str]) -> None:
    """Refuse a view that doesn't exist, or a name that is taken.

    Args:
        params: What was asked for.
        saved: The model's saved views.

    Raises:
        InputRefused: The view can't be shown or saved.
    """
    wanted, name = params.orientation, params.save_as
    if wanted and wanted.lower() not in STANDARD_VIEWS and wanted not in saved:
        raise InputRefused(
            f"No view named '{wanted}'. Standard views: {', '.join(STANDARD_VIEWS)}. "
            f"Saved views: {', '.join(saved) or 'none'}."
        )
    if name and (name in saved or name.lower() in STANDARD_VIEWS):
        raise InputRefused(f"A view named '{name}' exists already; use another name.")


def check_display_state(name: str, states: list[str], create: bool) -> None:
    """Refuse a display state that doesn't exist, unless it is to be added.

    Args:
        name: The state asked for.
        states: The states there are.
        create: Whether to add it.

    Raises:
        InputRefused: It doesn't exist and isn't to be added.
    """
    if name not in states and not create:
        raise InputRefused(
            f"No display state named '{name}'. There are: {', '.join(states)}. "
            "Set create to add it."
        )
