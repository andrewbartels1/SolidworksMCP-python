"""Transient thermal studies.

Measured live on SOLIDWORKS 2025
(the author's pitfall #89), a 20 x 10 x 100 mm Plain Carbon Steel bar, convection 25 W/m^2.K to
20 degC on all six faces:

* ``ICWThermalStudyOptions.SolutionType`` 0 is transient (1 steady state, the
  default); ``TotalTime`` and ``TimeIncrement`` in seconds read back.
* ``AddTemperature`` on the solid body, then ``TemperatureType`` 0
  (``swsTemperatureTypeInital``) and ``TemperatureValue`` inside the edit
  pair makes it the starting temperature. Left at 1 (fixed) on a body the
  solve fails (``RunAnalysis`` 3).
* ``GetMaximumAvailableSteps`` gives the steps (20 for 1000 s in 50 s);
  ``GetMinMaxThermal`` reads steps 1 to 20. ``GetTimeOrFrequencyAtEachStep2``
  errors (4) on a thermal study: a step's time is step x increment.
* From 100 degC, step 20 read 28.74-28.91 degC: the backward-Euler lumped
  cool-down 20 + 80 / (1 + 50/429)^20 = 28.8 (tau = rho c V / (h A) = 429 s).

Adapted from Anoymoboy's SolidworksMCP-python (MIT), with the author's leave
and with thanks: https://github.com/Anoymoboy/SolidworksMCP-python,
``adapters/solidworks/simulation_transient.py``. The comment above each function names the commit it
comes from and the SolidWorks calls it makes. "Live" and "measured" in this
file are the author's runs, on SolidWorks 2025. It has not run here: the
licence we test with refuses Simulation.
"""

from __future__ import annotations

import math
from typing import Any

#: ``swsThermalSolutionType_e``.
TRANSIENT, STEADY = 0, 1
#: ``swsTemperatureType_e``: the starting temperature, a fixed one.
INITIAL, FIXED = 0, 1
#: The most time steps a study may take.
MAX_STEPS = 1000

# ---- pure helpers ------------------------------------------------------------------


# From Anoymoboy's SolidworksMCP-python: simulation_transient.py:_positive @ 3685e86f.
def _positive(value: Any, label: str) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value <= 0
    ):
        raise ValueError(f"{label} must be a number of seconds above 0.")
    return float(value)


# From Anoymoboy's SolidworksMCP-python: simulation_transient.py:transient_request @ 3685e86f.
def transient_request(
    total_time_s: Any, time_step_s: Any, initial_temperature_c: Any
) -> dict[str, Any]:
    """The checked times and starting temperature.

    Raises:
        ValueError: For a bad time, too many steps or a bad temperature.
    """
    from .simulation_thermal import _KELVIN_OFFSET, _number

    total = _positive(total_time_s, "total_time_s")
    step = _positive(time_step_s, "time_step_s")
    if total < step * (1 - 1e-9):
        raise ValueError("total_time_s must be at least time_step_s.")
    steps = round(total / step)
    if steps > MAX_STEPS:
        raise ValueError(
            f"total_time_s / time_step_s is {steps} steps; at most {MAX_STEPS} "
            "(take a longer time step)."
        )
    initial = _number(initial_temperature_c, "initial_temperature_c")
    if initial < -_KELVIN_OFFSET:
        raise ValueError(
            "initial_temperature_c must be a temperature above absolute zero (degC)."
        )
    return {
        "total_time_s": total,
        "time_step_s": step,
        "steps": max(1, steps),
        "initial_temperature_c": initial,
    }


# From Anoymoboy's SolidworksMCP-python: simulation_transient.py:history_row @ 3685e86f.
def history_row(step: int, increment: float, got: dict[str, Any]) -> dict[str, Any]:
    """One step of a transient history from its ``minmax`` temperatures."""
    return {
        "step": step,
        "time_s": round(step * increment, 6),
        "min_c": got["min"],
        "max_c": got["max"],
    }


# ---- COM side ---------------------------------------------------------------------


# From Anoymoboy's SolidworksMCP-python: simulation_transient.py:transient_times @ 3685e86f.
# SolidWorks calls: ThermalStudyOptions, SolutionType, TotalTime, TimeIncrement.
def transient_times(sess: Any, study: Any) -> tuple[float, float] | None:
    """``(total_time_s, time_step_s)`` of a transient thermal study, else None."""
    opts = sess._try(lambda: study.ThermalStudyOptions)
    if opts is None or sess._try(lambda: int(opts.SolutionType)) != TRANSIENT:
        return None
    total = sess._try(lambda: float(opts.TotalTime))
    step = sess._try(lambda: float(opts.TimeIncrement))
    if not total or not step:
        return None
    return total, step


# From Anoymoboy's SolidworksMCP-python: simulation_transient.py:initial_temperature_load @ 3685e86f.
# SolidWorks calls: LoadsAndRestraintsManager, Count, GetLoadsAndRestraints,
#   TemperatureValue, TemperatureType.
def initial_temperature_load(sess: Any, study: Any) -> Any:
    """The study's starting-temperature load, or None."""
    from .simulation import _out_int

    lbc = sess.flag(study.LoadsAndRestraintsManager, "GetLoadsAndRestraints")
    for i in range(int(sess._try(lambda: lbc.Count, 0) or 0)):
        item = sess._try(lambda i=i: lbc.GetLoadsAndRestraints(i, _out_int()))
        if (
            item is not None
            and sess._try(lambda it=item: it.TemperatureValue) is not None
            and sess._try(lambda it=item: int(it.TemperatureType)) == INITIAL
        ):
            return item
    return None


# From Anoymoboy's SolidworksMCP-python: simulation_transient.py:solid_bodies @ 3685e86f.
# SolidWorks calls: GetBodies2.
def solid_bodies(adapter: Any) -> list[Any]:
    """The part's solid bodies."""
    from .com_utils import flag
    from .io import _sw_type_info

    part = _sw_type_info.flagged(adapter.currentModel, "IPartDoc")
    flag(adapter, part, "GetBodies2")
    return list(adapter._attempt(lambda: part.GetBodies2(0, False)) or ())


class SolidWorksSimulationTransientMixin:
    """Transient thermal studies."""

    currentModel: Any
    _sim: Any

    # From Anoymoboy's SolidworksMCP-python: simulation_transient.py:set_thermal_transient @ 3685e86f.
    # SolidWorks calls: Name, ThermalStudyOptions, SolutionType, TotalTime,
    #   TimeIncrement, LoadsAndRestraintsManager, AddTemperature, TemperatureBeginEdit,
    #   Unit, TemperatureType, TemperatureValue, TemperatureEndEdit.
    async def set_thermal_transient(
        self,
        total_time_s: float,
        time_step_s: float,
        initial_temperature_c: float,
        study: str | None = None,
    ) -> Any:
        """The ``set_thermal_transient`` tool (``tools/simulation.py``)."""
        from .io import _doc_type
        from .simulation import (
            _code,
            _invalid,
            _out_int,
            _variant,
            study_doc_problem,
        )
        from .simulation_modes import study_kind
        from .simulation_thermal import _CELSIUS

        try:
            request = transient_request(
                total_time_s, time_step_s, initial_temperature_c
            )
        except ValueError as exc:
            return _invalid(str(exc))
        failure = study_doc_problem(self, "set_thermal_transient")
        if failure:
            return failure
        if _doc_type(self) not in (None, 1):
            return _invalid("set_thermal_transient works on a part.")

        def _set(sess: Any) -> dict[str, Any]:
            target = sess.study(study)
            if study_kind(sess, target) != "thermal":
                raise ValueError(
                    f"Study {target.Name!r} is not a thermal study; create one with "
                    "create_study(study_type='thermal')."
                )
            opts = target.ThermalStudyOptions
            opts.SolutionType = TRANSIENT
            opts.TotalTime = request["total_time_s"]
            opts.TimeIncrement = request["time_step_s"]
            times = transient_times(sess, target)
            if times is None or any(
                abs(got - want) > 1e-6 * want
                for got, want in zip(
                    times,
                    (request["total_time_s"], request["time_step_s"]),
                    strict=True,
                )
            ):
                raise RuntimeError(
                    f"SOLIDWORKS did not make study {target.Name!r} transient "
                    f"(read back {times})."
                )
            load = initial_temperature_load(sess, target)
            if load is None:
                bodies = solid_bodies(self)
                if not bodies:
                    raise ValueError("The part has no solid body to start warm.")
                lbc = sess.flag(target.LoadsAndRestraintsManager, "AddTemperature")
                err = _out_int()
                load = lbc.AddTemperature(_variant("entities", bodies), err)
                if load is None or _code(err) not in (0, None):
                    raise RuntimeError(
                        "SOLIDWORKS did not add the starting temperature "
                        f"(error {_code(err)})."
                    )
            load = sess.flag(load, "TemperatureBeginEdit", "TemperatureEndEdit")
            sess._try(lambda: load.TemperatureBeginEdit())
            load.Unit = _CELSIUS
            load.TemperatureType = INITIAL
            load.TemperatureValue = request["initial_temperature_c"]
            code = sess._try(lambda: load.TemperatureEndEdit())
            if code not in (0, None):
                raise RuntimeError(
                    f"SOLIDWORKS did not set the starting temperature (error {code})."
                )
            read = sess._try(lambda: float(load.TemperatureValue))
            kind = sess._try(lambda: int(load.TemperatureType))
            want = request["initial_temperature_c"]
            if (
                kind != INITIAL
                or read is None
                or abs(read - want) > 1e-6 * max(1.0, abs(want))
            ):
                raise RuntimeError(
                    f"SOLIDWORKS set the starting temperature to {read} (type "
                    f"{kind}), not {want} degC."
                )
            return {
                "study": target.Name,
                "solution": "transient",
                "total_time_s": times[0],
                "time_step_s": times[1],
                "steps": request["steps"],
                "initial_temperature_c": read,
            }

        return self._sim("set_thermal_transient", _set)
