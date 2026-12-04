"""The mock adapter's feature-tree edits (item 49)."""

from __future__ import annotations

from typing import Any

from .base import (
    AdapterResult,
    FeatureFolderParameters,
    MoveFeatureParameters,
    RollbackParameters,
)
from .tree_rules import check_features, check_move


class MockTreeEditsMixin:
    """What ``solidworks.tree_edits`` does, in memory."""

    def _tree_names(self) -> list[str]:
        """The mock part's features, in order."""
        adapter: Any = self
        return [feature.name for feature in adapter._features.values()]

    async def move_feature(
        self, params: MoveFeatureParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Mock: the feature in its new place.

        Args:
            params: The feature, and where to.

        Returns:
            AdapterResult[dict[str, Any]]: As the real adapter gives.
        """
        adapter: Any = self

        def build() -> dict[str, Any]:
            check_features([params.name, params.target], self._tree_names())
            check_move(params.name, params.target)
            order = [name for name in self._tree_names() if name != params.name]
            order.insert(order.index(params.target) + (not params.before), params.name)
            adapter._features = dict(
                sorted(
                    adapter._features.items(),
                    key=lambda item: order.index(item[1].name),
                )
            )
            return {"name": params.name, "order": order}

        result: AdapterResult[dict[str, Any]] = adapter._topology_reply(build)
        return result

    async def set_rollback_bar(
        self, params: RollbackParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Mock: the features after the bar.

        Args:
            params: The feature; None for the end.

        Returns:
            AdapterResult[dict[str, Any]]: As the real adapter gives.
        """
        adapter: Any = self

        def build() -> dict[str, Any]:
            tree = self._tree_names()
            if not params.feature:
                return {"rolled_back": []}
            check_features([params.feature], tree)
            return {
                "rolled_back": tree[tree.index(params.feature) + (not params.before) :]
            }

        result: AdapterResult[dict[str, Any]] = adapter._topology_reply(build)
        return result

    async def create_feature_folder(
        self, params: FeatureFolderParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Mock: the folder's name and features.

        Args:
            params: The folder's name, and the features.

        Returns:
            AdapterResult[dict[str, Any]]: As the real adapter gives.
        """
        adapter: Any = self

        def build() -> dict[str, Any]:
            check_features(params.features, self._tree_names())
            return {"name": params.name, "features": params.features}

        result: AdapterResult[dict[str, Any]] = adapter._topology_reply(build)
        return result
