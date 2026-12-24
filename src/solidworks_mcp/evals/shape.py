"""Grade a saved part or assembly against the answer key.

A part is compared by volume, surface area and its principal radii of
gyration (√(principal moment / mass), smallest first). None of them changes
with the orientation the agent built the part in or the material it gave it,
so no alignment is needed (design decision 1).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

#: Default relative tolerance for a part's measured values.
PART_TOLERANCE = 0.01


def gyration_radii_mm(principal_kg_mm2: list[float], mass_kg: float) -> list[float]:
    """The principal radii of gyration, smallest first.

    Args:
        principal_kg_mm2: The three principal moments, kg·mm².
        mass_kg: The mass, kg.

    Returns:
        list[float]: √(moment / mass) for each, in mm, sorted.

    Raises:
        ValueError: The mass isn't positive or a moment is negative.

    Example:
        >>> gyration_radii_mm([4.0, 1.0, 9.0], 1.0)
        [1.0, 2.0, 3.0]
    """
    if mass_kg <= 0:
        raise ValueError(f"mass must be positive, not {mass_kg}")
    if any(m < 0 for m in principal_kg_mm2):
        raise ValueError(f"principal moments can't be negative: {principal_kg_mm2}")
    return sorted(math.sqrt(m / mass_kg) for m in principal_kg_mm2)


def part_signature(mass_properties: dict[str, Any]) -> dict[str, Any]:
    """A part's key entry from ``get_mass_properties``' ``mass_properties``.

    Args:
        mass_properties: The tool reply's ``mass_properties``.

    Returns:
        dict[str, Any]: ``kind``, ``volume_mm3``, ``surface_area_mm2`` and
        ``gyration_mm``.

    Raises:
        ValueError: The reply has no principal moments.
    """
    principal = mass_properties.get("principal_moments_of_inertia")
    if not principal or not principal.get("values"):
        raise ValueError("get_mass_properties gave no principal moments")
    return {
        "kind": "part",
        "volume_mm3": float(mass_properties["volume"]["value"]),
        "surface_area_mm2": float(mass_properties["surface_area"]["value"]),
        "gyration_mm": gyration_radii_mm(
            [float(v) for v in principal["values"]],
            float(mass_properties["mass"]["value"]),
        ),
    }


def assembly_signature(measured: dict[str, Any]) -> dict[str, Any]:
    """An assembly's key entry from ``verify_model``'s ``measured``.

    Args:
        measured: The tool reply's ``measured``.

    Returns:
        dict[str, Any]: ``kind``, ``component_count`` and ``mate_count``.
    """
    return {
        "kind": "assembly",
        "component_count": measured.get("component_count"),
        "mate_count": measured.get("mate_count"),
    }


@dataclass(frozen=True)
class Check:
    """One value of a saved file against the key."""

    name: str
    expected: Any
    measured: Any
    passed: bool


@dataclass
class Grade:
    """A saved file's grade: passed only when every check passed."""

    file: str
    checks: list[Check] = field(default_factory=list)
    reason: str | None = None

    @property
    def passed(self) -> bool:
        """Whether the file was measured and every check passed."""
        return self.reason is None and all(c.passed for c in self.checks)

    def as_dict(self) -> dict[str, Any]:
        """The grade as JSON-ready data."""
        return {
            "file": self.file,
            "passed": self.passed,
            "reason": self.reason,
            "checks": [c.__dict__ for c in self.checks],
        }


def _close(measured: float, expected: float, tolerance: float) -> bool:
    """Whether ``measured`` is within ``tolerance`` (relative) of ``expected``."""
    return abs(measured - expected) <= tolerance * abs(expected)


def grade(
    file: str,
    measured: dict[str, Any],
    key: dict[str, Any],
    tolerance: float = PART_TOLERANCE,
) -> Grade:
    """Compare one measured file with its key entry.

    Args:
        file: The file's name, for the report.
        measured: Its signature (:func:`part_signature` or
            :func:`assembly_signature`).
        key: The answer key's entry for it.
        tolerance: Relative tolerance for a part's values.

    Returns:
        Grade: One check per value; a ``reason`` when the kinds differ.
    """
    result = Grade(file)
    if measured.get("kind") != key["kind"]:
        result.reason = f"expected a {key['kind']}, measured a {measured.get('kind')}"
        return result
    if key["kind"] == "assembly":
        for name in ("component_count", "mate_count"):
            result.checks.append(
                Check(
                    name, key[name], measured.get(name), measured.get(name) == key[name]
                )
            )
        return result
    for name in ("volume_mm3", "surface_area_mm2"):
        value = float(measured[name])
        result.checks.append(
            Check(name, key[name], round(value, 3), _close(value, key[name], tolerance))
        )
    for axis, (got, want) in enumerate(
        zip(measured["gyration_mm"], key["gyration_mm"], strict=True)
    ):
        result.checks.append(
            Check(
                f"gyration_mm[{axis}]",
                want,
                round(got, 4),
                _close(got, want, tolerance),
            )
        )
    return result


def missing(file: str, reason: str) -> Grade:
    """The grade of a file that couldn't be measured.

    Args:
        file: The file's name.
        reason: Why: not saved, wouldn't open, no solid body.

    Returns:
        Grade: A failed grade with the reason.
    """
    return Grade(file, reason=reason)
