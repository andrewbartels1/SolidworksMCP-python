"""What a feature-tree edit may name."""

from __future__ import annotations

from ..exceptions import InputRefused


def check_features(names: list[str], tree: list[str]) -> None:
    """Refuse names the feature tree doesn't have.

    Args:
        names: The features asked for.
        tree: The features there are, in order.

    Raises:
        InputRefused: One isn't in the tree.
    """
    missing = [name for name in names if name not in tree]
    if missing:
        raise InputRefused(
            f"No feature to edit named {', '.join(repr(n) for n in missing)}. There "
            f"are: {', '.join(tree) or 'none'}."
        )


def check_move(name: str, target: str) -> None:
    """Refuse moving a feature next to itself.

    Raises:
        InputRefused: The two are one feature.
    """
    if name == target:
        raise InputRefused("No feature to edit: the two names are the same feature.")
