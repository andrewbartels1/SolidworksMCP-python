"""Tests for SolidWorks sketching tools."""

import math
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from fastmcp import FastMCP

from solidworks_mcp.adapters.base import AdapterResult, AdapterResultStatus
from solidworks_mcp.adapters.mock_adapter import MockSolidWorksAdapter
from solidworks_mcp.config import (
    AdapterType,
    DeploymentMode,
    SecurityLevel,
    SolidWorksMCPConfig,
)
from solidworks_mcp.tools.sketching import (
    AddArcInput,
    AddCircleInput,
    AddDimensionInput,
    AddLineInput,
    AddRectangleInput,
    AddRelationInput,
    AddSplineInput,
    CreateSketchInput,
    register_sketching_tools,
)


class TestSketchingTools:
    """Test suite for sketching tools."""

    @pytest.mark.asyncio
    async def test_register_sketching_tools(
        self, mcp_server, mock_adapter, mock_config
    ):
        """Test that sketching tools register correctly."""
        tool_count = await register_sketching_tools(
            mcp_server, mock_adapter, mock_config
        )
        assert tool_count == 6

    @pytest.mark.asyncio
    async def test_create_sketch_on_plane(self, mcp_server, mock_adapter, mock_config):
        """Test creating a sketch on a reference plane."""
        await register_sketching_tools(mcp_server, mock_adapter, mock_config)

        mock_adapter.create_sketch = AsyncMock(
            return_value=Mock(
                is_success=True,
                data={"sketch_name": "Sketch1", "plane": "Front Plane"},
                execution_time=0.3,
            )
        )

        tool_func = None
        for tool in await mcp_server.list_tools():
            if tool.name == "create_sketch":
                tool_func = tool.fn
                break

        assert tool_func is not None

        mock_adapter.rename_feature = AsyncMock()
        input_data = CreateSketchInput(plane="Front Plane", sketch_name="TestSketch")
        result = await tool_func(input_data)

        assert result["status"] == "success"
        # SolidWorks won't rename an open sketch: exit_sketch names it.
        assert result["sketch"]["name"] == "Sketch1"
        assert result["sketch"]["name_on_exit"] == "TestSketch"
        mock_adapter.rename_feature.assert_not_awaited()
        assert result["sketch"]["plane"] == "Front Plane"
        assert result["execution_time"] == 0.3

    @pytest.mark.asyncio
    async def test_create_sketch_on_face(self, mcp_server, mock_adapter, mock_config):
        """Test creating a sketch on a model face."""
        await register_sketching_tools(mcp_server, mock_adapter, mock_config)

        mock_adapter.create_sketch = AsyncMock(
            return_value=Mock(
                is_success=True,
                data={"sketch_name": "Sketch2", "plane": "Face<1>"},
                execution_time=0.4,
            )
        )

        tool_func = None
        for tool in await mcp_server.list_tools():
            if tool.name == "create_sketch":
                tool_func = tool.fn
                break

        input_data = CreateSketchInput(plane="Face<1>", sketch_name="FaceSketch")
        result = await tool_func(input_data)

        assert result["status"] == "success"
        assert result["sketch"]["plane"] == "Face<1>"

    @pytest.mark.asyncio
    async def test_add_line_with_coordinates(
        self, mcp_server, mock_adapter, mock_config
    ):
        """Test adding a line with start and end coordinates."""
        await register_sketching_tools(mcp_server, mock_adapter, mock_config)

        mock_adapter.add_sketch_line = AsyncMock(
            return_value=Mock(
                is_success=True, data={"entity_id": "Line1"}, execution_time=0.2
            )
        )

        tool_func = None
        for tool in await mcp_server.list_tools():
            if tool.name == "add_line":
                tool_func = tool.fn
                break

        input_data = AddLineInput(
            start_x=0.0, start_y=0.0, end_x=50.0, end_y=50.0, construction=False
        )
        result = await tool_func(input_data)

        assert result["status"] == "success"
        assert result["line"]["start"] == {"x": 0.0, "y": 0.0}
        assert result["line"]["end"] == {"x": 50.0, "y": 50.0}
        assert result["line"]["construction"] is False

    @pytest.mark.asyncio
    async def test_add_construction_line(self, mcp_server, mock_adapter, mock_config):
        """Test adding a construction line."""
        await register_sketching_tools(mcp_server, mock_adapter, mock_config)

        mock_adapter.add_sketch_line = AsyncMock(
            return_value=Mock(
                is_success=True, data={"entity_id": "Line2"}, execution_time=0.2
            )
        )
        # The drawing call draws normal geometry on SolidWorks; the tool then
        # makes the new line construction geometry by id.
        mock_adapter.set_construction_geometry = AsyncMock(
            return_value=AdapterResult(status=AdapterResultStatus.SUCCESS, data={})
        )

        tool_func = None
        for tool in await mcp_server.list_tools():
            if tool.name == "add_line":
                tool_func = tool.fn
                break

        input_data = AddLineInput(
            start_x=0.0, start_y=0.0, end_x=100.0, end_y=0.0, construction=True
        )
        result = await tool_func(input_data)

        assert result["status"] == "success"
        assert result["line"]["construction"] is True
        mock_adapter.set_construction_geometry.assert_awaited_once_with(["Line2"], True)

    @pytest.mark.asyncio
    async def test_add_circle_center_radius(
        self, mcp_server, mock_adapter, mock_config
    ):
        """Test adding a circle with center point and radius."""
        await register_sketching_tools(mcp_server, mock_adapter, mock_config)

        mock_adapter.add_sketch_circle = AsyncMock(
            return_value=Mock(
                is_success=True, data={"entity_id": "Circle1"}, execution_time=0.3
            )
        )

        tool_func = None
        for tool in await mcp_server.list_tools():
            if tool.name == "add_circle":
                tool_func = tool.fn
                break

        input_data = AddCircleInput(
            center_x=25.0, center_y=25.0, radius=10.0, construction=False
        )
        result = await tool_func(input_data)

        assert result["status"] == "success"
        assert result["circle"]["center"] == {"x": 25.0, "y": 25.0}
        assert result["circle"]["radius"] == 10.0
        assert result["circle"]["construction"] is False

    @pytest.mark.asyncio
    async def test_add_rectangle_corners(self, mcp_server, mock_adapter, mock_config):
        """Test adding a rectangle with corner coordinates."""
        await register_sketching_tools(mcp_server, mock_adapter, mock_config)

        mock_adapter.add_sketch_rectangle = AsyncMock(
            return_value=Mock(
                is_success=True, data={"entity_id": "Rectangle1"}, execution_time=0.4
            )
        )

        tool_func = None
        for tool in await mcp_server.list_tools():
            if tool.name == "add_rectangle":
                tool_func = tool.fn
                break

        input_data = AddRectangleInput(
            corner1_x=0.0,
            corner1_y=0.0,
            corner2_x=40.0,
            corner2_y=30.0,
            construction=False,
        )
        result = await tool_func(input_data)

        assert result["status"] == "success"
        assert result["rectangle"]["corner1"] == {"x": 0.0, "y": 0.0}
        assert result["rectangle"]["corner2"] == {"x": 40.0, "y": 30.0}
        assert result["rectangle"]["width"] == 40.0
        assert result["rectangle"]["height"] == 30.0

    @pytest.mark.asyncio
    async def test_exit_sketch_mode(self, mcp_server, mock_adapter, mock_config):
        """Test exiting sketch editing mode."""
        await register_sketching_tools(mcp_server, mock_adapter, mock_config)

        mock_adapter.exit_sketch = AsyncMock(
            return_value=Mock(
                is_success=True, data={"sketch_name": "Sketch1"}, execution_time=0.1
            )
        )

        tool_func = None
        for tool in await mcp_server.list_tools():
            if tool.name == "exit_sketch":
                tool_func = tool.fn
                break

        result = await tool_func()

        assert result["status"] == "success"
        assert "Exited sketch editing mode" in result["message"]

    @pytest.mark.asyncio
    async def test_sketch_failure_handling(self, mcp_server, mock_adapter, mock_config):
        """Test error handling when sketch operations fail."""
        await register_sketching_tools(mcp_server, mock_adapter, mock_config)

        mock_adapter.create_sketch = AsyncMock(
            return_value=Mock(
                is_success=False, error="Cannot create sketch on selected plane"
            )
        )

        tool_func = None
        for tool in await mcp_server.list_tools():
            if tool.name == "create_sketch":
                tool_func = tool.fn
                break

        input_data = CreateSketchInput(plane="Invalid Plane")
        result = await tool_func(input_data)

        assert result["status"] == "error"
        assert "Cannot create sketch on selected plane" in result["message"]

    @pytest.mark.asyncio
    async def test_exception_handling(self, mcp_server, mock_adapter, mock_config):
        """Test exception handling in sketching tools."""
        await register_sketching_tools(mcp_server, mock_adapter, mock_config)

        # Mock adapter that raises exception
        mock_adapter.add_sketch_circle = AsyncMock(
            side_effect=Exception("Unexpected error")
        )

        tool_func = None
        for tool in await mcp_server.list_tools():
            if tool.name == "add_circle":
                tool_func = tool.fn
                break

        input_data = AddCircleInput(center_x=0, center_y=0, radius=5)
        result = await tool_func(input_data)

        assert result["status"] == "error"
        assert "Unexpected error" in result["message"]

    @pytest.mark.asyncio
    async def test_input_validation_sketching(self):
        """Test input validation for sketching tools."""
        # Test negative radius
        with pytest.raises(ValueError):
            AddCircleInput(center_x=0, center_y=0, radius=-5)

        # Test empty plane name
        with pytest.raises(ValueError):
            CreateSketchInput(plane="")

        # Test invalid rectangle (same corners)
        with pytest.raises(ValueError):
            AddRectangleInput(corner1_x=0, corner1_y=0, corner2_x=0, corner2_y=0)

    @pytest.mark.asyncio
    async def test_sketch_performance(
        self, mcp_server, mock_adapter, mock_config, perf_monitor
    ):
        """Test performance of sketch operations."""
        await register_sketching_tools(mcp_server, mock_adapter, mock_config)

        mock_adapter.create_sketch = AsyncMock(
            return_value=Mock(
                is_success=True, data={"sketch_name": "PerfSketch"}, execution_time=0.05
            )
        )

        tool_func = None
        for tool in await mcp_server.list_tools():
            if tool.name == "create_sketch":
                tool_func = tool.fn
                break

        perf_monitor.start()
        input_data = CreateSketchInput(plane="Top Plane")
        result = await tool_func(input_data)
        perf_monitor.stop()

        assert result["status"] == "success"
        # Sketch operations should be very fast
        perf_monitor.assert_max_time(0.5)


class TestSketchingToolsBranchCoverage:
    """Branch coverage for uncovered sketching paths."""

    # ── Input model aliases & validation ──────────────────────────────────

    def test_add_line_input_alias_resolution(self):
        """Test add line input alias resolution."""
        inp = AddLineInput(start_x=1.0, start_y=2.0, end_x=3.0, end_y=4.0)
        assert inp.x1 == 1.0 and inp.y1 == 2.0 and inp.x2 == 3.0 and inp.y2 == 4.0

    def test_add_rectangle_input_alias_resolution(self):
        """Test add rectangle input alias resolution."""
        inp = AddRectangleInput(
            corner1_x=0.0, corner1_y=0.0, corner2_x=5.0, corner2_y=6.0
        )
        assert inp.x1 == 0.0 and inp.y1 == 0.0 and inp.x2 == 5.0 and inp.y2 == 6.0

    # ── Fallback adapter paths ────────────────────────────────────────────

    @pytest.mark.asyncio
    async def test_add_line_fallback_path(self, mcp_server, mock_config):
        """Add_line must use adapter.add_line when add_sketch_line is absent."""
        stub = SimpleNamespace()
        stub.add_line = AsyncMock(
            return_value=Mock(is_success=True, data="Line1", execution_time=0.1)
        )
        await register_sketching_tools(mcp_server, stub, mock_config)
        tool_func = next(
            t.fn for t in await mcp_server.list_tools() if t.name == "add_line"
        )
        result = await tool_func(AddLineInput(x1=0, y1=0, x2=10, y2=10))
        assert result["status"] == "success"
        stub.add_line.assert_called_once()

    @pytest.mark.asyncio
    async def test_add_circle_fallback_path(self, mcp_server, mock_config):
        """Add_circle must use adapter.add_circle when add_sketch_circle is absent."""
        stub = SimpleNamespace()
        stub.add_circle = AsyncMock(
            return_value=Mock(is_success=True, data="Circle1", execution_time=0.1)
        )
        await register_sketching_tools(mcp_server, stub, mock_config)
        tool_func = next(
            t.fn for t in await mcp_server.list_tools() if t.name == "add_circle"
        )
        result = await tool_func(AddCircleInput(center_x=0, center_y=0, radius=5))
        assert result["status"] == "success"
        stub.add_circle.assert_called_once()

    @pytest.mark.asyncio
    async def test_add_circle_error_path(self, mcp_server, mock_config):
        """Add_circle should surface adapter error payloads."""
        stub = SimpleNamespace()
        stub.add_circle = AsyncMock(
            return_value=Mock(
                is_success=False, error="circle failed", execution_time=0.1
            )
        )
        await register_sketching_tools(mcp_server, stub, mock_config)
        tool_func = next(
            t.fn for t in await mcp_server.list_tools() if t.name == "add_circle"
        )
        result = await tool_func(AddCircleInput(center_x=0, center_y=0, radius=5))
        assert result["status"] == "error"
        assert "circle failed" in result["message"]

    @pytest.mark.asyncio
    async def test_add_rectangle_fallback_path(self, mcp_server, mock_config):
        """Add_rectangle must use adapter.add_rectangle when add_sketch_rectangle is absent."""
        stub = SimpleNamespace()
        stub.add_rectangle = AsyncMock(
            return_value=Mock(is_success=True, data="Rect1", execution_time=0.1)
        )
        await register_sketching_tools(mcp_server, stub, mock_config)
        tool_func = next(
            t.fn for t in await mcp_server.list_tools() if t.name == "add_rectangle"
        )
        result = await tool_func(AddRectangleInput(x1=0, y1=0, x2=10, y2=10))
        assert result["status"] == "success"
        stub.add_rectangle.assert_called_once()

    # ── Error return paths (is_success=False) ────────────────────────────

    @pytest.mark.asyncio
    async def test_sketch_tools_error_paths(self, mcp_server, mock_config):
        """All sketch adapter tools return status=error when adapter returns is_success=False."""
        err = Mock(is_success=False, error="adapter error")
        stub = SimpleNamespace()
        stub.add_arc = AsyncMock(return_value=err)
        stub.add_spline = AsyncMock(return_value=err)
        stub.add_centerline = AsyncMock(return_value=err)
        stub.add_polygon = AsyncMock(return_value=err)
        stub.add_ellipse = AsyncMock(return_value=err)
        stub.add_sketch_constraint = AsyncMock(return_value=err)
        stub.add_sketch_dimension = AsyncMock(return_value=err)
        stub.sketch_linear_pattern = AsyncMock(return_value=err)
        stub.sketch_circular_pattern = AsyncMock(return_value=err)
        stub.sketch_mirror = AsyncMock(return_value=err)
        stub.sketch_offset = AsyncMock(return_value=err)

        await register_sketching_tools(mcp_server, stub, mock_config)
        by_name = {t.name: t.fn for t in await mcp_server.list_tools()}

        cases = [
            (
                "add_arc",
                AddArcInput(
                    center_x=0, center_y=0, start_x=5, start_y=0, end_x=0, end_y=5
                ),
            ),
            ("add_spline", AddSplineInput(points=[{"x": 0, "y": 0}, {"x": 5, "y": 5}])),
            ("add_centerline", AddLineInput(x1=0, y1=0, x2=0, y2=10)),
            ("add_polygon", {"center_x": 0, "center_y": 0, "radius": 10, "sides": 6}),
            (
                "add_ellipse",
                {"center_x": 0, "center_y": 0, "major_axis": 20, "minor_axis": 10},
            ),
            (
                "add_sketch_constraint",
                AddRelationInput(entity1="Line1", relation_type="horizontal"),
            ),
            (
                "add_sketch_dimension",
                AddDimensionInput(entity1="Line1", dimension_type="linear", value=10.0),
            ),
            ("sketch_linear_pattern", {"entities": ["Circle1"], "count": 3}),
            ("sketch_circular_pattern", {"entities": ["Circle1"], "count": 6}),
            ("sketch_mirror", {"entities": ["Line1"], "mirror_line": "CL1"}),
            ("sketch_offset", {"entities": ["Line1"], "offset_distance": 5.0}),
        ]
        for name, arg in cases:
            result = await by_name[name](arg)
            assert result["status"] == "error", f"{name} should return error"

    # ── Exception paths ───────────────────────────────────────────────────

    @pytest.mark.asyncio
    async def test_sketch_tools_exception_paths(self, mcp_server, mock_config):
        """All sketch adapter tools return status=error when adapter raises an exception."""
        exc = RuntimeError("unexpected")
        stub = SimpleNamespace()
        stub.add_arc = AsyncMock(side_effect=exc)
        stub.add_spline = AsyncMock(side_effect=exc)
        stub.add_centerline = AsyncMock(side_effect=exc)
        stub.add_polygon = AsyncMock(side_effect=exc)
        stub.add_ellipse = AsyncMock(side_effect=exc)
        stub.add_sketch_constraint = AsyncMock(side_effect=exc)
        stub.add_sketch_dimension = AsyncMock(side_effect=exc)
        stub.sketch_linear_pattern = AsyncMock(side_effect=exc)
        stub.sketch_circular_pattern = AsyncMock(side_effect=exc)
        stub.sketch_mirror = AsyncMock(side_effect=exc)
        stub.sketch_offset = AsyncMock(side_effect=exc)

        await register_sketching_tools(mcp_server, stub, mock_config)
        by_name = {t.name: t.fn for t in await mcp_server.list_tools()}

        cases = [
            (
                "add_arc",
                AddArcInput(
                    center_x=0, center_y=0, start_x=5, start_y=0, end_x=0, end_y=5
                ),
            ),
            ("add_spline", AddSplineInput(points=[{"x": 0, "y": 0}])),
            ("add_centerline", AddLineInput(x1=0, y1=0, x2=0, y2=10)),
            ("add_polygon", {"center_x": 0}),
            ("add_ellipse", {"center_x": 0}),
            (
                "add_sketch_constraint",
                AddRelationInput(entity1="L1", relation_type="parallel"),
            ),
            (
                "add_sketch_dimension",
                AddDimensionInput(entity1="L1", dimension_type="linear", value=5.0),
            ),
            ("sketch_linear_pattern", {"entities": []}),
            ("sketch_circular_pattern", {"entities": []}),
            ("sketch_mirror", {"entities": []}),
            ("sketch_offset", {"entities": []}),
        ]
        for name, arg in cases:
            result = await by_name[name](arg)
            assert result["status"] == "error", (
                f"{name} should return error on exception"
            )

    # ── sketch_mirror / sketch_offset success paths ───────────────────────

    @pytest.mark.asyncio
    async def test_sketch_mirror_success_path(self, mcp_server, mock_config):
        """Test sketch mirror success path."""
        stub = SimpleNamespace()
        stub.sketch_mirror = AsyncMock(
            return_value=Mock(is_success=True, data="Mirror1", execution_time=0.1)
        )
        await register_sketching_tools(mcp_server, stub, mock_config)
        tool_func = next(
            t.fn for t in await mcp_server.list_tools() if t.name == "sketch_mirror"
        )
        result = await tool_func({"entities": ["Line1", "Arc1"], "mirror_line": "CL1"})
        assert result["status"] == "success"
        assert result["mirror"]["entities"] == ["Line1", "Arc1"]

    @pytest.mark.asyncio
    async def test_sketch_offset_outward_and_inward(self, mcp_server, mock_config):
        """Test sketch offset outward and inward."""
        stub = SimpleNamespace()
        stub.sketch_offset = AsyncMock(
            return_value=Mock(is_success=True, data="Offset1", execution_time=0.1)
        )
        await register_sketching_tools(mcp_server, stub, mock_config)
        tool_func = next(
            t.fn for t in await mcp_server.list_tools() if t.name == "sketch_offset"
        )

        r1 = await tool_func(
            {"entities": ["R1"], "offset_distance": 3.0, "reverse_direction": False}
        )
        assert r1["status"] == "success" and r1["offset"]["direction"] == "outward"

        stub.sketch_offset = AsyncMock(
            return_value=Mock(is_success=True, data="Offset2", execution_time=0.1)
        )
        r2 = await tool_func(
            {"entities": ["R1"], "offset_distance": 3.0, "reverse_direction": True}
        )
        assert r2["status"] == "success" and r2["offset"]["direction"] == "inward"

    # ── sketch_tutorial_simple_hole no-arg failure paths ─────────────────

    @pytest.mark.asyncio
    async def test_sketch_tutorial_hole_create_sketch_failure(
        self, mcp_server, mock_config
    ):
        """Test sketch tutorial hole create sketch failure."""
        stub = SimpleNamespace()
        stub.create_sketch = AsyncMock(
            return_value=Mock(is_success=False, error="sketch failed")
        )
        await register_sketching_tools(mcp_server, stub, mock_config)
        tool_func = next(
            t.fn
            for t in await mcp_server.list_tools()
            if t.name == "sketch_tutorial_simple_hole"
        )
        result = await tool_func()
        assert result["status"] == "error" and "sketch failed" in result["message"]

    @pytest.mark.asyncio
    async def test_check_sketch_fully_defined_success_empty_payload_and_exception(
        self, mcp_server, mock_config
    ):
        """Sketch-definition helper should handle empty successful payloads and exceptions."""
        stub = SimpleNamespace()
        stub.check_sketch_fully_defined = AsyncMock(
            return_value=Mock(is_success=True, data=None, execution_time=0.1)
        )
        stub.list_sketch_entities = AsyncMock(
            return_value=Mock(is_success=False, data=None)
        )
        await register_sketching_tools(mcp_server, stub, mock_config)
        by_name = {t.name: t.fn for t in await mcp_server.list_tools()}

        success = await by_name["check_sketch_fully_defined"]()
        assert success["status"] == "success"
        assert success["sketch"] == {}
        assert "unknown" in success["message"]

        stub.check_sketch_fully_defined = AsyncMock(side_effect=RuntimeError("boom"))
        failure = await by_name["check_sketch_fully_defined"]()
        assert failure["status"] == "error"
        assert failure["error_type"] == "internal"

    @pytest.mark.asyncio
    async def test_check_sketch_fully_defined_names_a_fix(
        self, mcp_server, mock_config
    ):
        """A sketch that reads back held by a Fix is not defined by design."""
        stub = SimpleNamespace()
        stub.check_sketch_fully_defined = AsyncMock(
            return_value=Mock(
                is_success=True,
                data={"definition_state": "fully_defined"},
                execution_time=0.1,
            )
        )
        fix = {"type": "fix", "entities": ["Line_1"]}
        stub.list_sketch_entities = AsyncMock(
            return_value=Mock(
                is_success=True,
                data={"definition": "fully_defined", "relations": [fix]},
            )
        )
        await register_sketching_tools(mcp_server, stub, mock_config)
        by_name = {t.name: t.fn for t in await mcp_server.list_tools()}

        reply = await by_name["check_sketch_fully_defined"]({"sketch_name": "S1"})

        assert reply["sketch"]["fixed"] == ["Line_1"]
        assert reply["sketch"]["defined_by_design"] is False
        assert "definition" not in reply["sketch"]
        stub.list_sketch_entities.assert_awaited_once_with("S1")

    @pytest.mark.asyncio
    async def test_sketch_tutorial_hole_add_circle_failure(
        self, mcp_server, mock_config
    ):
        """Test sketch tutorial hole add circle failure."""
        stub = SimpleNamespace()
        stub.create_sketch = AsyncMock(
            return_value=Mock(is_success=True, data="S1", execution_time=0.1)
        )
        stub.add_circle = AsyncMock(
            return_value=Mock(is_success=False, error="circle failed")
        )
        await register_sketching_tools(mcp_server, stub, mock_config)
        tool_func = next(
            t.fn
            for t in await mcp_server.list_tools()
            if t.name == "sketch_tutorial_simple_hole"
        )
        result = await tool_func()
        assert result["status"] == "error" and "circle failed" in result["message"]

    @pytest.mark.asyncio
    async def test_sketch_tutorial_hole_exit_sketch_failure(
        self, mcp_server, mock_config
    ):
        """Test sketch tutorial hole exit sketch failure."""
        stub = SimpleNamespace()
        stub.create_sketch = AsyncMock(
            return_value=Mock(is_success=True, data="S1", execution_time=0.1)
        )
        stub.add_circle = AsyncMock(
            return_value=Mock(is_success=True, data="C1", execution_time=0.1)
        )
        stub.exit_sketch = AsyncMock(
            return_value=Mock(is_success=False, error="exit failed")
        )
        await register_sketching_tools(mcp_server, stub, mock_config)
        tool_func = next(
            t.fn
            for t in await mcp_server.list_tools()
            if t.name == "sketch_tutorial_simple_hole"
        )
        result = await tool_func()
        assert result["status"] == "error" and "exit failed" in result["message"]

    @pytest.mark.asyncio
    async def test_sketch_tutorial_hole_exception(self, mcp_server, mock_config):
        """Test sketch tutorial hole exception."""
        stub = SimpleNamespace()
        stub.create_sketch = AsyncMock(side_effect=RuntimeError("boom"))
        await register_sketching_tools(mcp_server, stub, mock_config)
        tool_func = next(
            t.fn
            for t in await mcp_server.list_tools()
            if t.name == "sketch_tutorial_simple_hole"
        )
        result = await tool_func()
        assert result["status"] == "error"


def _ok(data):
    """Test helper for ok."""
    return SimpleNamespace(
        is_success=True,
        data=data,
        error=None,
        execution_time=0.01,
    )


async def _tool(mcp_server, name: str):
    """Test helper for tool."""
    for registered in await mcp_server.list_tools():
        if registered.name == name:
            return registered.fn
    raise AssertionError(f"Tool not found: {name}")


class _SketchAdapterStub:
    """Test suite for SketchAdapterStub."""

    async def create_sketch(self, _plane):
        """Test helper for create sketch."""
        return _ok({"sketch_name": "Sketch1"})

    async def rename_feature(self, _old, new):
        """Test helper for rename feature."""
        return _ok({"new_name": new})

    async def add_sketch_line(self, *_args):
        """Test helper for add sketch line."""
        return _ok({"entity_id": "Line1"})

    async def add_line(self, *_args):
        """Test helper for add line."""
        return _ok("Line2")

    async def add_sketch_circle(self, *_args):
        """Test helper for add sketch circle."""
        return _ok({"entity_id": "Circle1"})

    async def add_circle(self, *_args):
        """Test helper for add circle."""
        return _ok("Circle2")

    async def add_sketch_rectangle(self, *_args):
        """Test helper for add sketch rectangle."""
        return _ok({"entity_id": "Rect1"})

    async def add_rectangle(self, *_args):
        """Test helper for add rectangle."""
        return _ok("Rect2")

    async def exit_sketch(self):
        """Test helper for exit sketch."""
        return _ok(None)

    async def sketch_fully_define(self):
        """Nothing to add."""
        return _ok({"after": "fully_defined"})

    async def add_arc(self, *_args):
        """Test helper for add arc."""
        return _ok("Arc1")

    async def add_spline(self, *_args):
        """Test helper for add spline."""
        return _ok("Spline1")

    async def add_centerline(self, *_args):
        """Test helper for add centerline."""
        return _ok("CL1")

    async def add_polygon(self, *_args):
        """Test helper for add polygon."""
        return _ok("Poly1")

    async def add_ellipse(self, *_args):
        """Test helper for add ellipse."""
        return _ok("Ellipse1")

    async def add_sketch_constraint(self, *_args):
        """Test helper for add sketch constraint."""
        return _ok("Constraint1")

    async def add_sketch_dimension(self, *_args):
        """Test helper for add sketch dimension."""
        return _ok("Dim1")

    async def sketch_linear_pattern(self, *_args):
        """Test helper for sketch linear pattern."""
        return _ok("LP1")

    async def sketch_circular_pattern(self, *_args):
        """Test helper for sketch circular pattern."""
        return _ok("CP1")

    async def sketch_mirror(self, *_args):
        """Test helper for sketch mirror."""
        return _ok("Mirror1")

    async def sketch_offset(self, *_args):
        """Test helper for sketch offset."""
        return _ok("Offset1")

    async def create_cut(self, *_args):
        """Test helper for create cut."""
        return _ok("Cut1")


@pytest.mark.asyncio
async def test_sketching_tools_uncovered_paths(mcp_server, mock_config):
    """Test sketching tools uncovered paths."""
    await register_sketching_tools(mcp_server, _SketchAdapterStub(), mock_config)

    assert (
        await (await _tool(mcp_server, "create_sketch"))(
            input_data=CreateSketchInput(plane="Top", sketch_name="S1")
        )
    )["status"] == "success"
    assert (
        await (await _tool(mcp_server, "add_line"))(
            input_data=AddLineInput(start_x=0, start_y=0, end_x=5, end_y=0)
        )
    )["status"] == "success"
    assert (
        await (await _tool(mcp_server, "add_circle"))(
            input_data=AddCircleInput(center_x=0, center_y=0, radius=2)
        )
    )["status"] == "success"
    assert (
        await (await _tool(mcp_server, "add_rectangle"))(
            input_data=AddRectangleInput(
                corner1_x=0, corner1_y=0, corner2_x=5, corner2_y=3
            )
        )
    )["status"] == "success"
    assert (await (await _tool(mcp_server, "exit_sketch"))())["status"] == "success"
    assert (
        await (await _tool(mcp_server, "add_arc"))(
            input_data=AddArcInput(
                center_x=0, center_y=0, start_x=1, start_y=0, end_x=0, end_y=1
            )
        )
    )["status"] == "success"
    assert (
        await (await _tool(mcp_server, "add_spline"))(
            input_data=AddSplineInput(
                points=[{"x": 0, "y": 0}, {"x": 1, "y": 1}, {"x": 2, "y": 0}]
            )
        )
    )["status"] == "success"
    assert (
        await (await _tool(mcp_server, "add_centerline"))(
            input_data=AddLineInput(x1=0, y1=0, x2=0, y2=5)
        )
    )["status"] == "success"
    assert (
        await (await _tool(mcp_server, "add_polygon"))(
            input_data={"sides": 6, "radius": 5}
        )
    )["status"] == "success"
    assert (
        await (await _tool(mcp_server, "add_ellipse"))(
            input_data={"major_axis": 10, "minor_axis": 5}
        )
    )["status"] == "success"
    assert (
        await (await _tool(mcp_server, "add_sketch_constraint"))(
            input_data=AddRelationInput(
                entity1="L1", entity2="L2", relation_type="parallel"
            )
        )
    )["status"] == "success"
    assert (
        await (await _tool(mcp_server, "add_sketch_dimension"))(
            input_data=AddDimensionInput(
                entity1="L1", dimension_type="linear", value=10
            )
        )
    )["status"] == "success"
    assert (
        await (await _tool(mcp_server, "sketch_linear_pattern"))(
            input_data={"entities": ["L1"], "count": 3}
        )
    )["status"] == "success"
    assert (
        await (await _tool(mcp_server, "sketch_circular_pattern"))(
            input_data={"entities": ["L1"], "count": 6}
        )
    )["status"] == "success"
    assert (
        await (await _tool(mcp_server, "sketch_mirror"))(
            input_data={"entities": ["L1"], "mirror_line": "CL1"}
        )
    )["status"] == "success"
    assert (
        await (await _tool(mcp_server, "sketch_offset"))(
            input_data={"entities": ["L1"], "offset_distance": 1.5}
        )
    )["status"] == "success"
    assert (await (await _tool(mcp_server, "sketch_tutorial_simple_hole"))())[
        "status"
    ] == "success"


@pytest.mark.asyncio
async def test_sketching_error_branches_with_exceptions(mcp_server, mock_config):
    """Test sketching error branches with exceptions."""
    adapter = _SketchAdapterStub()
    adapter.add_arc = AsyncMock(side_effect=RuntimeError("arc failed"))
    await register_sketching_tools(mcp_server, adapter, mock_config)

    result = await (await _tool(mcp_server, "add_arc"))(
        input_data=AddArcInput(
            center_x=0, center_y=0, start_x=1, start_y=0, end_x=0, end_y=1
        )
    )
    assert result["status"] == "error"


@pytest.mark.asyncio
async def test_add_polygon_passes_its_angle_on(mcp_server, mock_config):
    """The angle reaches the adapter and comes back in the reply (0 by default)."""
    adapter = _SketchAdapterStub()
    adapter.add_polygon = AsyncMock(
        return_value=AdapterResult(status=AdapterResultStatus.SUCCESS, data="P_1")
    )
    await register_sketching_tools(mcp_server, adapter, mock_config)
    tool = await _tool(mcp_server, "add_polygon")

    turned = await tool(input_data={"radius": 6.5, "sides": 6, "angle": 30})
    plain = await tool(input_data={"radius": 6.5, "sides": 6})

    assert adapter.add_polygon.await_args_list[0].args == (0.0, 0.0, 6.5, 6, 30.0)
    assert turned["polygon"]["angle"] == 30.0
    assert plain["polygon"]["angle"] == 0.0


@pytest.mark.asyncio
async def test_add_sketch_text_passes_everything_on(mcp_server, mock_config):
    """Every input reaches the adapter; the reply carries what SolidWorks shows."""
    adapter = _SketchAdapterStub()
    adapter.add_sketch_text = AsyncMock(
        return_value=AdapterResult(
            status=AdapterResultStatus.SUCCESS,
            data={"id": "Text_1", "text": "size 13.00 mm", "height": 4.0},
        )
    )
    await register_sketching_tools(mcp_server, adapter, mock_config)
    tool = await _tool(mcp_server, "add_sketch_text")

    reply = await tool(
        input_data={
            "text": 'size $PRP:"Size" mm',
            "height": 4,
            "center_at": [60, 2, 0],
        }
    )

    assert adapter.add_sketch_text.await_args.args == (
        'size $PRP:"Size" mm',
        0.0,
        0.0,
        4.0,
        [60.0, 2.0, 0.0],
    )
    assert reply["status"] == "success"
    assert reply["sketch_text"] == {
        "id": "Text_1",
        "text": "size 13.00 mm",
        "height": 4.0,
        "center_at": [60.0, 2.0, 0.0],
    }


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "bad",
    [{"text": ""}, {"text": "a", "height": 0}, {"text": "a", "center_at": [1, 2]}],
)
async def test_add_sketch_text_rejects_bad_input(mcp_server, mock_config, bad):
    adapter = _SketchAdapterStub()
    adapter.add_sketch_text = AsyncMock()
    await register_sketching_tools(mcp_server, adapter, mock_config)

    reply = await (await _tool(mcp_server, "add_sketch_text"))(input_data=bad)

    assert reply["error_type"] == "invalid_input"
    adapter.add_sketch_text.assert_not_awaited()


@pytest.mark.asyncio
async def test_add_sketch_text_failure_is_an_error(mcp_server, mock_config):
    adapter = _SketchAdapterStub()
    adapter.add_sketch_text = AsyncMock(
        return_value=AdapterResult(status=AdapterResultStatus.ERROR, error="no sketch")
    )
    await register_sketching_tools(mcp_server, adapter, mock_config)

    reply = await (await _tool(mcp_server, "add_sketch_text"))(input_data={"text": "a"})

    assert reply["status"] == "error"
    assert "no sketch" in reply["message"]


@pytest.mark.asyncio
async def test_set_sketch_text_gives_before_and_after(mcp_server, mock_config):
    adapter = _SketchAdapterStub()
    adapter.set_sketch_text = AsyncMock(
        return_value=AdapterResult(
            status=AdapterResultStatus.SUCCESS,
            data={"sketch": "Sketch12", "before": ["13.00"], "after": ["19.00"]},
        )
    )
    await register_sketching_tools(mcp_server, adapter, mock_config)
    tool = await _tool(mcp_server, "set_sketch_text")

    reply = await tool(input_data={"sketch_name": "Sketch12", "text": "x"})
    bad = await tool(input_data={"sketch_name": "", "text": "x"})

    adapter.set_sketch_text.assert_awaited_once_with("Sketch12", "x")
    assert reply["sketch_text"]["after"] == ["19.00"]
    assert "Sketch12 now reads ['19.00']" in reply["message"]
    assert bad["error_type"] == "invalid_input"


@pytest.mark.asyncio
async def test_add_ellipse_passes_its_angle_on(mcp_server, mock_config):
    """The angle reaches the adapter and comes back in the reply (0 by default)."""
    adapter = _SketchAdapterStub()
    adapter.add_ellipse = AsyncMock(
        return_value=AdapterResult(status=AdapterResultStatus.SUCCESS, data="E_1")
    )
    await register_sketching_tools(mcp_server, adapter, mock_config)
    tool = await _tool(mcp_server, "add_ellipse")

    turned = await tool(input_data={"major_axis": 13, "minor_axis": 2.6, "angle": 15})
    plain = await tool(input_data={"major_axis": 13, "minor_axis": 2.6})

    assert adapter.add_ellipse.await_args_list[0].args == (0.0, 0.0, 13, 2.6, 15, None)
    assert turned["ellipse"]["angle"] == 15
    assert plain["ellipse"]["angle"] == 0.0


@pytest.mark.asyncio
async def test_sketching_tool_error_return_branches(mcp_server, mock_config):
    """Test sketching tool error return branches."""
    adapter = _SketchAdapterStub()
    adapter.add_polygon = AsyncMock(
        return_value=SimpleNamespace(
            is_success=False, error="poly", execution_time=0.01
        )
    )
    adapter.add_ellipse = AsyncMock(
        return_value=SimpleNamespace(
            is_success=False, error="ellipse", execution_time=0.01
        )
    )
    adapter.sketch_mirror = AsyncMock(
        return_value=SimpleNamespace(
            is_success=False, error="mirror", execution_time=0.01
        )
    )
    adapter.sketch_offset = AsyncMock(
        return_value=SimpleNamespace(
            is_success=False, error="offset", execution_time=0.01
        )
    )
    await register_sketching_tools(mcp_server, adapter, mock_config)

    assert (await (await _tool(mcp_server, "add_polygon"))(input_data={"sides": 5}))[
        "status"
    ] == "error"
    assert (
        await (await _tool(mcp_server, "add_ellipse"))(
            input_data={"major_axis": 10, "minor_axis": 5}
        )
    )["status"] == "error"
    assert (
        await (await _tool(mcp_server, "sketch_mirror"))(
            input_data={"entities": ["L1"], "mirror_line": "CL1"}
        )
    )["status"] == "error"
    assert (
        await (await _tool(mcp_server, "sketch_offset"))(
            input_data={"entities": ["L1"], "offset_distance": 1.0}
        )
    )["status"] == "error"


def _make_mcp():
    """Create a plain FastMCP instance."""
    mcp = FastMCP("test")
    return mcp


def _make_config():
    """Test make config."""

    return SolidWorksMCPConfig(
        deployment_mode=DeploymentMode.LOCAL,
        security_level=SecurityLevel.MINIMAL,
        adapter_type=AdapterType.MOCK,
        mock_solidworks=True,
    )


async def _get_tool(mcp, name: str):
    """Test get tool."""

    for tool in await mcp.list_tools():
        if tool.name == name:
            return tool.fn
    raise KeyError(f"Tool {name!r} not registered in list_tools()")


def _error_adapter(method_name: str, exc=RuntimeError("boom")):
    """Return a MockSolidWorksAdapter with one method patched to raise."""
    adapter = MockSolidWorksAdapter({})
    setattr(adapter, method_name, AsyncMock(side_effect=exc))
    return adapter


def _error_result_adapter(method_name: str, error_msg="adapter_error"):
    """Return adapter with method that returns an error AdapterResult."""
    adapter = MockSolidWorksAdapter({})
    setattr(
        adapter,
        method_name,
        AsyncMock(
            return_value=AdapterResult(
                status=AdapterResultStatus.ERROR, error=error_msg
            )
        ),
    )
    return adapter


class TestSketchingExceptionPaths:
    """Test sketching exception paths."""

    @pytest.mark.asyncio
    async def test_create_sketch_exception_handler(self):
        """Lines 324-326 — create_sketch exception → error dict."""
        from solidworks_mcp.tools.sketching import (
            CreateSketchInput,
            register_sketching_tools,
        )

        mcp = _make_mcp()
        adapter = _error_adapter("create_sketch")
        await register_sketching_tools(mcp, adapter, _make_config())

        fn = await _get_tool(mcp, "create_sketch")
        result = await fn(CreateSketchInput(plane="Front"))
        assert result["status"] == "error"
        assert result["error_type"] == "internal"

    @pytest.mark.asyncio
    async def test_add_line_adapter_error_result(self):
        """Lines 416-419 — add_sketch_line returns error result → error dict."""
        from solidworks_mcp.tools.sketching import (
            AddLineInput,
            register_sketching_tools,
        )

        mcp = _make_mcp()
        adapter = _error_result_adapter("add_sketch_line", "line failed")
        await register_sketching_tools(mcp, adapter, _make_config())

        fn = await _get_tool(mcp, "add_line")
        result = await fn(AddLineInput(x1=0, y1=0, x2=1, y2=1))
        assert result["status"] == "error"
        assert "line failed" in result["message"]

    @pytest.mark.asyncio
    async def test_add_line_exception_handler(self):
        """Lines 421-426 — add_line exception → error dict."""
        from solidworks_mcp.tools.sketching import (
            AddLineInput,
            register_sketching_tools,
        )

        mcp = _make_mcp()
        adapter = _error_adapter("add_sketch_line")
        await register_sketching_tools(mcp, adapter, _make_config())

        fn = await _get_tool(mcp, "add_line")
        result = await fn(AddLineInput(x1=0, y1=0, x2=1, y2=1))
        assert result["status"] == "error"

    @pytest.mark.asyncio
    async def test_add_circle_exception_handler(self):
        """Line 463 — add_circle exception → error dict."""
        from solidworks_mcp.tools.sketching import (
            AddCircleInput,
            register_sketching_tools,
        )

        mcp = _make_mcp()
        adapter = _error_adapter("add_sketch_circle")
        await register_sketching_tools(mcp, adapter, _make_config())

        fn = await _get_tool(mcp, "add_circle")
        result = await fn(AddCircleInput(center_x=0, center_y=0, radius=5))
        assert result["status"] == "error"

    @pytest.mark.asyncio
    async def test_add_rectangle_adapter_error_result(self):
        """Lines 563-566 — add_sketch_rectangle returns error → error dict."""
        from solidworks_mcp.tools.sketching import (
            AddRectangleInput,
            register_sketching_tools,
        )

        mcp = _make_mcp()
        adapter = _error_result_adapter("add_sketch_rectangle", "rect failed")
        await register_sketching_tools(mcp, adapter, _make_config())

        fn = await _get_tool(mcp, "add_rectangle")
        result = await fn(AddRectangleInput(x1=0, y1=0, x2=1, y2=1))
        assert result["status"] == "error"

    @pytest.mark.asyncio
    async def test_add_rectangle_exception_handler(self):
        """Lines 568-570 — add_rectangle exception → error dict."""
        from solidworks_mcp.tools.sketching import (
            AddRectangleInput,
            register_sketching_tools,
        )

        mcp = _make_mcp()
        adapter = _error_adapter("add_sketch_rectangle")
        await register_sketching_tools(mcp, adapter, _make_config())

        fn = await _get_tool(mcp, "add_rectangle")
        result = await fn(AddRectangleInput(x1=0, y1=0, x2=1, y2=1))
        assert result["status"] == "error"

    @pytest.mark.asyncio
    async def test_exit_sketch_adapter_error_result(self):
        """Lines 618-621 — exit_sketch returns error → error dict."""
        from solidworks_mcp.tools.sketching import register_sketching_tools

        mcp = _make_mcp()
        adapter = _error_result_adapter("exit_sketch", "exit failed")
        await register_sketching_tools(mcp, adapter, _make_config())

        fn = await _get_tool(mcp, "exit_sketch")
        result = await fn()
        assert result["status"] == "error"

    @pytest.mark.asyncio
    async def test_exit_sketch_exception_handler(self):
        """Lines 623-625 — exit_sketch exception → error dict."""
        from solidworks_mcp.tools.sketching import register_sketching_tools

        mcp = _make_mcp()
        adapter = _error_adapter("exit_sketch")
        await register_sketching_tools(mcp, adapter, _make_config())

        fn = await _get_tool(mcp, "exit_sketch")
        result = await fn()
        assert result["status"] == "error"


@pytest.mark.asyncio
async def test_add_line_reports_the_id_from_the_legacy_line_wrapper():
    """The mock's ``add_sketch_line`` returns ``{"id": ...}``; the tool must pass it on.

    Reading only ``entity_id`` gave every line a ``None`` id, so the line
    could not be dimensioned or constrained afterwards.
    """
    from solidworks_mcp.tools.sketching import register_sketching_tools

    mcp = _make_mcp()
    adapter = MockSolidWorksAdapter({})
    await adapter.connect()
    await adapter.create_part()
    await register_sketching_tools(mcp, adapter, _make_config())
    await (await _get_tool(mcp, "create_sketch"))({"plane": "Top"})

    result = await (await _get_tool(mcp, "add_line"))(
        {"x1": 0.0, "y1": 0.0, "x2": 100.0, "y2": 0.0}
    )

    assert isinstance(result["line"]["id"], str) and result["line"]["id"]


@pytest.mark.asyncio
async def test_add_sketch_constraint_accepts_plain_arguments():
    """Called with a dict (as a script or test does), the tool must not raise."""
    from solidworks_mcp.tools.sketching import register_sketching_tools

    mcp = _make_mcp()
    adapter = MockSolidWorksAdapter({})
    await adapter.connect()
    await adapter.create_part()
    await register_sketching_tools(mcp, adapter, _make_config())
    await (await _get_tool(mcp, "create_sketch"))({"plane": "Top"})
    add_circle = await _get_tool(mcp, "add_circle")
    first = (await add_circle({"center_x": 0, "center_y": 0, "radius": 2}))["circle"]
    second = (await add_circle({"center_x": 9, "center_y": 0, "radius": 2}))["circle"]

    result = await (await _get_tool(mcp, "add_sketch_constraint"))(
        {"entity1": first["id"], "entity2": second["id"], "relation_type": "equal"}
    )

    assert result["status"] == "success", result
    assert result["constraint"]["type"] == "equal"


@pytest.mark.asyncio
async def test_exit_sketch_gives_the_name_create_sketch_was_asked_for(
    mcp_server, mock_adapter, mock_config
):
    """Named on close; a taken name keeps the tree's name and says why."""
    await register_sketching_tools(mcp_server, mock_adapter, mock_config)
    await mock_adapter.create_part()
    create = await _tool(mcp_server, "create_sketch")
    exit_ = await _tool(mcp_server, "exit_sketch")

    await create(input_data={"plane": "Front", "sketch_name": "Profile"})
    first = await exit_()
    await create(input_data={"plane": "Top", "sketch_name": "Profile"})
    second = await exit_()
    await create(input_data={"plane": "Right"})
    unnamed = await exit_()

    assert first["sketch"] == {"name": "Profile"}
    assert "warning" not in first
    assert second["sketch"] == {"name": "Sketch2"}
    assert "could not be named 'Profile'" in second["warning"]
    assert "sketch" not in unnamed
    assert list(mock_adapter._sketches) == ["Profile", "Sketch2", "Sketch3"]


@pytest.mark.asyncio
async def test_a_sketch_left_open_does_not_pass_its_name_on(
    mcp_server, mock_adapter, mock_config
):
    """A new sketch drops the name an abandoned open sketch was waiting for."""
    await register_sketching_tools(mcp_server, mock_adapter, mock_config)
    await mock_adapter.create_part()
    create = await _tool(mcp_server, "create_sketch")

    await create(input_data={"plane": "Front", "sketch_name": "Profile"})
    await mock_adapter.exit_sketch()  # closed outside the tool: no rename
    await create(input_data={"plane": "Top"})
    closed = await (await _tool(mcp_server, "exit_sketch"))()

    assert "sketch" not in closed
    assert list(mock_adapter._sketches) == ["Sketch1", "Sketch2"]


@pytest.mark.asyncio
async def test_the_hole_tutorial_points_at_the_cut_tool(
    mcp_server, mock_adapter, mock_config
):
    """Its next step is create_cut_extrude, never a negative-depth extrusion."""
    await register_sketching_tools(mcp_server, mock_adapter, mock_config)
    await mock_adapter.create_part()
    tool = await _tool(mcp_server, "sketch_tutorial_simple_hole")

    result = await tool()

    assert "create_cut_extrude" in result["next_step"]
    assert "suggested_extrusion" not in result
    cut = result["suggested_cut"]
    assert cut["sketch_name"] == "Sketch1"
    assert cut["end_condition"] == "ThroughAll"
    assert cut["depth"] > 0


# ---- create_sketch on a face ---------------------------------------------------


@pytest.mark.parametrize(
    "kwargs",
    [
        {"plane": "Top", "face_point": [0, 0, 0]},
        {},
        {"plane": "  "},
        {"face_point": [1, 2]},
    ],
)
def test_create_sketch_input_needs_exactly_one_place(kwargs) -> None:
    """Both, neither, a blank plane or a short point are refused."""
    with pytest.raises(ValueError):
        CreateSketchInput(**kwargs)


def test_create_sketch_input_takes_a_face_point() -> None:
    data = CreateSketchInput(face_point=[5, 10, 5])
    assert data.plane is None
    assert data.face_point == [5, 10, 5]


async def _create_sketch_tool(mcp_server, adapter, config):
    await register_sketching_tools(mcp_server, adapter, config)
    for tool in await mcp_server.list_tools():
        if tool.name == "create_sketch":
            return tool.fn
    raise AssertionError("create_sketch is not registered")


@pytest.mark.asyncio
async def test_create_sketch_on_a_face_of_the_mock_block(mcp_server, mock_config):
    """A point on the block's top face opens a sketch there."""
    from solidworks_mcp.adapters.mock_adapter import MockSolidWorksAdapter

    adapter = MockSolidWorksAdapter({})
    await adapter.connect()
    await adapter.create_part()
    tool = await _create_sketch_tool(mcp_server, adapter, mock_config)

    reply = await tool({"face_point": [5, 5, 10]})

    assert reply["status"] == "success"
    assert reply["sketch"]["face_point"] == [5.0, 5.0, 10.0]
    assert reply["sketch"]["plane"] is None
    assert "the face at [5.0, 5.0, 10.0] mm" in reply["message"]


@pytest.mark.asyncio
async def test_create_sketch_point_in_the_air_is_invalid_input(mcp_server, mock_config):
    """A point off the body fails with invalid_input naming the point."""
    from solidworks_mcp.adapters.mock_adapter import MockSolidWorksAdapter

    adapter = MockSolidWorksAdapter({})
    await adapter.connect()
    await adapter.create_part()
    tool = await _create_sketch_tool(mcp_server, adapter, mock_config)

    reply = await tool({"face_point": [5, 60, 5]})

    assert reply["status"] == "error"
    assert reply["error_type"] == "invalid_input"
    assert "[5.0, 60.0, 5.0]" in reply["message"]
    assert adapter._current_sketch is None


# --- Sketch essentials ------------------------------------------------------


def _essentials_stub(**results: object) -> _SketchAdapterStub:
    """A sketch stub whose new methods answer with ``results`` (success by default)."""
    adapter = _SketchAdapterStub()
    for name in (
        "add_sketch_fillet",
        "add_sketch_chamfer",
        "add_slot",
        "sketch_trim",
        "sketch_extend",
        "set_construction_geometry",
        "add_arc",
        "add_rectangle",
        "add_circle",
    ):
        setattr(
            adapter,
            name,
            AsyncMock(return_value=results.get(name, _ok({"ids": ["X_1"]}))),
        )
    return adapter


@pytest.mark.asyncio
async def test_corners_are_rounded_and_bevelled(mcp_server, mock_config):
    adapter = _essentials_stub()
    await register_sketching_tools(mcp_server, adapter, mock_config)
    fillet = await _tool(mcp_server, "add_sketch_fillet")
    chamfer = await _tool(mcp_server, "add_sketch_chamfer")

    rounded = await fillet(input_data={"corners": [[-60, -40]], "radius": 10})
    bevelled = await chamfer(
        input_data={"corners": [[60, 40]], "distance": 10, "angle": 30}
    )
    both = await chamfer(
        input_data={"corners": [[60, 40]], "distance": 10, "distance2": 5, "angle": 30}
    )
    no_corner = await fillet(input_data={"corners": [[1, 2, 3]], "radius": 1})

    adapter.add_sketch_fillet.assert_awaited_once_with([[-60, -40]], 10)
    adapter.add_sketch_chamfer.assert_awaited_once_with([[60, 40]], 10, None, 30)
    assert rounded["fillet"] == {"ids": ["X_1"], "radius": 10}
    assert bevelled["chamfer"]["angle"] == 30
    assert "Rounded 1 corner(s) to R10 mm" == rounded["message"]
    assert both["error_type"] == "invalid_input"
    assert no_corner["error_type"] == "invalid_input"


@pytest.mark.asyncio
async def test_a_corner_that_isnt_there_is_invalid_input(mcp_server, mock_config):
    adapter = _essentials_stub(
        add_sketch_fillet=AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="No sketch point at corner [0, 0] mm in the open sketch",
        )
    )
    await register_sketching_tools(mcp_server, adapter, mock_config)

    reply = await (await _tool(mcp_server, "add_sketch_fillet"))(
        input_data={"corners": [[0, 0]], "radius": 1}
    )

    assert reply["error_type"] == "invalid_input"
    assert "sketch mm" in reply["hint"]


@pytest.mark.asyncio
async def test_slots_give_their_area(mcp_server, mock_config):
    adapter = _essentials_stub(add_slot=_ok("Slot_1"))
    await register_sketching_tools(mcp_server, adapter, mock_config)
    tool = await _tool(mcp_server, "add_slot")

    straight = await tool(
        input_data={"start": [-40, -15], "end": [-40, 15], "width": 10}
    )
    arc = await tool(
        input_data={
            "kind": "arc",
            "center": [25, 0],
            "start": [45, 0],
            "end": [25, 20],
            "width": 8,
        }
    )
    no_centre = await tool(
        input_data={"kind": "arc", "start": [1, 0], "end": [0, 1], "width": 1}
    )
    same = await tool(input_data={"start": [1, 1], "end": [1, 1], "width": 1})

    assert straight["slot"]["id"] == "Slot_1"
    assert straight["slot"]["area"] == pytest.approx(30 * 10 + math.pi * 25, abs=1e-4)
    assert arc["slot"]["area"] == pytest.approx(
        20 * math.pi / 2 * 8 + math.pi * 16, abs=1e-4
    )
    assert adapter.add_slot.await_args_list[1].args == (
        "arc",
        8,
        [45, 0],
        [25, 20],
        [25, 0],
    )
    assert no_centre["error_type"] == "invalid_input"
    assert same["error_type"] == "invalid_input"


@pytest.mark.asyncio
async def test_trim_and_extend_at_a_point(mcp_server, mock_config):
    counts = {"point": [0, 2], "segments_before": 4, "segments_after": 4}
    adapter = _essentials_stub(sketch_trim=_ok(counts), sketch_extend=_ok(counts))
    await register_sketching_tools(mcp_server, adapter, mock_config)

    trim = await (await _tool(mcp_server, "sketch_trim"))(input_data={"point": [0, 2]})
    extend = await (await _tool(mcp_server, "sketch_extend"))(
        input_data={"point": [-3, -0.5]}
    )

    assert trim["trim"] == counts
    assert extend["extend"] == counts
    adapter.sketch_extend.assert_awaited_once_with([-3, -0.5])


@pytest.mark.asyncio
async def test_construction_geometry_by_id(mcp_server, mock_config):
    adapter = _essentials_stub(
        set_construction_geometry=_ok(
            {"entities": {"Line_1": False}, "construction": False}
        )
    )
    await register_sketching_tools(mcp_server, adapter, mock_config)
    tool = await _tool(mcp_server, "set_construction_geometry")

    reply = await tool(input_data={"entities": ["Line_1"], "construction": False})
    empty = await tool(input_data={"entities": []})

    adapter.set_construction_geometry.assert_awaited_once_with(["Line_1"], False)
    assert reply["message"] == "1 entity(ies) now normal geometry"
    assert empty["error_type"] == "invalid_input"


@pytest.mark.asyncio
async def test_arcs_of_each_kind(mcp_server, mock_config):
    adapter = _essentials_stub(add_arc=_ok("Arc_1"))
    await register_sketching_tools(mcp_server, adapter, mock_config)
    tool = await _tool(mcp_server, "add_arc")
    ends = {"start_x": -20, "start_y": 35, "end_x": -20, "end_y": 25}

    three = await tool(
        input_data={"kind": "three_point", "through_x": -25, "through_y": 30, **ends}
    )
    tangent = await tool(input_data={"kind": "tangent", **ends})
    missing = await tool(input_data={"kind": "three_point", "through_y": 30, **ends})
    no_centre = await tool(input_data=ends)

    assert three["arc"]["through"] == {"x": -25, "y": 30}
    assert three["arc"]["center"] is None
    assert tangent["arc"]["kind"] == "tangent"
    assert adapter.add_arc.await_args_list[0].args == (
        0.0,
        0.0,
        -20,
        35,
        -20,
        25,
        "three_point",
        (-25, 30),
    )
    assert adapter.add_arc.await_args_list[1].args[6:] == ("tangent", None)
    assert missing["error_type"] == "invalid_input"
    assert "through_x" in missing["message"]
    assert no_centre["error_type"] == "invalid_input"


@pytest.mark.asyncio
async def test_a_rectangle_from_its_centre_gives_its_real_corners(
    mcp_server, mock_config
):
    adapter = _essentials_stub(add_rectangle=_ok("Rectangle_1"))
    await register_sketching_tools(mcp_server, adapter, mock_config)

    reply = await (await _tool(mcp_server, "add_rectangle"))(
        input_data={"x1": 0, "y1": 0, "x2": 60, "y2": 40, "from_center": True}
    )

    adapter.add_rectangle.assert_awaited_once_with(0, 0, 60, 40, True)
    assert reply["rectangle"]["corner1"] == {"x": -60, "y": -40}
    assert reply["rectangle"]["corner2"] == {"x": 60, "y": 40}
    assert (reply["rectangle"]["width"], reply["rectangle"]["height"]) == (120, 80)


@pytest.mark.asyncio
async def test_construction_is_honoured_for_circles_and_rectangles(
    mcp_server, mock_config
):
    adapter = _essentials_stub(
        add_rectangle=_ok("Rectangle_1"), add_circle=_ok("Circle_1")
    )
    await register_sketching_tools(mcp_server, adapter, mock_config)

    await (await _tool(mcp_server, "add_rectangle"))(
        input_data={
            "x1": 0,
            "y1": 0,
            "x2": 6,
            "y2": 4,
            "from_center": True,
            "construction": True,
        }
    )
    plain = await (await _tool(mcp_server, "add_circle"))(
        input_data={"center_x": 0, "center_y": 0, "radius": 5}
    )

    adapter.set_construction_geometry.assert_awaited_once_with(["Rectangle_1"], True)
    assert plain["circle"]["construction"] is False


@pytest.mark.asyncio
async def test_a_construction_setting_that_fails_fails_the_drawing(
    mcp_server, mock_config
):
    adapter = _essentials_stub(
        add_rectangle=_ok("Rectangle_1"),
        set_construction_geometry=AdapterResult(
            status=AdapterResultStatus.ERROR, error="Unknown sketch entity 'R'"
        ),
    )
    await register_sketching_tools(mcp_server, adapter, mock_config)

    reply = await (await _tool(mcp_server, "add_rectangle"))(
        input_data={
            "x1": 0,
            "y1": 0,
            "x2": 6,
            "y2": 4,
            "from_center": True,
            "construction": True,
        }
    )

    assert reply["status"] == "error"
    assert "construction geometry" in reply["message"]
