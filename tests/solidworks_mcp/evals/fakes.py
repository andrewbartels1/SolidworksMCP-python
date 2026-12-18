"""Shared stand-ins for the evals tests: transcript lines and tool replies."""

from __future__ import annotations

import json
from typing import Any

#: A made-up part's key entry (density 1000 kg/m³).
BLOCK_KEY: dict[str, Any] = {
    "kind": "part",
    "volume_mm3": 6000.0,
    "surface_area_mm2": 2200.0,
    "gyration_mm": [6.455, 8.165, 10.408],
}
ASSEMBLY_KEY: dict[str, Any] = {
    "kind": "assembly",
    "component_count": 3,
    "mate_count": 5,
}


def mass_properties(volume: float = 6000.0, scale: float = 1.0) -> dict[str, Any]:
    """``get_mass_properties``' ``mass_properties`` for that part (``scale`` sizes it)."""
    mass = volume * 1e-6
    moments = [mass * (r * scale) ** 2 for r in (10.408, 6.455, 8.165)]
    return {
        "volume": {"value": volume, "units": "mm³"},
        "surface_area": {"value": 2200.0 * scale**2, "units": "mm²"},
        "mass": {"value": mass, "units": "kg"},
        "principal_moments_of_inertia": {"values": moments, "units": "kg·mm²"},
    }


def event(**fields: Any) -> str:
    """One stream-json line."""
    return json.dumps(fields)


def tool_use(call_id: str, name: str, **args: Any) -> str:
    """An assistant message calling one tool."""
    block = {"type": "tool_use", "id": call_id, "name": name, "input": args}
    return event(type="assistant", message={"content": [block]})


def tool_result(call_id: str, content: Any, is_error: bool = False) -> str:
    """A user message carrying one tool's result."""
    block = {
        "type": "tool_result",
        "tool_use_id": call_id,
        "content": content,
        "is_error": is_error,
    }
    return event(type="user", message={"content": [block]})


def reply(status: str, error_type: str | None = None, message: str = "") -> list[Any]:
    """This server's reply as MCP text content."""
    payload = {"status": status, "message": message}
    if error_type:
        payload["error_type"] = error_type
    return [{"type": "text", "text": json.dumps(payload)}]


def session() -> list[str]:
    """A short session: init, five SolidWorks calls (two failing alike), Bash, result."""
    sw = "mcp__solidworks__"
    return [
        "not json",
        event(
            type="system",
            subtype="init",
            model="claude-opus-5-5",
            tools=[f"{sw}create_sketch", f"{sw}verify_model", "Bash"],
        ),  # fmt: skip
        tool_use("1", f"{sw}create_sketch", plane="Plane9"),
        tool_result("1", reply("error", "not_found", "No plane Plane9")),
        tool_use("2", f"{sw}create_sketch", plane="Plane9"),
        tool_result("2", reply("error", "not_found", "No plane Plane9")),
        tool_use("3", f"{sw}verify_model"),
        tool_result("3", reply("success")),
        tool_use("4", f"{sw}made_up_tool"),
        tool_result("4", "Error: no such tool", is_error=True),
        tool_use("5", "Bash", command="dir"),
        tool_result("5", "a.txt"),
        tool_use("6", f"{sw}verify_model"),
        event(type="assistant", message={"content": ["stray", {"type": "text"}]}),
        tool_result("99", "unmatched"),
        event(
            type="result",
            subtype="success",
            is_error=False,
            num_turns=7,
            duration_ms=12500,
            total_cost_usd=0.42,
            result="Done.",
            usage={
                "input_tokens": 10,
                "cache_creation_input_tokens": 20,
                "cache_read_input_tokens": 30,
                "output_tokens": 40,
            },
        ),  # fmt: skip
        "[1, 2]",
    ]
