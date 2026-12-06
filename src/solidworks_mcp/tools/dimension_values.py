"""What a dimension's ``value`` takes: a number, or an equation such as ``=Width``."""

from __future__ import annotations

from typing import Annotated

from pydantic import StringConstraints

#: As typed into a dimension in SolidWorks. A number sent as text stays a number.
DimensionValue = float | Annotated[str, StringConstraints(pattern=r"^\s*=\s*[^\s=]")]
