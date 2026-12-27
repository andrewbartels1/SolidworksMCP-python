"""The stress and Motion Analysis operations, for each adapter layer.

``solidworks/simulation*.py`` and ``solidworks/motion_analysis.py`` hold the
signatures and the SolidWorks calls. The layers around them only pass a call on,
so each is one line per operation here.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from .base import AdapterResult, AdapterResultStatus, SolidWorksAdapter

_Call = Callable[..., Awaitable[AdapterResult[Any]]]

#: Every operation, as the tools name them.
STUDY_OPERATIONS = (
    "create_study",
    "list_studies",
    "list_study_setup",
    "delete_study_item",
    "set_study_material",
    "set_study_beams",
    "add_fixture",
    "add_load",
    "add_remote_load",
    "add_gravity",
    "add_contact_set",
    "add_bolt_connector",
    "add_pin_connector",
    "add_mesh_control",
    "create_study_mesh",
    "run_study",
    "get_study_results",
    "measure_study_points",
    "add_thermal_load",
    "set_thermal_transient",
    "add_fatigue_event",
    "create_solid_copy",
    "add_motion_spring",
    "add_motion_force",
    "add_motion_torque",
    "add_motion_damper",
)


def _not_implemented(name: str) -> _Call:
    async def call(self: Any, **_kwargs: Any) -> AdapterResult[Any]:
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error=f"{name} is not implemented by this adapter",
        )

    return call


def _through_breaker(name: str) -> _Call:
    async def call(self: Any, **kwargs: Any) -> AdapterResult[Any]:
        result: AdapterResult[Any] = await self._execute_with_circuit_breaker(
            name,
            lambda: getattr(self.adapter, name)(**kwargs),
            input_dict=dict(kwargs),
        )
        return result

    return call


def _through_pool(name: str) -> _Call:
    async def call(self: Any, **kwargs: Any) -> AdapterResult[Any]:
        result: AdapterResult[Any] = await self._execute_with_pool(
            name, lambda adapter: getattr(adapter, name)(**kwargs)
        )
        return result

    return call


def add_study_operations(layer: type, through: Callable[[str], _Call]) -> None:
    """Give an adapter layer every study operation.

    Args:
        layer: The layer's class.
        through: Makes the method that passes one operation on.
    """
    for name in STUDY_OPERATIONS:
        method = through(name)
        setattr(layer, name, method)


class CircuitBreakerStudiesMixin:
    """The study operations, through the circuit breaker."""


class PoolStudiesMixin:
    """The study operations, using the pool."""


#: The base adapter answers for an adapter without them, as for every operation.
add_study_operations(SolidWorksAdapter, _not_implemented)
add_study_operations(CircuitBreakerStudiesMixin, _through_breaker)
add_study_operations(PoolStudiesMixin, _through_pool)
