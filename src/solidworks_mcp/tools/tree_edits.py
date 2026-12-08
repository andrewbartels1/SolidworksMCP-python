"""Tools that edit the feature tree: move a feature, roll back, and folders."""

from __future__ import annotations

from typing import Any

from fastmcp import FastMCP
from pydantic import Field

from ..adapters.base import (
    FeatureFolderParameters,
    MoveFeatureParameters,
    RollbackParameters,
    SolidWorksAdapter,
)
from .document_target import DocumentInput
from .input_compat import CompatInput
from .tool_boundary import (
    normalize_input,
    require_capability,
    require_success,
    with_tool_boundary,
)


class MoveFeatureInput(CompatInput, DocumentInput):
    """Input schema for moving a feature in the tree.

    Attributes:
        name (str): The feature to move.
        target (str): The feature to put it next to.
        before (bool): Before the target rather than after it.
    """

    name: str = Field(min_length=1, description="The feature to move")
    target: str = Field(min_length=1, description="The feature to put it next to")
    before: bool = Field(default=False, description="Before the target, not after it")


class SetRollbackBarInput(CompatInput, DocumentInput):
    """Input schema for the rollback bar.

    Attributes:
        feature (str | None): Where to put the bar; None for the end.
        before (bool): Before the feature rather than after it.
    """

    feature: str | None = Field(
        default=None, description="Put the bar after this feature; default the end"
    )
    before: bool = Field(default=False, description="Before the feature, not after it")


class CreateFeatureFolderInput(CompatInput, DocumentInput):
    """Input schema for a folder in the feature tree.

    Attributes:
        name (str): The folder's name.
        features (list[str]): What to put in it.
    """

    name: str = Field(min_length=1, description="The folder's name")
    features: list[str] = Field(
        min_length=1, description="Features that follow one another in the tree"
    )


async def register_tree_edit_tools(
    mcp: FastMCP, adapter: SolidWorksAdapter, config: Any
) -> int:
    """Register the feature-tree tools with FastMCP.

    Args:
        mcp (FastMCP): The server.
        adapter (SolidWorksAdapter): The adapter the tools call.
        config (Any): Configuration values (unused).

    Returns:
        int: How many tools were registered.
    """
    mcp = with_tool_boundary(mcp, adapter)

    @mcp.tool()
    async def move_feature(input_data: MoveFeatureInput) -> dict[str, Any]:
        """Move a feature earlier or later in the feature tree, as by dragging it.

        Use it when the order matters, such as a shell that must come after a boss, or
        to bring fillets back to the end. A feature can't pass what it is built on; if
        the part no longer rebuilds, it is put back and the call fails. Needs: an open
        part. Changes: the order, which can change the shape. Returns: `move` with
        `name` and `order`, the tree's features in their new order.

        Args:
            input_data: `name`, `target` and optional `before`.

        Returns:
            dict[str, Any]: The new order.
        """
        input_data = normalize_input(input_data, MoveFeatureInput)
        require_capability(
            adapter, "move_feature", "Active adapter can't move features"
        )
        params = MoveFeatureParameters(**input_data.model_dump())
        result = await adapter.move_feature(params)
        require_success(result, context="Failed to move the feature")
        side = "before" if input_data.before else "after"
        return {
            "status": "success",
            "message": f"Moved {input_data.name} {side} {input_data.target}",
            "move": result.data,
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def set_rollback_bar(
        input_data: SetRollbackBarInput | None = None,
    ) -> dict[str, Any]:
        """Roll the part back to an earlier feature, or forward to the end with no input.

        Use it to see the part at a step, or to add a feature in the middle of the tree:
        new features go at the bar. Roll to the end when done, since the features after
        the bar are off until then. Needs: an open part. Changes: which features are
        built. Returns: `rolled_back`, the features after the bar.

        Args:
            input_data: Optional `feature` (the bar goes after it) and `before`.

        Returns:
            dict[str, Any]: What is rolled back.
        """
        input_data = normalize_input(input_data or {}, SetRollbackBarInput)
        require_capability(
            adapter, "set_rollback_bar", "Active adapter can't roll the part back"
        )
        params = RollbackParameters(**input_data.model_dump())
        result = await adapter.set_rollback_bar(params)
        require_success(result, context="Failed to move the rollback bar")
        rolled_back = (result.data or {}).get("rolled_back", [])
        return {
            "status": "success",
            "message": f"{len(rolled_back)} features are rolled back",
            "rolled_back": rolled_back,
            "execution_time": result.execution_time,
        }

    @mcp.tool()
    async def create_feature_folder(
        input_data: CreateFeatureFolderInput,
    ) -> dict[str, Any]:
        """Group features into a named folder in the feature tree, to keep a long tree readable.

        Use it once a part is built, such as one folder for the mounting holes. Needs: an
        open part, and features that follow one another. Changes: adds a folder; the
        geometry stays the same. Returns: `folder` with `name` and the `features` in it.

        Args:
            input_data: `name` and `features`.

        Returns:
            dict[str, Any]: The folder.
        """
        input_data = normalize_input(input_data, CreateFeatureFolderInput)
        require_capability(
            adapter, "create_feature_folder", "Active adapter can't make folders"
        )
        params = FeatureFolderParameters(**input_data.model_dump())
        result = await adapter.create_feature_folder(params)
        require_success(result, context="Failed to make the folder")
        return {
            "status": "success",
            "message": f"Made the folder '{input_data.name}'",
            "folder": result.data,
            "execution_time": result.execution_time,
        }

    return 3
