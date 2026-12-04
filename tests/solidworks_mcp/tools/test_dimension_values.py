"""What a dimension's ``value`` takes."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import TypeAdapter, ValidationError

from solidworks_mcp.tools.dimension_values import DimensionValue

VALUE: TypeAdapter[Any] = TypeAdapter(DimensionValue)


@pytest.mark.parametrize(
    ("given", "taken"),
    [(25, 25.0), ("25", 25.0), ("=Width", "=Width"), (" = Width / 2", " = Width / 2")],
)
def test_a_number_or_an_equation(given: Any, taken: Any) -> None:
    assert VALUE.validate_python(given) == taken


@pytest.mark.parametrize("given", ["Width", "=", "== 2", ""])
def test_anything_else_is_refused(given: str) -> None:
    with pytest.raises(ValidationError):
        VALUE.validate_python(given)
