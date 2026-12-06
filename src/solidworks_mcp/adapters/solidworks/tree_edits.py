"""Feature-tree edits: move a feature, the rollback bar, and folders (item 49).

Every call runs inside ``_handle_com_operation``, on the connect thread.
"""

from __future__ import annotations

from typing import Any, cast

from .. import sw_type_info
from ..base import (
    AdapterResult,
    FeatureFolderParameters,
    MoveFeatureParameters,
    RollbackParameters,
)
from ..tree_rules import check_features, check_move
from .com_utils import as_list

#: ``swMoveLocation_e``.
_MOVE_BEFORE, _MOVE_AFTER = 2, 3
#: ``swMoveRollbackBarTo_e``.
_BAR_END, _BAR_BEFORE, _BAR_AFTER = 1, 3, 4
#: ``swFeatureTreeFolderType_e.swFeatureTreeFolder_Containing``.
_CONTAINING = 2
#: SolidWorks marks a folder's end with a feature of this name.
_FOLDER_END = "___EndTag___"
#: ``IFeature.GetTypeName2`` of the origin, the last of the default features.
_ORIGIN = "OriginProfileFeature"


def _manager(adapter: Any) -> Any:
    """The model's ``IFeatureManager``, flagged."""
    return sw_type_info.flagged(adapter.currentModel.FeatureManager, "IFeatureManager")


def _tree(adapter: Any) -> dict[str, Any]:
    """The tree's top-level features by name, in order."""
    features = [
        sw_type_info.flagged(feature, "IFeature")
        for feature in as_list(_manager(adapter).GetFeatures(True))
    ]
    return {
        str(feature.Name): feature
        for feature in features
        if _FOLDER_END not in str(feature.Name)
    }


def _editable(tree: dict[str, Any]) -> list[str]:
    """The part's own features: those after the origin, which ends the defaults.

    The folders, the default planes and the origin come first in every tree,
    whatever the language; the whole tree if there is no origin.
    """
    names = list(tree)
    for index, feature in enumerate(tree.values()):
        if str(feature.GetTypeName2()) == _ORIGIN:
            return names[index + 1 :]
    return names


def _rolled_back(adapter: Any) -> list[str]:
    """The features after the rollback bar."""
    return [name for name, feature in _tree(adapter).items() if feature.IsRolledBack()]


class SolidWorksTreeEditsMixin:
    """``move_feature``, ``set_rollback_bar``, ``create_feature_folder``."""

    async def move_feature(
        self, params: MoveFeatureParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Move a feature before or after another, and put it back if that breaks the part.

        Args:
            params: The feature, and where to.

        Returns:
            AdapterResult[dict[str, Any]]: ``name`` and the tree's ``order``.
        """
        adapter: Any = self

        def build() -> dict[str, Any]:
            tree = _tree(adapter)
            before = list(tree)
            check_features([params.name, params.target], before, _editable(tree))
            check_move(params.name, params.target)
            model = adapter.currentModel
            extension = sw_type_info.flagged(model.Extension, "IModelDocExtension")
            worked = bool(model.ForceRebuild3(False))
            where = _MOVE_BEFORE if params.before else _MOVE_AFTER
            moved = extension.ReorderFeature2(params.name, params.target, where)
            after = list(_tree(adapter))
            if not moved:
                raise RuntimeError(
                    f"SolidWorks would not move '{params.name}'. A feature stays after "
                    "what it is built on and before what is built on it."
                )
            if worked and not model.ForceRebuild3(False):
                # The default planes come first, so a feature has one before it.
                previous = before[before.index(params.name) - 1]
                extension.ReorderFeature2(params.name, previous, _MOVE_AFTER)
                model.ForceRebuild3(False)
                raise RuntimeError(
                    f"SolidWorks would not move '{params.name}': the part no longer "
                    "rebuilt, so it was put back."
                )
            return {"name": params.name, "order": after}

        return cast(
            AdapterResult[dict[str, Any]],
            adapter._reference_call("move_feature", build),
        )

    async def set_rollback_bar(
        self, params: RollbackParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Move the rollback bar before or after a feature, or to the end.

        Args:
            params: The feature; None for the end.

        Returns:
            AdapterResult[dict[str, Any]]: ``rolled_back``, the features after the bar.
        """
        adapter: Any = self

        def build() -> dict[str, Any]:
            name, where = params.feature or "", _BAR_END
            if name:
                tree = _tree(adapter)
                check_features([name], list(tree), _editable(tree))
                where = _BAR_BEFORE if params.before else _BAR_AFTER
            if not _manager(adapter).EditRollback(where, name):
                raise RuntimeError("SolidWorks would not move the rollback bar there.")
            return {"rolled_back": _rolled_back(adapter)}

        return cast(
            AdapterResult[dict[str, Any]],
            adapter._reference_call("set_rollback_bar", build),
        )

    async def create_feature_folder(
        self, params: FeatureFolderParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Put features that follow one another into a named folder.

        Args:
            params: The folder's name, and the features.

        Returns:
            AdapterResult[dict[str, Any]]: ``name`` and ``features``.
        """
        adapter: Any = self

        def build() -> dict[str, Any]:
            tree = _tree(adapter)
            check_features(params.features, list(tree), _editable(tree))
            model = adapter.currentModel
            for index, name in enumerate(params.features):
                tree[name].Select2(index > 0, 0)
            made = _manager(adapter).InsertFeatureTreeFolder2(_CONTAINING)
            adapter._attempt(lambda: model.ClearSelection2(True))
            if not made:
                raise RuntimeError(
                    "SolidWorks made no folder. Its features must follow one another "
                    "in the tree."
                )
            folder = sw_type_info.flagged(made, "IFeature")
            folder.Name = params.name
            inside = sw_type_info.flagged(
                folder.GetSpecificFeature2(), "IFeatureFolder"
            )
            return {
                "name": folder.Name,
                "features": [
                    str(sw_type_info.flagged(feature, "IFeature").Name)
                    for feature in as_list(inside.GetFeatures())
                ],
            }

        return cast(
            AdapterResult[dict[str, Any]],
            adapter._reference_call("create_feature_folder", build),
        )
