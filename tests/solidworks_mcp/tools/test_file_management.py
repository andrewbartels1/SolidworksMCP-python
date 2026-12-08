"""Tests for SolidWorks file management tools."""

from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, Mock, patch

import pytest

from solidworks_mcp.adapters.mock_adapter import MockSolidWorksAdapter
from solidworks_mcp.tools.file_management import (
    ActivateDocumentInput,
    SaveAsInput,
    SaveBodyAsPartInput,
    register_file_management_tools,
)
from solidworks_mcp.utils.feature_tree_classifier import (
    classify_feature_tree_snapshot,
)


class TestFileManagementTools:
    """Test suite for file management tools."""

    @pytest.mark.asyncio
    async def test_register_file_management_tools(
        self, mcp_server, mock_adapter, mock_config
    ):
        """Test that file management tools register correctly."""
        tool_count = await register_file_management_tools(
            mcp_server, mock_adapter, mock_config
        )
        # Ensure the reported tool count matches the number of tools actually registered
        registered_tool_names = {tool.name for tool in await mcp_server.list_tools()}
        assert tool_count == len(registered_tool_names)

    @pytest.mark.asyncio
    async def test_list_open_documents_success(
        self, mcp_server, mock_adapter, mock_config
    ):
        """list_open_documents returns the open docs and names the active one."""
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)
        await mock_adapter.create_part()
        await mock_adapter.create_part()

        tool_func = next(
            t.fn
            for t in await mcp_server.list_tools()
            if t.name == "list_open_documents"
        )
        result = await tool_func()

        assert result["status"] == "success"
        assert result["count"] == 2
        assert sum(1 for d in result["documents"] if d["is_active"]) == 1

    @pytest.mark.asyncio
    async def test_list_open_documents_surfaces_adapter_error(
        self, mcp_server, mock_adapter, mock_config
    ):
        """A failed adapter result surfaces the adapter's error message."""
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)
        mock_adapter.list_open_documents = AsyncMock(
            return_value=Mock(is_success=False, error="Not connected to SolidWorks")
        )

        tool_func = next(
            t.fn
            for t in await mcp_server.list_tools()
            if t.name == "list_open_documents"
        )
        result = await tool_func()

        assert result["status"] == "error"
        assert "Not connected to SolidWorks" in result["message"]

    @pytest.mark.asyncio
    async def test_activate_document_success(
        self, mcp_server, mock_adapter, mock_config
    ):
        """activate_document switches the active document by title."""
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)
        first = await mock_adapter.create_part()
        await mock_adapter.create_part()

        tool_func = next(
            t.fn for t in await mcp_server.list_tools() if t.name == "activate_document"
        )
        result = await tool_func(ActivateDocumentInput(title_or_path=first.data.name))

        assert result["status"] == "success"
        assert result["data"]["activated"] == first.data.name

    @pytest.mark.asyncio
    async def test_activate_document_unknown_is_an_error(
        self, mcp_server, mock_adapter, mock_config
    ):
        """Activating a document that is not open surfaces an error."""
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)
        await mock_adapter.create_part()

        tool_func = next(
            t.fn for t in await mcp_server.list_tools() if t.name == "activate_document"
        )
        result = await tool_func(ActivateDocumentInput(title_or_path="ghost.SLDPRT"))

        assert result["status"] == "error"
        assert "No open document matches" in result["message"]

    @pytest.mark.asyncio
    async def test_activate_document_error_when_adapter_lacks_capability(
        self, mcp_server, mock_config
    ):
        """A bare object() adapter has no activate_document - report error."""
        await register_file_management_tools(mcp_server, object(), mock_config)
        tool_func = next(
            t.fn for t in await mcp_server.list_tools() if t.name == "activate_document"
        )
        result = await tool_func(ActivateDocumentInput(title_or_path="whatever.SLDPRT"))
        assert result["status"] == "error"

    @pytest.mark.asyncio
    async def test_save_body_as_part_success(
        self, mcp_server, mock_adapter, mock_config, tmp_path
    ):
        """save_body_as_part reports the written path and body list."""
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)
        await mock_adapter.create_part()
        target = tmp_path / "body.sldprt"

        tool_func = next(
            t.fn for t in await mcp_server.list_tools() if t.name == "save_body_as_part"
        )
        result = await tool_func(
            SaveBodyAsPartInput(body_name="Boss-Extrude1", file_path=str(target))
        )

        assert result["status"] == "success"
        assert "Boss-Extrude1" in result["message"]
        assert result["data"]["solid_bodies"] == ["Boss-Extrude1"]
        assert target.exists()

    @pytest.mark.asyncio
    async def test_save_body_as_part_surfaces_adapter_error(
        self, mcp_server, mock_adapter, mock_config
    ):
        """A failed adapter result surfaces the adapter's error message."""
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)
        mock_adapter.save_body_as_part = AsyncMock(
            return_value=Mock(is_success=False, error="Body 'X' not found")
        )

        tool_func = next(
            t.fn for t in await mcp_server.list_tools() if t.name == "save_body_as_part"
        )
        result = await tool_func(
            SaveBodyAsPartInput(body_name="X", file_path="C:/parts/x.sldprt")
        )

        assert result["status"] == "error"
        assert "Body 'X' not found" in result["message"]

    @pytest.mark.asyncio
    async def test_save_body_as_part_error_when_adapter_lacks_capability(
        self, mcp_server, mock_config
    ):
        """A bare object() adapter has no save_body_as_part - report error."""
        await register_file_management_tools(mcp_server, object(), mock_config)
        tool_func = next(
            t.fn for t in await mcp_server.list_tools() if t.name == "save_body_as_part"
        )
        result = await tool_func(
            SaveBodyAsPartInput(body_name="B1", file_path="C:/x.sldprt")
        )
        assert result["status"] == "error"
        assert "does not support save_body_as_part" in result["message"]

    @pytest.mark.asyncio
    async def test_save_file_exception_path(
        self, mcp_server, mock_adapter, mock_config
    ):
        """Test save_file exception handling branch."""
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)

        mock_adapter.save_file = AsyncMock(side_effect=RuntimeError("disk unavailable"))

        save_tool = None
        for tool in await mcp_server.list_tools():
            if tool.name == "save_file":
                save_tool = tool.fn
                break

        assert save_tool is not None
        result = await save_tool(input_data={})

        assert result["status"] == "error"
        assert result["error_type"] == "internal"

    @pytest.mark.asyncio
    async def test_save_file_success_with_adapter_path(
        self, mcp_server, mock_adapter, mock_config
    ):
        """Test save_file adapter success path."""
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)

        mock_adapter.save_file = AsyncMock(
            return_value=Mock(
                is_success=True,
                data={"path": "demo.sldprt", "saved": True},
                execution_time=0.05,
            )
        )

        save_tool = None
        for tool in await mcp_server.list_tools():
            if tool.name == "save_file":
                save_tool = tool.fn
                break

        assert save_tool is not None
        result = await save_tool(input_data={})
        assert result["status"] == "success"
        assert result["data"]["saved"] is True

    @pytest.mark.asyncio
    async def test_save_file_fallback_without_adapter_method(
        self, mcp_server, mock_config
    ):
        """save_file refuses (rather than claiming a fake save happened) when
        the adapter has no save_file method."""
        await register_file_management_tools(mcp_server, object(), mock_config)

        save_tool = None
        for tool in await mcp_server.list_tools():
            if tool.name == "save_file":
                save_tool = tool.fn
                break

        fallback_result = await save_tool(input_data={})
        assert fallback_result["status"] == "error"
        assert "does not support save_file" in fallback_result["message"]

    @pytest.mark.asyncio
    async def test_save_file_adapter_error_path(
        self, mcp_server, mock_adapter, mock_config
    ):
        """Test save_file adapter error return path."""
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)

        mock_adapter.save_file = AsyncMock(
            return_value=Mock(is_success=False, error="write failed")
        )

        save_tool = None
        for tool in await mcp_server.list_tools():
            if tool.name == "save_file":
                save_tool = tool.fn
                break

        result = await save_tool(input_data={})
        assert result["status"] == "error"
        assert "write failed" in result["message"]

    @pytest.mark.asyncio
    async def test_save_as_and_get_file_properties_success(
        self, mcp_server, mock_adapter, mock_config
    ):
        """Test save_as and get_file_properties simulated success branches."""
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)
        await mock_adapter.create_part("CoveragePart", "mm")

        save_as_tool = None
        properties_tool = None
        for tool in await mcp_server.list_tools():
            if tool.name == "save_as":
                save_as_tool = tool.fn
            if tool.name == "get_file_properties":
                properties_tool = tool.fn

        assert save_as_tool is not None
        assert properties_tool is not None

        save_as_result = await save_as_tool(
            input_data=SaveAsInput(
                file_path="exports/new_part.step",
                format_type="step",
                overwrite=True,
            )
        )
        assert save_as_result["status"] == "success"
        assert save_as_result["format"] == "step"

        properties_result = await properties_tool()
        assert properties_result["status"] == "success"
        # get_file_properties now derives file_name from the live active
        # document instead of returning placeholder data (was "Example.sldprt").
        assert properties_result["properties"]["file_name"] == "CoveragePart.sldprt"

    @pytest.mark.asyncio
    async def test_get_file_properties_error_when_adapter_lacks_model_info(
        self, mcp_server, mock_config
    ):
        """get_file_properties should error cleanly when the adapter can't read live state."""

        class _AdapterWithoutModelInfo:
            """Stand-in adapter missing get_model_info entirely."""

        await register_file_management_tools(
            mcp_server, _AdapterWithoutModelInfo(), mock_config
        )

        properties_tool = None
        for tool in await mcp_server.list_tools():
            if tool.name == "get_file_properties":
                properties_tool = tool.fn
                break

        assert properties_tool is not None
        result = await properties_tool()
        assert result["status"] == "error"
        assert "does not support model metadata" in result["message"]

    @pytest.mark.asyncio
    async def test_get_file_properties_reads_real_file_stats(
        self, mcp_server, mock_adapter, mock_config, tmp_path
    ):
        """get_file_properties should populate size/timestamps for a file that exists on disk."""
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)

        real_file = tmp_path / "OnDisk.sldprt"
        real_file.write_bytes(b"not a real sldprt, just needs to exist")

        mock_adapter.get_model_info = AsyncMock(
            return_value=Mock(
                is_success=True,
                data={
                    "title": "OnDisk.sldprt",
                    "path": str(real_file),
                    "type": "Part",
                    "configuration": "Default",
                    "is_dirty": False,
                    "feature_count": 1,
                },
                execution_time=0.02,
            )
        )

        properties_tool = None
        for tool in await mcp_server.list_tools():
            if tool.name == "get_file_properties":
                properties_tool = tool.fn
                break

        assert properties_tool is not None
        result = await properties_tool()

        assert result["status"] == "success"
        assert result["properties"]["file_name"] == "OnDisk.sldprt"
        assert result["properties"]["file_size_bytes"] == real_file.stat().st_size
        assert result["properties"]["created_date"] is not None
        assert result["properties"]["modified_date"] is not None

    @pytest.mark.asyncio
    async def test_get_file_properties_handles_unexpected_exception(
        self, mcp_server, mock_adapter, mock_config
    ):
        """get_file_properties should catch unexpected errors and report them, not raise."""
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)

        mock_adapter.get_model_info = AsyncMock(side_effect=RuntimeError("boom"))

        properties_tool = None
        for tool in await mcp_server.list_tools():
            if tool.name == "get_file_properties":
                properties_tool = tool.fn
                break

        assert properties_tool is not None
        result = await properties_tool()
        assert result["status"] == "error"
        assert result["error_type"] == "internal"
        assert "boom" in result["message"]

    @pytest.mark.asyncio
    async def test_save_as_solidworks_path_success_and_error(
        self, mcp_server, mock_adapter, mock_config
    ):
        """Cover save_as SolidWorks save_file branch for both success and error."""
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)

        save_as_tool = None
        for tool in await mcp_server.list_tools():
            if tool.name == "save_as":
                save_as_tool = tool.fn
                break

        assert save_as_tool is not None

        mock_adapter.save_file = AsyncMock(
            return_value=Mock(is_success=True, execution_time=0.11)
        )
        success_result = await save_as_tool(
            input_data=SaveAsInput(
                file_path="C:/tmp/renamed_part.sldprt",
                format_type="solidworks",
                overwrite=True,
            )
        )
        assert success_result["status"] == "success"
        assert success_result["format"] == "solidworks"

        mock_adapter.save_file = AsyncMock(
            return_value=Mock(is_success=False, error="save blocked")
        )
        error_result = await save_as_tool(
            input_data=SaveAsInput(
                file_path="C:/tmp/renamed_part.sldprt",
                format_type="sldprt",
                overwrite=True,
            )
        )
        assert error_result["status"] == "error"
        assert "save blocked" in error_result["message"]

    @pytest.mark.asyncio
    async def test_save_as_a_copy_keeps_the_original_open(
        self, mcp_server, mock_adapter, mock_config
    ):
        """#276: as_copy writes a copy; the original stays the open document."""
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)
        await mock_adapter.create_part("Original", "mm")
        save_as_tool = next(
            t.fn for t in await mcp_server.list_tools() if t.name == "save_as"
        )
        mock_adapter.save_file = AsyncMock()

        result = await save_as_tool(
            input_data=SaveAsInput(
                file_path="C:/tmp/variant.sldprt", as_copy=True, overwrite=True
            )
        )

        assert result["status"] == "success"
        assert result["message"] == "Copy saved as: C:/tmp/variant.sldprt"
        assert result["kept_original"] is True
        mock_adapter.save_file.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_save_as_export_error_and_fallback_without_methods(
        self, mcp_server, mock_adapter, mock_config
    ):
        """Cover save_as export error branch and no-method fallback branch."""
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)

        save_as_tool = None
        for tool in await mcp_server.list_tools():
            if tool.name == "save_as":
                save_as_tool = tool.fn
                break

        assert save_as_tool is not None

        mock_adapter.export_file = AsyncMock(
            return_value=Mock(is_success=False, error="export failed")
        )
        export_error = await save_as_tool(
            input_data=SaveAsInput(
                file_path="C:/tmp/part.stl",
                format_type="stl",
                overwrite=True,
            )
        )
        assert export_error["status"] == "error"
        assert "export failed" in export_error["message"]

        from fastmcp import FastMCP

        fallback_server = FastMCP("fallback-test")
        await register_file_management_tools(fallback_server, object(), mock_config)

        fallback_save_as = None
        for tool in await fallback_server.list_tools():
            if tool.name == "save_as":
                fallback_save_as = tool.fn
                break

        assert fallback_save_as is not None
        fallback_result = await fallback_save_as(
            input_data=SaveAsInput(
                file_path="C:/tmp/fallback.step",
                format_type="step",
                overwrite=False,
            )
        )
        assert fallback_result["status"] == "error"
        assert "does not support save_file or export_file" in fallback_result["message"]

    @pytest.mark.asyncio
    async def test_save_as_exception_path(self, mcp_server, mock_adapter, mock_config):
        """Cover save_as unexpected exception branch."""
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)

        save_as_tool = None
        for tool in await mcp_server.list_tools():
            if tool.name == "save_as":
                save_as_tool = tool.fn
                break

        assert save_as_tool is not None

        mock_adapter.export_file = AsyncMock(side_effect=RuntimeError("boom"))
        result = await save_as_tool(
            input_data=SaveAsInput(
                file_path="C:/tmp/crash.stl",
                format_type="stl",
                overwrite=True,
            )
        )
        assert result["status"] == "error"
        assert result["error_type"] == "internal"

    @pytest.mark.asyncio
    async def test_get_model_info_list_features_list_configurations_paths(
        self, mcp_server, mock_adapter, mock_config
    ):
        """Cover success/error/exception paths for read-before-write file-management tools."""
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)

        get_model_info_tool = None
        list_features_tool = None
        list_configs_tool = None
        for tool in await mcp_server.list_tools():
            if tool.name == "get_model_info":
                get_model_info_tool = tool.fn
            if tool.name == "list_features":
                list_features_tool = tool.fn
            if tool.name == "list_configurations":
                list_configs_tool = tool.fn

        assert get_model_info_tool is not None
        assert list_features_tool is not None
        assert list_configs_tool is not None

        mock_adapter.get_model_info = AsyncMock(
            return_value=Mock(
                is_success=True,
                data={"title": "Part1", "type": "Part", "feature_count": 3},
                execution_time=0.01,
            )
        )
        info_success = await get_model_info_tool()
        assert info_success["status"] == "success"
        assert info_success["model_info"]["feature_count"] == 3

        mock_adapter.get_model_info = AsyncMock(
            return_value=Mock(is_success=False, error="no active model")
        )
        info_error = await get_model_info_tool()
        assert info_error["status"] == "error"

        mock_adapter.get_model_info = AsyncMock(side_effect=RuntimeError("boom"))
        info_exception = await get_model_info_tool()
        assert info_exception["status"] == "error"
        assert info_exception["error_type"] == "internal"

        mock_adapter.list_features = AsyncMock(
            return_value=Mock(
                is_success=True,
                data=[
                    {"name": "Sketch1", "type": "ProfileFeature", "suppressed": False}
                ],
                execution_time=0.01,
            )
        )
        features_success = await list_features_tool(
            input_data={"include_suppressed": False}
        )
        assert features_success["status"] == "success"
        assert features_success["count"] == 1

        mock_adapter.list_features = AsyncMock(
            return_value=Mock(is_success=False, error="feature tree unavailable")
        )
        features_error = await list_features_tool(
            input_data={"include_suppressed": True}
        )
        assert features_error["status"] == "error"

        mock_adapter.list_features = AsyncMock(side_effect=RuntimeError("explode"))
        features_exception = await list_features_tool(
            input_data={"include_suppressed": True}
        )
        assert features_exception["status"] == "error"

        mock_adapter.list_configurations = AsyncMock(
            return_value=Mock(
                is_success=True, data=["Default", "Alt"], execution_time=0.01
            )
        )
        configs_success = await list_configs_tool()
        assert configs_success["status"] == "success"
        assert configs_success["count"] == 2

        mock_adapter.list_configurations = AsyncMock(
            return_value=Mock(is_success=False, error="config manager failed")
        )
        configs_error = await list_configs_tool()
        assert configs_error["status"] == "error"

        mock_adapter.list_configurations = AsyncMock(
            side_effect=RuntimeError("explode")
        )
        configs_exception = await list_configs_tool()
        assert configs_exception["status"] == "error"

    @pytest.mark.asyncio
    async def test_get_selected_entities_tool_success_and_missing_capability(
        self, mcp_server, mock_adapter, mock_config
    ):
        """get_selected_entities tool surfaces the adapter's selection
        fixture on success, and refuses cleanly when the active adapter has
        no get_selected_entities method at all."""
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)

        tool = None
        for t in await mcp_server.list_tools():
            if t.name == "get_selected_entities":
                tool = t.fn
        assert tool is not None

        await mock_adapter.connect()
        await mock_adapter.create_part()
        result = await tool()
        assert result["status"] == "success"
        assert result["count"] == len(result["entities"])
        assert result["count"] > 0

        from fastmcp import FastMCP

        bare_server = FastMCP("bare-test-server")
        await register_file_management_tools(bare_server, object(), mock_config)
        bare_tool = None
        for t in await bare_server.list_tools():
            if t.name == "get_selected_entities":
                bare_tool = t.fn
        assert bare_tool is not None
        bare_result = await bare_tool()
        assert bare_result["status"] == "error"
        assert "does not support get_selected_entities" in bare_result["message"]

    @pytest.mark.asyncio
    async def test_list_features_tool_flattened_assembly_result(
        self, mcp_server, mock_adapter, mock_config
    ):
        """list_features tool count/features keep working against a real
        (unmocked) flattened Assembly result — guards the design decision
        to keep AdapterResult.data a flat list for assemblies (see OpenSpec
        change assembly-aware-list-features/design.md) against silent
        breakage of the count/features contract.
        """
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)

        list_features_tool = None
        for tool in await mcp_server.list_tools():
            if tool.name == "list_features":
                list_features_tool = tool.fn
        assert list_features_tool is not None

        await mock_adapter.open_model("C:\\mock\\Assem1.sldasm")

        result = await list_features_tool(input_data={"include_suppressed": False})

        assert result["status"] == "success"
        assert isinstance(result["features"], list)
        assert result["count"] == len(result["features"])
        assert result["count"] > 0
        # classify_feature_tree_snapshot must not choke on the new
        # component/component_path keys riding along on each descriptor.
        classification = classify_feature_tree_snapshot(
            {"type": "Assembly"}, result["features"]
        )
        assert classification["family"] is not None

    def test_classify_feature_tree_snapshot_paths(self):
        """Classify common feature families and low-confidence sketch-only snapshots."""
        revolve = classify_feature_tree_snapshot(
            {"type": "Part"},
            [{"name": "Boss-Revolve1", "type": "BossRevolve", "suppressed": False}],
        )
        assert revolve["family"] == "revolve"
        assert revolve["recommended_workflow"] == "direct-mcp-revolve"
        assert revolve["confidence"] == "high"

        sheet_metal = classify_feature_tree_snapshot(
            {"type": "Part"},
            [
                {"name": "Base-Flange1", "type": "Sheet-Metal", "suppressed": False},
                {"name": "Fold1", "type": "Fold", "suppressed": False},
            ],
        )
        assert sheet_metal["family"] == "sheet_metal"
        assert sheet_metal["needs_vba"] is True

        sketch_only = classify_feature_tree_snapshot(
            {"type": "Part"},
            [
                {"name": "Top Plane", "type": "RefPlane", "suppressed": False},
                {"name": "Sketch1", "type": "ProfileFeature", "suppressed": False},
            ],
        )
        assert sketch_only["family"] == "sketch_only"
        assert sketch_only["confidence"] == "low"
        assert sketch_only["warnings"]

    @pytest.mark.asyncio
    async def test_classify_feature_tree_tool_paths(
        self, mcp_server, mock_adapter, mock_config
    ):
        """Cover success, inline-payload, and error paths for classify_feature_tree."""
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)

        classify_tool = None
        for tool in await mcp_server.list_tools():
            if tool.name == "classify_feature_tree":
                classify_tool = tool.fn

        assert classify_tool is not None

        mock_adapter.get_model_info = AsyncMock(
            return_value=Mock(
                is_success=True,
                data={"title": "Bat", "type": "Part", "feature_count": 2},
                execution_time=0.01,
            )
        )
        mock_adapter.list_features = AsyncMock(
            return_value=Mock(
                is_success=True,
                data=[
                    {
                        "name": "Boss-Revolve1",
                        "type": "BossRevolve",
                        "suppressed": False,
                    }
                ],
                execution_time=0.01,
            )
        )

        success = await classify_tool(input_data={"include_suppressed": True})
        assert success["status"] == "success"
        assert success["classification"]["family"] == "revolve"

        inline = await classify_tool(
            input_data={
                "model_info": {"type": "Part"},
                "features": [
                    {"name": "Base-Flange1", "type": "Sheet-Metal", "suppressed": False}
                ],
            }
        )
        assert inline["status"] == "success"
        assert inline["classification"]["family"] == "sheet_metal"

        mock_adapter.list_features = AsyncMock(
            return_value=Mock(is_success=False, error="feature tree unavailable")
        )
        error_result = await classify_tool(input_data={})
        assert error_result["status"] == "error"

        mock_adapter.list_features = AsyncMock(side_effect=RuntimeError("explode"))
        exception_result = await classify_tool(input_data={})
        assert exception_result["status"] == "error"

        # Nothing open: fail, never classify an empty model.
        mock_adapter.get_model_info = AsyncMock(
            return_value=Mock(is_success=False, error="No active model")
        )
        nothing_open = await classify_tool(input_data={})
        assert nothing_open["status"] == "error"
        assert nothing_open["error_type"] == "no_active_document"
        assert "Failed to read the model to classify" in nothing_open["message"]

    @pytest.mark.asyncio
    async def test_load_part_and_load_assembly_paths(
        self, mcp_server, mock_adapter, mock_config
    ):
        """Cover validation and adapter result branches for load_part/load_assembly."""
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)

        load_part_tool = None
        load_assembly_tool = None
        for tool in await mcp_server.list_tools():
            if tool.name == "load_part":
                load_part_tool = tool.fn
            if tool.name == "load_assembly":
                load_assembly_tool = tool.fn

        assert load_part_tool is not None
        assert load_assembly_tool is not None

        invalid_part = await load_part_tool(
            input_data={"file_path": "C:/tmp/not-part.txt"}
        )
        assert invalid_part["status"] == "error"

        invalid_asm = await load_assembly_tool(
            input_data={"file_path": "C:/tmp/not-asm.txt"}
        )
        assert invalid_asm["status"] == "error"

        mock_adapter.open_model = AsyncMock(
            return_value=Mock(
                is_success=True,
                data={
                    "title": "Demo",
                    "path": "C:/tmp/demo.sldprt",
                    "configuration": "Default",
                },
                execution_time=0.02,
            )
        )
        loaded_part = await load_part_tool(
            input_data={"file_path": "C:/tmp/demo.sldprt"}
        )
        assert loaded_part["status"] == "success"
        assert loaded_part["model"]["type"] == "Part"

        loaded_asm = await load_assembly_tool(
            input_data={"file_path": "C:/tmp/demo.sldasm"}
        )
        assert loaded_asm["status"] == "success"
        assert loaded_asm["model"]["type"] == "Assembly"

        mock_adapter.open_model = AsyncMock(
            return_value=Mock(is_success=False, error="open failed")
        )
        failed_part = await load_part_tool(
            input_data={"file_path": "C:/tmp/demo.sldprt"}
        )
        failed_asm = await load_assembly_tool(
            input_data={"file_path": "C:/tmp/demo.sldasm"}
        )
        assert failed_part["status"] == "error"
        assert failed_asm["status"] == "error"

        mock_adapter.open_model = AsyncMock(side_effect=RuntimeError("open crash"))
        except_part = await load_part_tool(
            input_data={"file_path": "C:/tmp/demo.sldprt"}
        )
        except_asm = await load_assembly_tool(
            input_data={"file_path": "C:/tmp/demo.sldasm"}
        )
        assert except_part["status"] == "error"
        assert except_asm["status"] == "error"

    @pytest.mark.asyncio
    async def test_save_part_and_save_assembly_paths(
        self, mcp_server, mock_adapter, mock_config, tmp_path
    ):
        """Cover path normalization and error branches for save_part/save_assembly."""
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)

        save_part_tool = None
        save_assembly_tool = None
        for tool in await mcp_server.list_tools():
            if tool.name == "save_part":
                save_part_tool = tool.fn
            if tool.name == "save_assembly":
                save_assembly_tool = tool.fn

        assert save_part_tool is not None
        assert save_assembly_tool is not None

        empty_part_path = await save_part_tool(input_data={"file_path": "   "})
        assert empty_part_path["status"] == "error"
        assert "empty or whitespace" in empty_part_path["message"]

        extension_only = await save_part_tool(input_data={"file_path": ".sldprt"})
        assert extension_only["status"] == "error"
        assert "missing base filename" in extension_only["message"]

        mock_adapter.save_file = AsyncMock(
            return_value=Mock(is_success=True, execution_time=0.02)
        )

        out_dir = tmp_path / "save_paths"
        out_dir.mkdir(parents=True, exist_ok=True)

        save_part_as = await save_part_tool(
            input_data={"file_path": str(out_dir / "demo.step")}
        )
        assert save_part_as["status"] == "success"
        assert save_part_as["file_path"].endswith(".sldprt")

        save_asm_as = await save_assembly_tool(
            input_data={"file_path": str(out_dir / "demo.step")}
        )
        assert save_asm_as["status"] == "success"
        assert save_asm_as["file_path"].endswith(".sldasm")

        save_part_current = await save_part_tool()
        save_asm_current = await save_assembly_tool()
        assert save_part_current["status"] == "success"
        assert save_asm_current["status"] == "success"

        mock_adapter.save_file = AsyncMock(
            return_value=Mock(is_success=False, error="save failed")
        )
        save_part_err = await save_part_tool(
            input_data={"file_path": str(out_dir / "demo.sldprt")}
        )
        save_asm_err = await save_assembly_tool(
            input_data={"file_path": str(out_dir / "demo.sldasm")}
        )
        assert save_part_err["status"] == "error"
        assert save_asm_err["status"] == "error"

        mock_adapter.save_file = AsyncMock(side_effect=RuntimeError("save crash"))
        save_part_ex = await save_part_tool(
            input_data={"file_path": str(out_dir / "demo.sldprt")}
        )
        save_asm_ex = await save_assembly_tool(
            input_data={"file_path": str(out_dir / "demo.sldasm")}
        )
        assert save_part_ex["status"] == "error"
        assert save_asm_ex["status"] == "error"

    @pytest.mark.asyncio
    async def test_save_tools_path_validation_and_overwrite_policy(
        self, mcp_server, mock_adapter, mock_config, tmp_path
    ):
        """Cover directory/writability/overwrite guards for save_part and save_assembly."""
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)

        save_part_tool = None
        save_assembly_tool = None
        for tool in await mcp_server.list_tools():
            if tool.name == "save_part":
                save_part_tool = tool.fn
            if tool.name == "save_assembly":
                save_assembly_tool = tool.fn

        assert save_part_tool is not None
        assert save_assembly_tool is not None

        missing_dir_part = tmp_path / "missing_part_dir" / "demo.sldprt"
        missing_dir_asm = tmp_path / "missing_asm_dir" / "demo.sldasm"

        missing_part_result = await save_part_tool(
            input_data={"file_path": str(missing_dir_part), "overwrite": True}
        )
        missing_asm_result = await save_assembly_tool(
            input_data={"file_path": str(missing_dir_asm), "overwrite": True}
        )

        assert missing_part_result["status"] == "error"
        assert "Target directory does not exist" in missing_part_result["message"]
        assert missing_asm_result["status"] == "error"
        assert "Target directory does not exist" in missing_asm_result["message"]

        parent_file = tmp_path / "not_a_directory"
        parent_file.write_text("placeholder", encoding="utf-8")
        parent_file_part_target = parent_file / "child_part.sldprt"
        parent_file_asm_target = parent_file / "child_asm.sldasm"

        parent_file_part_result = await save_part_tool(
            input_data={"file_path": str(parent_file_part_target), "overwrite": True}
        )
        parent_file_asm_result = await save_assembly_tool(
            input_data={"file_path": str(parent_file_asm_target), "overwrite": True}
        )

        assert parent_file_part_result["status"] == "error"
        assert (
            "Target parent path is not a directory"
            in parent_file_part_result["message"]
        )
        assert parent_file_asm_result["status"] == "error"
        assert (
            "Target parent path is not a directory" in parent_file_asm_result["message"]
        )

        writable_dir = tmp_path / "writable"
        writable_dir.mkdir(parents=True, exist_ok=True)
        non_writable_part = writable_dir / "no_write_part.sldprt"
        non_writable_asm = writable_dir / "no_write_asm.sldasm"

        with patch(
            "solidworks_mcp.tools.file_management.os.access", return_value=False
        ):
            no_write_part_result = await save_part_tool(
                input_data={"file_path": str(non_writable_part), "overwrite": True}
            )
            no_write_asm_result = await save_assembly_tool(
                input_data={"file_path": str(non_writable_asm), "overwrite": True}
            )

        assert no_write_part_result["status"] == "error"
        assert "Target directory is not writable" in no_write_part_result["message"]
        assert no_write_asm_result["status"] == "error"
        assert "Target directory is not writable" in no_write_asm_result["message"]

        target_dir_part = writable_dir / "target_is_dir.sldprt"
        target_dir_asm = writable_dir / "target_is_dir.sldasm"
        target_dir_part.mkdir(parents=True, exist_ok=True)
        target_dir_asm.mkdir(parents=True, exist_ok=True)

        target_dir_part_result = await save_part_tool(
            input_data={"file_path": str(target_dir_part), "overwrite": True}
        )
        target_dir_asm_result = await save_assembly_tool(
            input_data={"file_path": str(target_dir_asm), "overwrite": True}
        )

        assert target_dir_part_result["status"] == "error"
        assert "Target path is a directory" in target_dir_part_result["message"]
        assert target_dir_asm_result["status"] == "error"
        assert "Target path is a directory" in target_dir_asm_result["message"]

        existing_part = writable_dir / "existing_part.sldprt"
        existing_asm = writable_dir / "existing_asm.sldasm"
        existing_part.write_text("part", encoding="utf-8")
        existing_asm.write_text("assembly", encoding="utf-8")

        exists_no_overwrite_part = await save_part_tool(
            input_data={"file_path": str(existing_part), "overwrite": False}
        )
        exists_no_overwrite_asm = await save_assembly_tool(
            input_data={"file_path": str(existing_asm), "overwrite": False}
        )

        assert exists_no_overwrite_part["status"] == "error"
        assert (
            "File already exists and overwrite=False"
            in exists_no_overwrite_part["message"]
        )
        assert exists_no_overwrite_asm["status"] == "error"
        assert (
            "File already exists and overwrite=False"
            in exists_no_overwrite_asm["message"]
        )

        default_no_overwrite_part = await save_part_tool(
            input_data={"file_path": str(existing_part)}
        )
        default_no_overwrite_asm = await save_assembly_tool(
            input_data={"file_path": str(existing_asm)}
        )

        assert default_no_overwrite_part["status"] == "error"
        assert (
            "File already exists and overwrite=False"
            in default_no_overwrite_part["message"]
        )
        assert default_no_overwrite_asm["status"] == "error"
        assert (
            "File already exists and overwrite=False"
            in default_no_overwrite_asm["message"]
        )

        mock_adapter.save_file = AsyncMock(
            return_value=Mock(is_success=True, execution_time=0.03)
        )

        overwrite_part_ok = await save_part_tool(
            input_data={"file_path": str(existing_part), "overwrite": True}
        )
        overwrite_asm_ok = await save_assembly_tool(
            input_data={"file_path": str(existing_asm), "overwrite": True}
        )

        assert overwrite_part_ok["status"] == "success"
        assert overwrite_asm_ok["status"] == "success"

        new_part_path = Path(tmp_path / "writable" / "new_part_target.step")
        new_asm_path = Path(tmp_path / "writable" / "new_asm_target.step")

        happy_part = await save_part_tool(
            input_data={"file_path": str(new_part_path), "overwrite": False}
        )
        happy_asm = await save_assembly_tool(
            input_data={"file_path": str(new_asm_path), "overwrite": False}
        )

        assert happy_part["status"] == "success"
        assert happy_part["file_path"].endswith(".sldprt")
        assert happy_asm["status"] == "success"
        assert happy_asm["file_path"].endswith(".sldasm")

        saved_paths = [call.args[0] for call in mock_adapter.save_file.await_args_list]
        assert str(existing_part) in saved_paths
        assert str(existing_asm) in saved_paths
        assert str(new_part_path.with_suffix(".sldprt")) in saved_paths
        assert str(new_asm_path.with_suffix(".sldasm")) in saved_paths

    @pytest.mark.asyncio
    async def test_save_assembly_with_references_copy_path(
        self, mcp_server, mock_adapter, mock_config, tmp_path
    ):
        """Copy active assembly and dependencies when include_references=True."""
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)

        save_assembly_tool = None
        for tool in await mcp_server.list_tools():
            if tool.name == "save_assembly":
                save_assembly_tool = tool.fn

        assert save_assembly_tool is not None

        source_dir = tmp_path / "source"
        source_dir.mkdir(parents=True, exist_ok=True)
        source_asm = source_dir / "wifi_box.sldasm"
        source_part_a = source_dir / "router.sldprt"
        source_part_b = source_dir / "lid.sldprt"
        source_asm.write_text("asm", encoding="utf-8")
        source_part_a.write_text("part-a", encoding="utf-8")
        source_part_b.write_text("part-b", encoding="utf-8")

        current_model = Mock()
        current_model.GetPathName = Mock(return_value=str(source_asm))
        current_model.GetDependencies2 = Mock(
            return_value=(
                "router",
                str(source_part_a),
                "lid",
                str(source_part_b),
            )
        )
        mock_adapter.currentModel = current_model
        mock_adapter.save_file = AsyncMock(
            return_value=Mock(is_success=True, execution_time=0.01)
        )

        target_dir = tmp_path / "target"
        target_dir.mkdir(parents=True, exist_ok=True)
        target_asm_path = target_dir / "wifi_box_copy.sldasm"

        result = await save_assembly_tool(
            input_data={
                "file_path": str(target_asm_path),
                "include_references": True,
                "overwrite": False,
            }
        )

        assert result["status"] == "success"
        assert result["copy_method"] == "tool_dependency_copy"
        assert result["file_path"] == str(target_asm_path)
        assert result["copied_file_count"] == 3
        assert target_asm_path.exists()
        assert (target_dir / source_part_a.name).exists()
        assert (target_dir / source_part_b.name).exists()
        assert mock_adapter.save_file.await_count == 0

    @pytest.mark.asyncio
    async def test_save_assembly_with_references_requires_active_model(
        self, mcp_server, mock_adapter, mock_config, tmp_path
    ):
        """Return deterministic error when include_references=True without active model."""
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)

        save_assembly_tool = None
        for tool in await mcp_server.list_tools():
            if tool.name == "save_assembly":
                save_assembly_tool = tool.fn

        assert save_assembly_tool is not None

        mock_adapter.currentModel = None
        target_dir = tmp_path / "target"
        target_dir.mkdir(parents=True, exist_ok=True)
        result = await save_assembly_tool(
            input_data={
                "file_path": str(target_dir / "copy.sldasm"),
                "include_references": True,
            }
        )

        assert result["status"] == "error"
        assert "No active model" in result["message"]

    @pytest.mark.asyncio
    async def test_read_tools_fallback_when_adapter_methods_missing(
        self, mcp_server, mock_config
    ):
        """Cover read-helper adapter-missing branches."""
        await register_file_management_tools(mcp_server, object(), mock_config)

        get_model_info_tool = None
        list_features_tool = None
        list_configs_tool = None
        classify_tool = None
        for tool in await mcp_server.list_tools():
            if tool.name == "get_model_info":
                get_model_info_tool = tool.fn
            if tool.name == "list_features":
                list_features_tool = tool.fn
            if tool.name == "list_configurations":
                list_configs_tool = tool.fn
            if tool.name == "classify_feature_tree":
                classify_tool = tool.fn

        assert get_model_info_tool is not None
        assert list_features_tool is not None
        assert list_configs_tool is not None
        assert classify_tool is not None

        model_info_result = await get_model_info_tool()
        features_result = await list_features_tool(
            input_data={"include_suppressed": False}
        )
        configs_result = await list_configs_tool()
        classify_result = await classify_tool(input_data={"include_suppressed": False})

        assert model_info_result["status"] == "error"
        assert "does not support get_model_info" in model_info_result["message"]
        assert features_result["status"] == "error"
        assert "does not support list_features" in features_result["message"]
        assert configs_result["status"] == "error"
        assert "does not support list_configurations" in configs_result["message"]
        assert classify_result["status"] == "error"
        assert "does not support get_model_info" in classify_result["message"]
        # With model_info passed, it still needs the feature tree.
        classify_features = await classify_tool(
            input_data={"model_info": {"type": "Part"}}
        )
        assert "does not support list_features" in classify_features["message"]

    @pytest.mark.asyncio
    async def test_load_tools_result_value_defaults_with_sparse_payloads(
        self, mcp_server, mock_adapter, mock_config
    ):
        """Cover _result_value defaults for None/sparse model payloads."""
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)

        load_part_tool = None
        load_assembly_tool = None
        for tool in await mcp_server.list_tools():
            if tool.name == "load_part":
                load_part_tool = tool.fn
            if tool.name == "load_assembly":
                load_assembly_tool = tool.fn

        assert load_part_tool is not None
        assert load_assembly_tool is not None

        # result.data is None -> _result_value returns defaults.
        mock_adapter.open_model = AsyncMock(
            return_value=Mock(is_success=True, data=None, execution_time=0.02)
        )
        part_none_data = await load_part_tool(
            input_data={"file_path": "C:/tmp/a.sldprt"}
        )
        assert part_none_data["status"] == "success"
        assert part_none_data["model"]["name"] == "C:/tmp/a.sldprt"
        assert part_none_data["model"]["path"] == "C:/tmp/a.sldprt"
        assert part_none_data["model"]["configuration"] is None  # never assumed

        # Sparse object payload with None values -> _result_value falls through keys/default.
        sparse_model = Mock()
        sparse_model.title = None
        sparse_model.name = None
        sparse_model.path = None
        sparse_model.file_path = None
        sparse_model.configuration = None
        mock_adapter.open_model = AsyncMock(
            return_value=Mock(is_success=True, data=sparse_model, execution_time=0.02)
        )

        asm_sparse = await load_assembly_tool(
            input_data={"file_path": "C:/tmp/a.sldasm"}
        )
        assert asm_sparse["status"] == "success"
        assert asm_sparse["model"]["name"] == "C:/tmp/a.sldasm"
        assert asm_sparse["model"]["path"] == "C:/tmp/a.sldasm"
        assert asm_sparse["model"]["configuration"] is None

        # Dict payload with only None fields exercises dict fallback return-default path.
        mock_adapter.open_model = AsyncMock(
            return_value=Mock(
                is_success=True,
                data={"title": None, "name": None, "path": None, "file_path": None},
                execution_time=0.02,
            )
        )
        part_dict_none = await load_part_tool(
            input_data={"file_path": "C:/tmp/b.sldprt"}
        )
        assert part_dict_none["status"] == "success"
        assert part_dict_none["model"]["name"] == "C:/tmp/b.sldprt"

        # Object payload with a non-null secondary key exercises attribute return path.
        obj_model = Mock()
        obj_model.title = None
        obj_model.name = None
        obj_model.path = None
        obj_model.file_path = "C:/tmp/object-model.sldasm"
        obj_model.configuration = None
        mock_adapter.open_model = AsyncMock(
            return_value=Mock(is_success=True, data=obj_model, execution_time=0.02)
        )
        asm_obj_value = await load_assembly_tool(
            input_data={"file_path": "C:/tmp/c.sldasm"}
        )
        assert asm_obj_value["status"] == "success"
        assert asm_obj_value["model"]["path"] == "C:/tmp/object-model.sldasm"

    @pytest.mark.asyncio
    async def test_save_assembly_with_references_missing_deps_and_collision(
        self, mcp_server, mock_adapter, mock_config, tmp_path
    ):
        """Missing dep files are tracked; colliding names get a numeric suffix."""
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)

        save_assembly_tool = None
        for tool in await mcp_server.list_tools():
            if tool.name == "save_assembly":
                save_assembly_tool = tool.fn

        assert save_assembly_tool is not None

        source_dir = tmp_path / "src_collision"
        source_dir.mkdir(parents=True, exist_ok=True)
        source_asm = source_dir / "box.sldasm"
        source_part = source_dir / "bracket.sldprt"
        source_asm.write_text("asm", encoding="utf-8")
        source_part.write_text("part", encoding="utf-8")

        target_dir = tmp_path / "tgt_collision"
        target_dir.mkdir(parents=True, exist_ok=True)
        # Pre-place a file that collides with the dependency name.
        (target_dir / "bracket.sldprt").write_text("existing", encoding="utf-8")

        current_model = Mock()
        current_model.GetPathName = Mock(return_value=str(source_asm))
        current_model.GetDependencies2 = Mock(
            return_value=(
                str(source_part),
                # This path does not exist — should end up in missing_source_files.
                str(source_dir / "ghost.sldprt"),
            )
        )
        mock_adapter.currentModel = current_model

        target_asm_path = target_dir / "box_copy.sldasm"
        result = await save_assembly_tool(
            input_data={
                "file_path": str(target_asm_path),
                "include_references": True,
                "overwrite": False,
            }
        )

        assert result["status"] == "success"
        assert result["copy_method"] == "tool_dependency_copy"
        # The collision produces bracket_1.sldprt instead of bracket.sldprt.
        assert any("bracket_1.sldprt" in f for f in result["copied_files"])
        # The ghost file ends up in missing_source_files.
        assert any("ghost.sldprt" in f for f in result["missing_source_files"])

    @pytest.mark.asyncio
    async def test_save_assembly_with_references_getdeps_exception(
        self, mcp_server, mock_adapter, mock_config, tmp_path
    ):
        """Error is surfaced cleanly when GetDependencies2 raises."""
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)

        save_assembly_tool = None
        for tool in await mcp_server.list_tools():
            if tool.name == "save_assembly":
                save_assembly_tool = tool.fn

        assert save_assembly_tool is not None

        source_dir = tmp_path / "src_exc"
        source_dir.mkdir(parents=True, exist_ok=True)
        source_asm = source_dir / "crash.sldasm"
        source_asm.write_text("asm", encoding="utf-8")

        current_model = Mock()
        current_model.GetPathName = Mock(return_value=str(source_asm))
        current_model.GetDependencies2 = Mock(side_effect=RuntimeError("COM explosion"))
        mock_adapter.currentModel = current_model

        target_dir = tmp_path / "tgt_exc"
        target_dir.mkdir(parents=True, exist_ok=True)
        result = await save_assembly_tool(
            input_data={
                "file_path": str(target_dir / "crash_copy.sldasm"),
                "include_references": True,
            }
        )

        assert result["status"] == "error"
        assert "COM explosion" in result["message"]

    @pytest.mark.asyncio
    async def test_save_assembly_with_references_unsaved_source(
        self, mcp_server, mock_adapter, mock_config, tmp_path
    ):
        """Return error when active assembly has no path (not yet saved to disk)."""
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)

        save_assembly_tool = None
        for tool in await mcp_server.list_tools():
            if tool.name == "save_assembly":
                save_assembly_tool = tool.fn

        assert save_assembly_tool is not None

        current_model = Mock()
        current_model.GetPathName = Mock(return_value="")
        mock_adapter.currentModel = current_model

        target_dir = tmp_path / "tgt_unsaved"
        target_dir.mkdir(parents=True, exist_ok=True)
        result = await save_assembly_tool(
            input_data={
                "file_path": str(target_dir / "copy.sldasm"),
                "include_references": True,
            }
        )

        assert result["status"] == "error"
        assert "must be saved before" in result["message"]

    @pytest.mark.asyncio
    async def test_save_assembly_with_references_no_getdeps_method(
        self, mcp_server, mock_adapter, mock_config, tmp_path
    ):
        """Error when adapter's model has no GetDependencies2 callable."""
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)

        save_assembly_tool = None
        for tool in await mcp_server.list_tools():
            if tool.name == "save_assembly":
                save_assembly_tool = tool.fn

        assert save_assembly_tool is not None

        source_dir = tmp_path / "src_nodeps"
        source_dir.mkdir(parents=True, exist_ok=True)
        source_asm = source_dir / "nodeps.sldasm"
        source_asm.write_text("asm", encoding="utf-8")

        current_model = Mock(spec=[])  # no attributes at all
        # Manually set GetPathName but not GetDependencies2.
        current_model.GetPathName = Mock(return_value=str(source_asm))
        mock_adapter.currentModel = current_model

        target_dir = tmp_path / "tgt_nodeps"
        target_dir.mkdir(parents=True, exist_ok=True)
        result = await save_assembly_tool(
            input_data={
                "file_path": str(target_dir / "copy.sldasm"),
                "include_references": True,
            }
        )

        assert result["status"] == "error"
        assert "GetDependencies2" in result["message"]

    # ------------------------------------------------------------------
    # pack_and_go_assembly tool
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_pack_and_go_requires_both_paths(
        self, mcp_server, mock_adapter, mock_config, tmp_path
    ):
        """No input, or an empty one: invalid_input naming what is missing."""
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)

        pack_tool = None
        for tool in await mcp_server.list_tools():
            if tool.name == "pack_and_go_assembly":
                pack_tool = tool.fn

        assert pack_tool is not None

        nothing = await pack_tool(input_data=None)
        assert nothing["error_type"] == "invalid_input"

        empty = await pack_tool(input_data={})
        assert empty["error_type"] == "invalid_input"
        assert "source_path" in empty["message"]
        assert "target_dir" in empty["message"]

    @pytest.mark.asyncio
    async def test_pack_and_go_source_not_found(
        self, mcp_server, mock_adapter, mock_config, tmp_path
    ):
        """pack_and_go_assembly returns error when source path does not exist."""
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)

        pack_tool = None
        for tool in await mcp_server.list_tools():
            if tool.name == "pack_and_go_assembly":
                pack_tool = tool.fn

        assert pack_tool is not None

        result = await pack_tool(
            input_data={
                "source_path": str(tmp_path / "ghost.sldasm"),
                "target_dir": str(tmp_path / "out"),
            }
        )
        assert result["status"] == "error"
        assert "Source assembly not found" in result["message"]

    @pytest.mark.asyncio
    async def test_pack_and_go_not_sldasm(
        self, mcp_server, mock_adapter, mock_config, tmp_path
    ):
        """pack_and_go_assembly returns error when source is not a .sldasm file."""
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)

        pack_tool = None
        for tool in await mcp_server.list_tools():
            if tool.name == "pack_and_go_assembly":
                pack_tool = tool.fn

        assert pack_tool is not None

        # Create a .sldprt file (not an assembly) to trigger the extension check.
        not_asm = tmp_path / "part.sldprt"
        not_asm.write_text("placeholder", encoding="utf-8")

        result = await pack_tool(
            input_data={
                "source_path": str(not_asm),
                "target_dir": str(tmp_path / "out"),
            }
        )
        assert result["status"] == "error"
        assert "sldasm" in result["message"]

    @pytest.mark.asyncio
    async def test_pack_and_go_overwrite_guard(
        self, mcp_server, mock_adapter, mock_config, tmp_path
    ):
        """pack_and_go_assembly returns error when target dir has files and overwrite=False."""
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)

        pack_tool = None
        for tool in await mcp_server.list_tools():
            if tool.name == "pack_and_go_assembly":
                pack_tool = tool.fn

        assert pack_tool is not None

        source = tmp_path / "box.sldasm"
        source.write_text("asm", encoding="utf-8")
        out_dir = tmp_path / "out"
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "existing.sldprt").write_text("part", encoding="utf-8")

        result = await pack_tool(
            input_data={
                "source_path": str(source),
                "target_dir": str(out_dir),
                "overwrite": False,
            }
        )
        assert result["status"] == "error"
        assert "overwrite=True" in result["message"]

    @pytest.mark.asyncio
    async def test_pack_and_go_adapter_error(
        self, mcp_server, mock_adapter, mock_config, tmp_path
    ):
        """pack_and_go_assembly surfaces adapter error when pack_and_go_assembly fails."""
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)

        pack_tool = None
        for tool in await mcp_server.list_tools():
            if tool.name == "pack_and_go_assembly":
                pack_tool = tool.fn

        assert pack_tool is not None

        source = tmp_path / "box.sldasm"
        source.write_text("asm", encoding="utf-8")

        mock_adapter.pack_and_go_assembly = AsyncMock(
            return_value=Mock(is_success=False, error="pack failed")
        )

        result = await pack_tool(
            input_data={
                "source_path": str(source),
                "target_dir": str(tmp_path / "out"),
                "overwrite": True,
            }
        )
        assert result["status"] == "error"
        assert "pack failed" in result["message"]

    @pytest.mark.asyncio
    async def test_pack_and_go_warns_about_unsaved_changes(
        self, mcp_server, mock_adapter, mock_config, tmp_path
    ):
        """The copy is of the saved files: open files with changes are named,
        alongside a preview that couldn't be written."""
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)
        tools = {t.name: t.fn for t in await mcp_server.list_tools()}
        source = tmp_path / "box.sldasm"
        source.write_text("asm", encoding="utf-8")
        mock_adapter.pack_and_go_assembly = AsyncMock(
            return_value=Mock(
                is_success=True,
                data={"copied_files": [], "unsaved_changes": ["plate.sldprt"]},
                execution_time=0.5,
            )
        )
        mock_adapter.export_image = AsyncMock(
            return_value=Mock(is_success=False, error="no graphics window")
        )

        result = await tools["pack_and_go_assembly"](
            input_data={
                "source_path": str(source),
                "target_dir": str(tmp_path / "out"),
                "overwrite": True,
                "export_preview": True,
            }
        )

        assert result["status"] == "success"
        assert result["method"] == "dependency_copy"
        assert result["warning"].startswith(
            "plate.sldprt had unsaved changes, which are not in the copy; save, "
            "then pack again to include them. The copy is complete, but the "
            "preview couldn't be written: no graphics window"
        )

    @pytest.mark.asyncio
    async def test_pack_and_go_success_without_preview(
        self, mcp_server, mock_adapter, mock_config, tmp_path
    ):
        """pack_and_go_assembly succeeds and skips preview when export_preview=False."""
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)

        pack_tool = None
        for tool in await mcp_server.list_tools():
            if tool.name == "pack_and_go_assembly":
                pack_tool = tool.fn

        assert pack_tool is not None

        source = tmp_path / "box.sldasm"
        source.write_text("asm", encoding="utf-8")

        mock_adapter.pack_and_go_assembly = AsyncMock(
            return_value=Mock(
                is_success=True,
                data={"source_assembly": str(source), "copied_files": []},
                execution_time=0.5,
            )
        )

        result = await pack_tool(
            input_data={
                "source_path": str(source),
                "target_dir": str(tmp_path / "out"),
                "overwrite": True,
                "export_preview": False,
            }
        )
        assert result["status"] == "success"
        assert result["method"] == "dependency_copy"
        assert "preview_image" not in result

    @pytest.mark.asyncio
    async def test_pack_and_go_success_with_preview(
        self, mcp_server, mock_adapter, mock_config, tmp_path
    ):
        """pack_and_go_assembly includes preview path when export_image succeeds."""
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)

        pack_tool = None
        for tool in await mcp_server.list_tools():
            if tool.name == "pack_and_go_assembly":
                pack_tool = tool.fn

        assert pack_tool is not None

        source = tmp_path / "box.sldasm"
        source.write_text("asm", encoding="utf-8")
        out_dir = tmp_path / "out"

        mock_adapter.pack_and_go_assembly = AsyncMock(
            return_value=Mock(
                is_success=True,
                data={"source_assembly": str(source), "copied_files": []},
                execution_time=0.5,
            )
        )
        mock_adapter.export_image = AsyncMock(return_value=Mock(is_success=True))

        result = await pack_tool(
            input_data={
                "source_path": str(source),
                "target_dir": str(out_dir),
                "overwrite": True,
                "export_preview": True,
            }
        )
        assert result["status"] == "success"
        assert result["preview_image"] is not None
        assert "assembly_preview.png" in result["preview_image"]

    @pytest.mark.asyncio
    async def test_pack_and_go_success_preview_fails(
        self, mcp_server, mock_adapter, mock_config, tmp_path
    ):
        """pack_and_go_assembly sets preview_image=None when export_image fails."""
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)

        pack_tool = None
        for tool in await mcp_server.list_tools():
            if tool.name == "pack_and_go_assembly":
                pack_tool = tool.fn

        assert pack_tool is not None

        source = tmp_path / "box.sldasm"
        source.write_text("asm", encoding="utf-8")

        mock_adapter.pack_and_go_assembly = AsyncMock(
            return_value=Mock(
                is_success=True,
                data={"source_assembly": str(source), "copied_files": []},
                execution_time=0.5,
            )
        )
        mock_adapter.export_image = AsyncMock(
            return_value=Mock(is_success=False, error="no graphics window")
        )

        result = await pack_tool(
            input_data={
                "source_path": str(source),
                "target_dir": str(tmp_path / "out"),
                "overwrite": True,
                "export_preview": True,
            }
        )
        assert result["status"] == "success"
        assert result["preview_image"] is None
        assert result["warning"].startswith(
            "The copy is complete, but the preview couldn't be written: "
            "no graphics window"
        )

    @pytest.mark.asyncio
    async def test_pack_and_go_exception(
        self, mcp_server, mock_adapter, mock_config, tmp_path
    ):
        """pack_and_go_assembly catches unexpected exceptions and returns error."""
        await register_file_management_tools(mcp_server, mock_adapter, mock_config)

        pack_tool = None
        for tool in await mcp_server.list_tools():
            if tool.name == "pack_and_go_assembly":
                pack_tool = tool.fn

        assert pack_tool is not None

        source = tmp_path / "box.sldasm"
        source.write_text("asm", encoding="utf-8")

        mock_adapter.pack_and_go_assembly = AsyncMock(
            side_effect=RuntimeError("unexpected")
        )

        result = await pack_tool(
            input_data={
                "source_path": str(source),
                "target_dir": str(tmp_path / "out"),
                "overwrite": True,
            }
        )
        assert result["status"] == "error"
        assert result["error_type"] == "internal"


# ---- input validators, activate read-back, include_references copy/pack ------


@pytest.mark.parametrize(
    ("schema", "fields", "message"),
    [
        (ActivateDocumentInput, {"title_or_path": "  "}, "title_or_path is required"),
        (
            SaveBodyAsPartInput,
            {"body_name": " ", "file_path": "C:/out.sldprt"},
            "body_name is required",
        ),
        (
            SaveBodyAsPartInput,
            {"body_name": "Boss-Extrude1", "file_path": " "},
            "file_path is required",
        ),
    ],
)
def test_blank_required_fields_are_rejected(schema, fields, message) -> None:
    with pytest.raises(ValueError, match=message):
        schema(**fields)


async def _tool(mcp_server, mock_adapter, mock_config, name):
    await register_file_management_tools(mcp_server, mock_adapter, mock_config)
    return next(t.fn for t in await mcp_server.list_tools() if t.name == name)


@pytest.mark.asyncio
async def test_activate_document_says_when_it_could_not_confirm(
    mcp_server, mock_adapter, mock_config
) -> None:
    from solidworks_mcp.adapters.base import AdapterResult, AdapterResultStatus

    activate = await _tool(mcp_server, mock_adapter, mock_config, "activate_document")
    mock_adapter.activate_document = AsyncMock(
        return_value=AdapterResult(
            status=AdapterResultStatus.SUCCESS, data={"activated": "bracket.SLDPRT"}
        )
    )

    result = await activate({"title_or_path": "bracket"})

    assert result["message"] == (
        "Activated bracket.SLDPRT (could not be read back to confirm)"
    )


def _assembly_on_disk(tmp_path):
    source_dir = tmp_path / "src"
    source_dir.mkdir()
    source_asm = source_dir / "box.sldasm"
    source_asm.write_text("asm", encoding="utf-8")
    return source_dir, source_asm


@pytest.mark.asyncio
async def test_save_assembly_with_references_copies_an_assembly_without_dependencies(
    mcp_server, mock_adapter, mock_config, tmp_path
) -> None:
    """An assembly with no dependencies copies just the assembly file."""
    save_assembly = await _tool(mcp_server, mock_adapter, mock_config, "save_assembly")
    _source_dir, source_asm = _assembly_on_disk(tmp_path)
    (tmp_path / "out").mkdir()
    mock_adapter.currentModel = Mock(
        GetPathName=Mock(return_value=str(source_asm)),
        GetDependencies2=Mock(return_value=None),
    )

    result = await save_assembly(
        {
            "file_path": str(tmp_path / "out" / "box_copy.sldasm"),
            "include_references": True,
        }
    )

    assert result["copy_method"] == "tool_dependency_copy"
    assert result["copied_files"] == [str(tmp_path / "out" / "box_copy.sldasm")]


@pytest.mark.asyncio
async def test_reference_copy_reads_path_property_and_skips_non_model_entries(
    mcp_server, mock_adapter, mock_config, tmp_path
) -> None:
    """GetPathName as a property; non-string dependency entries are ignored.

    The dependency in the target folder is already the file being copied,
    so it is kept rather than duplicated, and a second name collision
    moves on to the next free suffix.
    """
    save_assembly = await _tool(mcp_server, mock_adapter, mock_config, "save_assembly")
    source_dir, source_asm = _assembly_on_disk(tmp_path)
    target_dir = tmp_path / "out"
    target_dir.mkdir()
    in_place = target_dir / "spacer.sldprt"
    in_place.write_text("spacer", encoding="utf-8")
    bracket = source_dir / "bracket.sldprt"
    bracket.write_text("part", encoding="utf-8")
    (target_dir / "bracket.sldprt").write_text("taken", encoding="utf-8")
    (target_dir / "bracket_1.sldprt").write_text("taken", encoding="utf-8")

    from types import SimpleNamespace

    mock_adapter.currentModel = SimpleNamespace(
        Extension=object(),
        GetPathName=str(source_asm),
        GetDependencies2=lambda *_a: (
            42,
            "notes.txt",
            str(bracket),
            str(in_place),
        ),
    )

    result = await save_assembly(
        {
            "file_path": str(target_dir / "box_copy.sldasm"),
            "include_references": True,
        }
    )

    assert result["copied_files"] == sorted(
        [
            str(target_dir / "box_copy.sldasm"),
            str(target_dir / "bracket_2.sldprt"),
            str(in_place),
        ]
    )


@pytest.mark.asyncio
async def test_reference_copy_needs_a_readable_saved_path(
    mcp_server, mock_adapter, mock_config, tmp_path
) -> None:
    """A path read that fails or is missing is reported as 'not saved yet'."""
    save_assembly = await _tool(mcp_server, mock_adapter, mock_config, "save_assembly")
    from types import SimpleNamespace

    def broken():
        raise RuntimeError("COM read failed")

    (tmp_path / "out").mkdir()
    messages = []
    for model in (
        SimpleNamespace(Extension=object(), GetPathName=broken),
        SimpleNamespace(Extension=object()),
    ):
        mock_adapter.currentModel = model
        result = await save_assembly(
            {
                "file_path": str(tmp_path / "out" / "box_copy.sldasm"),
                "include_references": True,
            }
        )
        messages.append(result["message"])

    assert all("must be saved" in m for m in messages)


@pytest.mark.asyncio
async def test_reference_copy_treats_an_unresolvable_target_as_a_new_file(
    mcp_server, mock_adapter, mock_config, tmp_path, monkeypatch
) -> None:
    """If the existing target cannot be resolved, copy under a fresh name."""
    save_assembly = await _tool(mcp_server, mock_adapter, mock_config, "save_assembly")
    source_dir, source_asm = _assembly_on_disk(tmp_path)
    bracket = source_dir / "bracket.sldprt"
    bracket.write_text("part", encoding="utf-8")
    target_dir = tmp_path / "out"
    target_dir.mkdir()
    blocked = target_dir / "bracket.sldprt"
    blocked.write_text("taken", encoding="utf-8")

    real_resolve = Path.resolve

    def resolve(self, strict=False):
        if self == blocked:
            raise OSError("path cannot be resolved")
        return real_resolve(self, strict=strict)

    monkeypatch.setattr(Path, "resolve", resolve)
    mock_adapter.currentModel = Mock(
        GetPathName=Mock(return_value=str(source_asm)),
        GetDependencies2=Mock(return_value=[str(bracket)]),
    )

    result = await save_assembly(
        {
            "file_path": str(target_dir / "box_copy.sldasm"),
            "include_references": True,
        }
    )

    assert str(target_dir / "bracket_1.sldprt") in result["copied_files"]


@pytest.mark.asyncio
async def test_save_as_keeps_an_existing_file_unless_overwrite(
    mcp_server, mock_adapter, mock_config, tmp_path: Path
) -> None:
    save_as = await _tool(mcp_server, mock_adapter, mock_config, "save_as")
    mock_adapter.save_file = AsyncMock(
        return_value=Mock(is_success=True, data=None, execution_time=0.1)
    )
    target = tmp_path / "part.sldprt"
    target.write_bytes(b"original")

    kept = await save_as(input_data={"file_path": str(target)})
    replaced = await save_as(input_data={"file_path": str(target), "overwrite": True})

    assert kept["error_type"] == "invalid_input"
    assert "left untouched" in kept["message"] and "overwrite" in kept["message"]
    assert target.read_bytes() == b"original"
    assert replaced["status"] == "success"
    mock_adapter.save_file.assert_awaited_once_with(str(target))


@pytest.mark.asyncio
async def test_save_file_refuses_force_save(
    mcp_server, mock_adapter, mock_config
) -> None:
    save_file = await _tool(mcp_server, mock_adapter, mock_config, "save_file")
    mock_adapter.save_file = AsyncMock()

    result = await save_file(input_data={"force_save": True})

    assert result["error_type"] == "invalid_input"
    assert "the tool always saves" in result["message"]
    mock_adapter.save_file.assert_not_awaited()


@pytest.mark.asyncio
async def test_get_file_properties_reports_a_failed_model_read(mcp_server, mock_config):
    """The adapter can't read the active document: the error says why."""
    adapter = Mock()
    adapter.get_model_info = AsyncMock(
        return_value=Mock(is_success=False, error="No active model", data=None)
    )
    await register_file_management_tools(mcp_server, adapter, mock_config)
    tool = next(
        t.fn for t in await mcp_server.list_tools() if t.name == "get_file_properties"
    )

    result = await tool()

    assert result["status"] == "error"
    assert "No active model" in result["message"]


def _info(doc_type: str | None, path: str = "") -> Mock:
    """A successful get_model_info result for a document of ``doc_type``."""
    return Mock(
        is_success=True,
        data={"type": doc_type, "path": path, "title": "Doc"},
        error=None,
        execution_time=0.0,
    )


async def _save_file_tool(mcp_server, mock_config, adapter: Mock) -> Any:
    await register_file_management_tools(mcp_server, adapter, mock_config)
    return next(t.fn for t in await mcp_server.list_tools() if t.name == "save_file")


def _save_adapter(doc_type: str | None = "Part") -> Mock:
    adapter = Mock()
    adapter.get_model_info = AsyncMock(return_value=_info(doc_type))
    adapter.save_file = AsyncMock(
        return_value=Mock(is_success=True, data=None, error=None, execution_time=0.0)
    )
    adapter.list_open_documents = AsyncMock(return_value=Mock(is_success=True, data=[]))
    return adapter


@pytest.mark.asyncio
async def test_save_file_to_a_new_path(mcp_server, mock_config, tmp_path) -> None:
    adapter = _save_adapter("Part")
    save = await _save_file_tool(mcp_server, mock_config, adapter)
    target = tmp_path / "bracket.sldprt"

    result = await save(input_data={"file_path": str(target)})

    assert result["status"] == "success"
    assert result["file_path"] == str(target)
    adapter.save_file.assert_awaited_once_with(str(target))


@pytest.mark.asyncio
async def test_save_file_refuses_a_missing_folder(
    mcp_server, mock_config, tmp_path
) -> None:
    adapter = _save_adapter("Part")
    save = await _save_file_tool(mcp_server, mock_config, adapter)
    folder = tmp_path / "no" / "such"

    result = await save(input_data={"file_path": str(folder / "bracket.sldprt")})

    assert result["status"] == "error"
    assert result["error_type"] == "invalid_input"
    assert str(folder) in result["message"]
    adapter.save_file.assert_not_awaited()


@pytest.mark.asyncio
async def test_save_file_refuses_the_wrong_extension(
    mcp_server, mock_config, tmp_path
) -> None:
    adapter = _save_adapter("Assembly")
    save = await _save_file_tool(mcp_server, mock_config, adapter)

    result = await save(input_data={"file_path": str(tmp_path / "frame.sldprt")})

    assert result["status"] == "error"
    assert result["error_type"] == "invalid_input"
    assert ".sldasm" in result["message"]
    adapter.save_file.assert_not_awaited()


@pytest.mark.asyncio
async def test_save_file_keeps_an_existing_file_unless_overwrite(
    mcp_server, mock_config, tmp_path
) -> None:
    adapter = _save_adapter("Part")
    save = await _save_file_tool(mcp_server, mock_config, adapter)
    target = tmp_path / "bracket.sldprt"
    target.write_text("old", encoding="utf-8")

    kept = await save(input_data={"file_path": str(target)})
    replaced = await save(input_data={"file_path": str(target), "overwrite": True})

    assert kept["status"] == "error"
    assert kept["error_type"] == "invalid_input"
    assert "overwrite" in kept["message"]
    assert replaced["status"] == "success"
    adapter.save_file.assert_awaited_once_with(str(target))


@pytest.mark.asyncio
async def test_save_file_in_place_skips_the_checks(mcp_server, mock_config) -> None:
    adapter = _save_adapter(None)
    save = await _save_file_tool(mcp_server, mock_config, adapter)

    result = await save(input_data={})

    assert result["status"] == "success"
    assert "file_path" not in result
    adapter.get_model_info.assert_not_awaited()
    adapter.save_file.assert_awaited_once_with(None)


@pytest.mark.asyncio
async def test_save_file_needs_the_document_type_for_a_new_path(
    mcp_server, mock_config, tmp_path
) -> None:
    adapter = _save_adapter("Unknown")
    save = await _save_file_tool(mcp_server, mock_config, adapter)

    result = await save(input_data={"file_path": str(tmp_path / "x.sldprt")})

    assert result["status"] == "error"
    assert "active document's type" in result["message"]
    adapter.save_file.assert_not_awaited()


@pytest.mark.asyncio
async def test_save_file_reports_a_failed_type_read(
    mcp_server, mock_config, tmp_path
) -> None:
    adapter = _save_adapter("Part")
    adapter.get_model_info = AsyncMock(
        return_value=Mock(is_success=False, data=None, error="No active model")
    )
    save = await _save_file_tool(mcp_server, mock_config, adapter)

    result = await save(input_data={"file_path": str(tmp_path / "x.sldprt")})

    assert result["status"] == "error"
    assert "No active model" in result["message"]


async def _model_info_tool(mcp_server, mock_config, adapter: Mock) -> Any:
    await register_file_management_tools(mcp_server, adapter, mock_config)
    return next(
        t.fn for t in await mcp_server.list_tools() if t.name == "get_model_info"
    )


@pytest.mark.asyncio
async def test_get_model_info_reports_a_saved_file(
    mcp_server, mock_config, tmp_path
) -> None:
    saved = tmp_path / "bracket.sldprt"
    saved.write_bytes(b"x" * 42)
    adapter = Mock()
    adapter.get_model_info = AsyncMock(return_value=_info("Part", str(saved)))
    info_tool = await _model_info_tool(mcp_server, mock_config, adapter)

    info = (await info_tool())["model_info"]

    assert info["size_bytes"] == 42
    assert info["created"] > 0
    assert info["modified"] > 0
    assert info["type"] == "Part"


@pytest.mark.asyncio
async def test_get_model_info_on_an_unsaved_part(mcp_server, mock_config) -> None:
    adapter = Mock()
    adapter.get_model_info = AsyncMock(return_value=_info("Part", ""))
    info_tool = await _model_info_tool(mcp_server, mock_config, adapter)

    result = await info_tool()

    assert result["status"] == "success"
    assert result["model_info"]["size_bytes"] is None
    assert result["model_info"]["created"] is None
    assert result["model_info"]["modified"] is None


@pytest.mark.asyncio
async def test_get_model_info_on_the_mock_adapter_has_no_file(
    mcp_server, mock_config
) -> None:
    """A new mock part's ``Mock://`` path is no file, so the details are null."""
    adapter = MockSolidWorksAdapter({})
    await adapter.connect()
    await adapter.create_part()
    info_tool = await _model_info_tool(mcp_server, mock_config, adapter)

    info = (await info_tool())["model_info"]

    assert info["path"].startswith("Mock://")
    assert info["size_bytes"] is None
