"""Tools for SolidWorks MCP Server.

This module provides all the MCP tools for SolidWorks automation, organized by category.
"""

from typing import Any

from fastmcp import FastMCP
from loguru import logger

from .analysis import register_analysis_tools
from .appearance import register_appearance_tools
from .assembly import register_assembly_tools
from .automation import register_automation_tools
from .batch import register_batch_tools
from .bodies import register_body_tools
from .docs_discovery import register_docs_discovery_tools
from .drawing import register_drawing_tools
from .drawing_analysis import register_drawing_analysis_tools
from .drawing_automation import register_drawing_automation_tools
from .drawing_sheets import register_drawing_sheet_tools
from .engineering_data import register_engineering_data_tools
from .equations import register_equation_tools
from .export import register_export_tools
from .file_management import register_file_management_tools
from .macro_recording import register_macro_recording_tools
from .model_views import register_model_view_tools
from .modeling import register_modeling_tools
from .motion import register_motion_tools
from .motion_analysis import register_motion_analysis_tools
from .reference_extras import register_reference_extras_tools
from .server_admin import register_server_admin_tools
from .simulation import register_simulation_tools
from .sketch_extras import register_sketch_extras_tools
from .sketching import register_sketching_tools
from .solid_edits import register_solid_edit_tools
from .template_management import register_template_management_tools
from .threads import register_thread_tools
from .topology import register_topology_tools
from .tree_edits import register_tree_edit_tools
from .vba_generation import register_vba_generation_tools


async def register_tools(mcp: FastMCP, adapter: Any, config: Any) -> int:
    """Register all SolidWorks MCP tools.

    Args:
        mcp (FastMCP): The mcp value.
        adapter (Any): Adapter instance used for the operation.
        config (Any): Configuration values for the operation.

    Returns:
        int: The computed numeric result.
    """
    logger.info("Registering SolidWorks MCP tools...")

    # Register tool categories
    await register_modeling_tools(mcp, adapter, config)
    await register_equation_tools(mcp, adapter, config)
    await register_body_tools(mcp, adapter, config)
    await register_solid_edit_tools(mcp, adapter, config)
    await register_tree_edit_tools(mcp, adapter, config)
    await register_model_view_tools(mcp, adapter, config)
    await register_motion_tools(mcp, adapter, config)
    await register_simulation_tools(mcp, adapter, config)
    await register_motion_analysis_tools(mcp, adapter, config)
    await register_thread_tools(mcp, adapter, config)
    await register_appearance_tools(mcp, adapter, config)
    await register_reference_extras_tools(mcp, adapter, config)
    await register_topology_tools(mcp, adapter, config)
    await register_assembly_tools(mcp, adapter, config)
    await register_sketching_tools(mcp, adapter, config)
    await register_sketch_extras_tools(mcp, adapter, config)
    await register_drawing_tools(mcp, adapter, config)
    await register_drawing_analysis_tools(mcp, adapter, config)
    await register_drawing_automation_tools(mcp, adapter, config)
    await register_drawing_sheet_tools(mcp, adapter, config)
    await register_engineering_data_tools(mcp, adapter, config)
    await register_analysis_tools(mcp, adapter, config)
    await register_export_tools(mcp, adapter, config)
    await register_automation_tools(mcp, adapter, config)
    await register_file_management_tools(mcp, adapter, config)
    await register_vba_generation_tools(mcp, adapter, config)
    await register_template_management_tools(mcp, adapter, config)
    await register_macro_recording_tools(mcp, adapter, config)
    await register_docs_discovery_tools(mcp, adapter, config)
    await register_server_admin_tools(mcp, adapter, config)
    await register_batch_tools(mcp, adapter, config)

    tool_count = len(await mcp.list_tools())

    logger.info(f"Registered {tool_count} SolidWorks tools")
    return tool_count


__all__ = [
    "register_tools",
]
