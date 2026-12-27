"""Frequency and buckling studies.

Measured live on SOLIDWORKS 2025 (the author's pitfall #55):

* ``CreateNewStudy3`` takes the analysis type (``swsAnalysisStudyType_e``):
  1 frequency, 2 buckling.
* The mode count is ``FrequencyStudyOptions.NoOfFrequencies`` (with
  ``Options`` 0, by count) or ``BucklingStudyOptions.BucklingModes``; both read
  back once set. SOLIDWORKS' defaults are 5 and 1.
* A load on a frequency study is used: it pre-stresses the part.

Pure helpers first (no COM, unit-tested directly), then the COM side.

Adapted from Anoymoboy's SolidworksMCP-python (MIT), with the author's leave
and with thanks: https://github.com/Anoymoboy/SolidworksMCP-python,
``adapters/solidworks/simulation_modes.py``. The comment above each function names the commit it
comes from and the SolidWorks calls it makes. "Live" and "measured" in this
file are the author's runs, on SolidWorks 2025. It has not run here: the
licence we test with refuses Simulation.
"""

from __future__ import annotations

import math
from typing import Any

#: ``swsAnalysisStudyType_e`` values of the study types the tools create.
ANALYSIS_TYPE_CODES = {
    "static": 0,
    "frequency": 1,
    "buckling": 2,
    "thermal": 3,
    "fatigue": 7,
}
#: Study types that find modes (and take ``modes``).
MODAL_TYPES = ("frequency", "buckling")
#: SOLIDWORKS' default mode counts.
DEFAULT_MODES = {"frequency": 5, "buckling": 1}
#: The largest ``modes`` the tools accept.
MAX_MODES = 50
#: What a load does to a frequency study (in the load tools' replies).
PRESTRESS_NOTE = (
    "On a frequency study a load pre-stresses the part: compression lowers its "
    "natural frequencies and tension raises them."
)
_FREQUENCY_BY_COUNT = 0  # swsFrequencyStudyOption_e: a number of frequencies


# From Anoymoboy's SolidworksMCP-python: simulation_modes.py:normalize_modes @ 35bd0337.
def normalize_modes(study_type: str, modes: Any) -> int | None:
    """The mode count for a normalized ``study_type``.

    Args:
        study_type: ``static``, ``frequency`` or ``buckling``.
        modes: The requested count, or None for the type's default.

    Returns:
        int | None: The count; None for a static study.

    Raises:
        ValueError: ``modes`` on a static study, or not a whole number from 1
            to ``MAX_MODES``.
    """
    if study_type not in MODAL_TYPES:
        if modes is not None:
            raise ValueError(
                "modes applies to frequency and buckling studies, not to a "
                f"{study_type} study."
            )
        return None
    if modes is None:
        return DEFAULT_MODES[study_type]
    if isinstance(modes, bool) or not isinstance(modes, (int, float)):
        raise ValueError(
            f"modes must be a whole number from 1 to {MAX_MODES} (got {modes!r})."
        )
    if float(modes) != int(modes) or not 1 <= int(modes) <= MAX_MODES:
        raise ValueError(
            f"modes must be a whole number from 1 to {MAX_MODES} (got {modes!r})."
        )
    return int(modes)


# From Anoymoboy's SolidworksMCP-python: simulation_modes.py:check_adaptive @ 35bd0337.
def check_adaptive(study_type: str, adaptive: str) -> None:
    """Refuse an adaptive method on a frequency or buckling study.

    Raises:
        ValueError: When ``adaptive`` is not ``none`` on a modal study.
    """
    if study_type != "static" and adaptive != "none":
        raise ValueError(
            f"adaptive applies to static studies only; a {study_type} study takes "
            "adaptive 'none'."
        )


# From Anoymoboy's SolidworksMCP-python: simulation_modes.py:_rows @ 2ee4465c.
def _rows(raw: Any, width: int) -> list[list[float]]:
    """A flat result tuple cut into rows of ``width`` (a short tail is dropped)."""
    try:
        values = [float(v) for v in raw or ()]
    except (TypeError, ValueError):
        return []
    return [values[i : i + width] for i in range(0, len(values) - width + 1, width)]


# From Anoymoboy's SolidworksMCP-python: simulation_modes.py:frequency_payload @ 2ee4465c.
def frequency_payload(frequencies: Any, participation: Any) -> dict[str, Any]:
    """``modes`` and the cumulative mass participation of a frequency study.

    Args:
        frequencies: ``GetResonantFrequencies``: (mode, rad/s, Hz, period s)
            per mode, flat.
        participation: ``GetMassParticipation``: (mode, x, y, z) per mode,
            flat; None when unreadable.

    Returns:
        dict[str, Any]: ``modes`` (``mode``, ``frequency_hz``,
        ``angular_rad_s``, ``period_s``, ``mass_participation``) and
        ``cumulative_mass_participation``. The units derive from the Hz value,
        so they always agree.
    """
    shares = {int(row[0]): row[1:] for row in _rows(participation, 4)}
    rows = []
    total = [0.0, 0.0, 0.0]
    for mode, _rad, hz, _period in _rows(frequencies, 4):
        share = shares.get(int(mode))
        entry: dict[str, Any] = {
            "mode": int(mode),
            "frequency_hz": round(hz, 4),
            "angular_rad_s": round(2 * math.pi * hz, 4),
            "period_s": round(1 / hz, 8) if hz else None,
            "mass_participation": None,
        }
        if share is not None:
            entry["mass_participation"] = dict(
                zip(("x", "y", "z"), (round(v, 6) for v in share), strict=True)
            )
            total = [t + v for t, v in zip(total, share, strict=True)]
        rows.append(entry)
    cumulative = (
        dict(zip(("x", "y", "z"), (round(v, 6) for v in total), strict=True))
        if shares
        else None
    )
    return {"modes": rows, "cumulative_mass_participation": cumulative}


# From Anoymoboy's SolidworksMCP-python: simulation_modes.py:critical_load_factor @ 2ee4465c.
def critical_load_factor(factors: list[float]) -> float | None:
    """The lowest positive buckling load factor, or None when none is positive."""
    positive = [f for f in factors if f > 0]
    return min(positive) if positive else None


# From Anoymoboy's SolidworksMCP-python: simulation_modes.py:buckling_payload @ 2ee4465c.
def buckling_payload(raw: Any) -> dict[str, Any]:
    """``modes`` and ``critical_load_factor`` of a buckling study.

    Args:
        raw: ``GetBucklingLoadFactors``: (mode, factor) per mode, flat.
    """
    rows = [
        {"mode": int(mode), "load_factor": round(factor, 4)}
        for mode, factor in _rows(raw, 2)
    ]
    return {
        "modes": rows,
        "critical_load_factor": critical_load_factor([r["load_factor"] for r in rows]),
    }


# From Anoymoboy's SolidworksMCP-python: simulation_modes.py:with_prestress_note @ 35bd0337.
def with_prestress_note(data: dict[str, Any], study_type: str) -> dict[str, Any]:
    """``data`` with the pre-stress ``note`` when the study is a frequency study."""
    if study_type != "frequency":
        return data
    return {**data, "note": PRESTRESS_NOTE}


# ---- COM side ---------------------------------------------------------------------

_TYPE_NAMES = {code: name for name, code in ANALYSIS_TYPE_CODES.items()}


# From Anoymoboy's SolidworksMCP-python: simulation_modes.py:study_kind @ 35bd0337.
# SolidWorks calls: AnalysisType.
def study_kind(sess: Any, study: Any) -> str:
    """``static``, ``frequency``, ``buckling`` or ``other`` for an ``ICWStudy``."""
    code = sess._try(lambda: study.AnalysisType, 0)
    try:
        return _TYPE_NAMES.get(int(code), "other")
    except (TypeError, ValueError):
        return "other"


# From Anoymoboy's SolidworksMCP-python: simulation_modes.py:read_mode_results @ 2ee4465c.
# SolidWorks calls: GetResonantFrequencies, GetMassParticipation,
#   GetBucklingLoadFactors.
def read_mode_results(sess: Any, results: Any, study_type: str) -> dict[str, Any]:
    """The frequency or buckling payload of a solved study's ``ICWResults``.

    Raises:
        LookupError: When the study has no results of its type.
    """
    from .simulation import _out_int

    if results is not None:
        sess.flag(
            results,
            "GetResonantFrequencies",
            "GetMassParticipation",
            "GetBucklingLoadFactors",
        )
    if study_type == "frequency":
        raw = sess._try(lambda: results.GetResonantFrequencies(_out_int()))
        payload = frequency_payload(
            raw, sess._try(lambda: results.GetMassParticipation(_out_int()))
        )
    else:
        raw = sess._try(lambda: results.GetBucklingLoadFactors(_out_int()))
        payload = buckling_payload(raw)
    if not payload["modes"]:
        raise LookupError("no results")
    return payload


# From Anoymoboy's SolidworksMCP-python: simulation_modes.py:set_study_modes @ 35bd0337.
# SolidWorks calls: FrequencyStudyOptions, Options, NoOfFrequencies,
#   BucklingStudyOptions, BucklingModes.
def set_study_modes(
    sess: Any, study: Any, study_type: str, modes: int | None
) -> int | None:
    """Set a modal study's mode count and return it as read back.

    Args:
        sess: The ``SimulationSession``.
        study: The ``ICWStudy``.
        study_type: Its normalized type.
        modes: The count to set, or None to leave the study's own.

    Returns:
        int | None: The count read back; None for a static study.
    """
    if study_type == "frequency":
        options = study.FrequencyStudyOptions
        if modes is not None:
            options.Options = _FREQUENCY_BY_COUNT
            options.NoOfFrequencies = modes
    elif study_type == "buckling":
        options = study.BucklingStudyOptions
        if modes is not None:
            options.BucklingModes = modes
    else:
        return None
    return study_modes(sess, study, study_type)


# From Anoymoboy's SolidworksMCP-python: simulation_modes.py:study_modes @ 35bd0337.
# SolidWorks calls: FrequencyStudyOptions, NoOfFrequencies, BucklingStudyOptions,
#   BucklingModes.
def study_modes(sess: Any, study: Any, study_type: str) -> int | None:
    """A modal study's mode count, or None (static, or unreadable)."""
    if study_type == "frequency":
        value = sess._try(lambda: study.FrequencyStudyOptions.NoOfFrequencies)
    elif study_type == "buckling":
        value = sess._try(lambda: study.BucklingStudyOptions.BucklingModes)
    else:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
