"""Checks the tool boundary awaits before a tool runs.

``tool_boundary`` awaits :func:`run` with the tool's name after the input
is validated and before the tool runs. A check that raises fails the call
through the boundary, with the usual error payload. The server adds one to
connect to SolidWorks on demand (#313). Spec: server/connect-on-demand.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

Check = Callable[[str], Awaitable[None]]

#: Awaited in the order added.
_checks: list[Check] = []


def add(check: Check) -> None:
    """Await ``check`` before every tool from now on."""
    _checks.append(check)


def remove(check: Check) -> None:
    """Stop awaiting ``check``; one never added is ignored."""
    if check in _checks:
        _checks.remove(check)


async def run(tool_name: str) -> None:
    """Await every check for a tool about to run.

    Args:
        tool_name: The tool's name.
    """
    for check in list(_checks):
        await check(tool_name)
