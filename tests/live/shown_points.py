"""Show what each demo step picks, when asked (``live_demo.ps1 -ShowPoints``).

With ``SW_DEMO_SHOW_POINTS`` set, every tool call that takes a face, an edge or
a point on one first marks it on the part with ``set_point_marks`` and pauses,
so a person can check the pick before the tool uses it. The marks stay until
the next pick.
"""

from __future__ import annotations

import os
import time
from collections.abc import Awaitable, Callable
from typing import Any

from solidworks_mcp.adapters.entity_ids import id_kind

Tool = Callable[..., Awaitable[dict[str, Any]]]
_HOLD_SECONDS = 2.0


def picks(arguments: dict[str, Any]) -> dict[str, Any]:
    """The faces, edges and points a tool call names, as ``set_point_marks`` takes them."""
    named = [arguments.get(key) for key in ("face_id", "edge_id", "face")]
    named += [*arguments.get("ids", []), *(arguments.get("edge_names") or [])]
    found = {
        "ids": [n for n in named if isinstance(n, str) and id_kind(n)],
        "points": [
            arguments[key] for key in ("face_point", "edge_point") if arguments.get(key)
        ],
    }
    return {key: values for key, values in found.items() if values}


def showing_picks(tools: dict[str, Tool]) -> dict[str, Tool]:
    """The tools, each marking its picks first when the demo asks for it."""
    if not os.getenv("SW_DEMO_SHOW_POINTS"):
        return tools
    mark = tools["set_point_marks"]

    def shown(tool: Tool) -> Tool:
        async def call(arguments: dict[str, Any] | None = None) -> dict[str, Any]:
            if wanted := picks(arguments or {}):
                reply = await mark(wanted)
                if reply["status"] == "success":  # a refused id is the tool's to tell
                    time.sleep(_HOLD_SECONDS)
            return await (tool() if arguments is None else tool(arguments))

        return call

    return {
        name: tool if name == "set_point_marks" else shown(tool)
        for name, tool in tools.items()
    }
