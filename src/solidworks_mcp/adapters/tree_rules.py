"""What a feature-tree edit may name."""

from __future__ import annotations

from ..exceptions import InputRefused


def check_features(
    names: list[str], tree: list[str], editable: list[str] | None = None
) -> None:
    """Refuse names the feature tree doesn't have.

    Args:
        names: The features asked for.
        tree: The features there are, in order.
        editable: The ones to list in a refusal: the part's own features,
            without SolidWorks' folders and default planes. None lists the tree.

    Raises:
        InputRefused: One isn't in the tree.
    """
    missing = [name for name in names if name not in tree]
    if missing:
        raise InputRefused(
            f"No feature to edit named {', '.join(repr(n) for n in missing)}. The "
            f"part's features: {', '.join(tree if editable is None else editable) or 'none'}."
        )


def check_move(name: str, target: str) -> None:
    """Refuse moving a feature next to itself.

    Raises:
        InputRefused: The two are one feature.
    """
    if name == target:
        raise InputRefused("No feature to edit: the two names are the same feature.")
