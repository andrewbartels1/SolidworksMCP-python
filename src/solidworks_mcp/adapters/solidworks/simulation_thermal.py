"""Steady-state thermal studies.

Measured live on SOLIDWORKS 2025 (the author's pitfall #83), a 20 x 10 x 100 mm Plain Carbon Steel bar:

* ``CreateNewStudy3(name, 3, 0, err)`` makes a thermal study; its
  ``ThermalStudyOptions.SolutionType`` is 1 (steady state) by default.
* ``ICWLoadsAndRestraintsManager.AddTemperature / AddHeatPower /
  AddHeatFlux / AddConvection(faces, err)`` return the load; its value is
  set between ``<Kind>BeginEdit()`` and ``<Kind>EndEdit()``: temperature
  ``Unit`` 2 (Celsius) and ``TemperatureValue``; ``HPValue`` in W;
  ``HFValue`` in W/m^2; ``ConvectionCoefficient`` in W/m^2.K and
  ``BulkAmbientTemperature`` in kelvin.
* ``ICWResults.GetMinMaxThermal(component, 1, null, 2, err)`` reads step 1
  (step 0 is error 2): ``(min_node, min, max_node, max)``. 0 degC at one end
  and 10 W into the other read 116.279 degC (hand P L / (k A) = 116.28 with
  k = 43 W/m.K); 100 degC and convection 25 W/m^2.K at 20 degC read
  95.604 degC (hand 95.6); heat flux 50 000 and 1 890.1 W/m^2.

Adapted from Anoymoboy's SolidworksMCP-python (MIT), with the author's leave
and with thanks: https://github.com/Anoymoboy/SolidworksMCP-python,
``adapters/solidworks/simulation_thermal.py``. The comment above each function names the commit it
comes from and the SolidWorks calls it makes. "Live" and "measured" in this
file are the author's runs, on SolidWorks 2025. It has not run here: the
licence we test with refuses Simulation.
"""

from __future__ import annotations

import math
from typing import Any

#: The thermal loads, with the ``ICWLoadsAndRestraintsManager`` method, the
#: edit pair's stem and what the value is.
THERMAL_LOADS = {
    "temperature": ("AddTemperature", "Temperature", "degC"),
    "heat_power": ("AddHeatPower", "HeatPower", "W"),
    "heat_flux": ("AddHeatFlux", "HeatFlux", "W/m^2"),
    "convection": ("AddConvection", "Convection", "W/m^2.K"),
}
#: The loads that tie a steady-state solution to a temperature.
BOUNDARIES = ("temperature", "convection")
#: ``swsTemperatureUnit_e`` Celsius.
_CELSIUS = 2
#: ``swsThermalComponent_e``.
_TEMP, _HFLUXN = 0, 8
#: Steady-state results are step 1.
_STEP = 1
_KELVIN_OFFSET = 273.15

# ---- pure helpers ------------------------------------------------------------------


# From Anoymoboy's SolidworksMCP-python: simulation_thermal.py:_number @ 7f7af951.
def _number(value: Any, label: str) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
    ):
        raise ValueError(f"{label} must be a number.")
    return float(value)


# From Anoymoboy's SolidworksMCP-python: simulation_thermal.py:thermal_request @ 7f7af951.
def thermal_request(
    load_type: Any, value: Any, ambient_c: Any = None
) -> dict[str, Any]:
    """The checked thermal load.

    Raises:
        ValueError: For an unknown type, a bad value, or ambient on the wrong load.
    """
    kind = str(load_type or "").strip().casefold().replace(" ", "_")
    if kind not in THERMAL_LOADS:
        raise ValueError(
            "load_type must be one of: temperature, heat_power, heat_flux, convection."
        )
    number = _number(value, "value")
    if kind == "temperature" and number < -_KELVIN_OFFSET:
        raise ValueError("value must be a temperature above absolute zero (degC).")
    if kind == "convection" and number <= 0:
        raise ValueError("value must be a convection coefficient above 0 (W/m^2.K).")
    if kind == "convection":
        if ambient_c is None:
            raise ValueError(
                "convection needs ambient_c, the surrounding temperature (degC)."
            )
        ambient = _number(ambient_c, "ambient_c")
        if ambient < -_KELVIN_OFFSET:
            raise ValueError("ambient_c must be above absolute zero (degC).")
    elif ambient_c is not None:
        raise ValueError("ambient_c applies to convection only.")
    else:
        ambient = None
    return {"load_type": kind, "value": number, "ambient_c": ambient}


# From Anoymoboy's SolidworksMCP-python: simulation_thermal.py:missing_for_thermal @ 3685e86f.
def missing_for_thermal(
    material: str | None, kinds: list[str], transient: bool = False
) -> list[str]:
    """What a thermal study still needs before it can run.

    A transient study needs a starting temperature instead of a boundary:
    heat into an insulated part is a valid transient.
    """
    missing = []
    if not material:
        missing.append("a material (set_study_material)")
    if transient:
        if "initial_temperature" not in kinds:
            missing.append(
                "a starting temperature (set_thermal_transient with "
                "initial_temperature_c)"
            )
    elif not any(k in BOUNDARIES for k in kinds):
        missing.append(
            "a temperature or convection (add_thermal_load): without one the "
            "temperatures have nothing to settle to"
        )
    return missing


# From Anoymoboy's SolidworksMCP-python: simulation_thermal.py:minmax @ 7f7af951.
def minmax(raw: Any) -> dict[str, Any] | None:
    """``{min, min_node, max, max_node}`` from ``(min_node, min, max_node, max)``."""
    if not raw or len(list(raw)) < 4:
        return None
    min_node, low, max_node, high = list(raw)[:4]
    return {
        "min": round(float(low), 4),
        "min_node": int(min_node),
        "max": round(float(high), 4),
        "max_node": int(max_node),
    }


# ---- COM side ---------------------------------------------------------------------


# From Anoymoboy's SolidworksMCP-python: simulation_thermal.py:classify @ 7f7af951.
# SolidWorks calls: TemperatureValue, TemperatureType.
def classify(sess: Any, item: Any) -> str | None:
    """Which thermal load an ``ICWLoadsAndRestraints`` item is (None: not thermal)."""
    from .simulation_transient import INITIAL

    if sess._try(lambda: item.TemperatureValue) is not None and (
        sess._try(lambda: int(item.TemperatureType)) == INITIAL
    ):
        return "initial_temperature"
    for prop, kind in (
        ("TemperatureValue", "temperature"),
        ("ConvectionCoefficient", "convection"),
        ("HPValue", "heat_power"),
        ("HFValue", "heat_flux"),
    ):
        if sess._try(lambda p=prop: getattr(item, p)) is not None:
            return kind
    return None


# From Anoymoboy's SolidworksMCP-python: simulation_thermal.py:thermal_kinds @ 7f7af951.
# SolidWorks calls: LoadsAndRestraintsManager, Count, GetLoadsAndRestraints.
def thermal_kinds(sess: Any, study: Any) -> list[str]:
    """The thermal loads on a study, by kind."""
    from .simulation import _out_int

    lbc = sess.flag(study.LoadsAndRestraintsManager, "GetLoadsAndRestraints")
    kinds = []
    for i in range(int(sess._try(lambda: lbc.Count, 0) or 0)):
        item = sess._try(lambda i=i: lbc.GetLoadsAndRestraints(i, _out_int()))
        kind = None if item is None else classify(sess, item)
        if kind is not None:
            kinds.append(kind)
    return kinds


# From Anoymoboy's SolidworksMCP-python: simulation_thermal.py:read_thermal_results @ 3685e86f.
# SolidWorks calls: GetMinMaxThermal, GetMaximumAvailableSteps.
def read_thermal_results(
    sess: Any, results: Any, transient: tuple[float, float] | None = None
) -> dict[str, Any]:
    """Temperatures (degC) and normal heat flux (W/m^2) of a solved thermal study.

    A transient study (``transient`` is its total time and time step) gives
    its last step, the ``solution``, and ``history``: each step's time and
    minimum and maximum temperature.

    Raises:
        LookupError: When there are no results.
    """
    from .simulation import _out_int, _variant
    from .simulation_transient import history_row

    if results is None:
        raise LookupError("no results")
    sess.flag(results, "GetMinMaxThermal", "GetMaximumAvailableSteps")
    null = _variant("dispatch", None)

    def temperatures(step: int) -> dict[str, Any] | None:
        return minmax(
            sess._try(
                lambda: results.GetMinMaxThermal(
                    _TEMP, step, null, _CELSIUS, _out_int()
                )
            )
        )

    last, history = _STEP, None
    if transient is not None:
        last = int(sess._try(lambda: results.GetMaximumAvailableSteps(), 0) or 0)
        history = []
        for step in range(1, last + 1):
            got = temperatures(step)
            if got is not None:
                history.append(history_row(step, transient[1], got))
    temperature = temperatures(last) if last >= 1 else None
    if temperature is None:
        raise LookupError("no results")
    flux = minmax(
        sess._try(lambda: results.GetMinMaxThermal(_HFLUXN, last, null, 0, _out_int()))
    )
    payload: dict[str, Any] = {"temperature_c": temperature, "heat_flux_w_m2": flux}
    if history is not None:
        payload = {
            "solution": "transient",
            "time_s": round(last * transient[1], 6),  # type: ignore[index]
            **payload,
            "history": history,
        }
    return payload


class SolidWorksSimulationThermalMixin:
    """Thermal loads on a thermal study."""

    currentModel: Any
    _sim: Any

    # From Anoymoboy's SolidworksMCP-python: simulation_thermal.py:add_thermal_load @ 7f7af951.
    # SolidWorks calls: Name, LoadsAndRestraintsManager, Unit, TemperatureValue,
    #   HPValue, HFValue, ConvectionCoefficient, BulkAmbientTemperature.
    async def add_thermal_load(
        self,
        faces: list[Any],
        load_type: str,
        value: float,
        ambient_c: float | None = None,
        study: str | None = None,
    ) -> Any:
        """The ``add_thermal_load`` tool (``tools/simulation.py``)."""
        from .simulation import (
            _code,
            _invalid,
            _out_int,
            _read_name,
            _variant,
            study_doc_problem,
            validate_faces,
        )
        from .simulation_modes import study_kind

        try:
            items = validate_faces(faces)
            request = thermal_request(load_type, value, ambient_c)
        except ValueError as exc:
            return _invalid(str(exc))
        failure = study_doc_problem(self, "add_thermal_load")
        if failure:
            return failure

        def _add(sess: Any) -> dict[str, Any]:
            target = sess.study(study)
            if study_kind(sess, target) != "thermal":
                raise ValueError(
                    f"Study {target.Name!r} is not a thermal study; create one with "
                    "create_study(study_type='thermal')."
                )
            handles, summaries = sess.resolve_faces(items)
            kind = request["load_type"]
            method, stem, unit = THERMAL_LOADS[kind]
            lbc = sess.flag(target.LoadsAndRestraintsManager, method)
            err = _out_int()
            load = getattr(lbc, method)(_variant("entities", handles), err)
            if load is None or _code(err) not in (0, None):
                raise RuntimeError(
                    f"SOLIDWORKS did not add the {kind.replace('_', ' ')} (error {_code(err)})."
                )
            load = sess.flag(load, f"{stem}BeginEdit", f"{stem}EndEdit")
            sess._try(lambda: getattr(load, f"{stem}BeginEdit")())
            if kind == "temperature":
                load.Unit = _CELSIUS
                load.TemperatureValue = request["value"]
            elif kind == "heat_power":
                load.HPValue = request["value"]
            elif kind == "heat_flux":
                load.HFValue = request["value"]
            else:
                load.ConvectionCoefficient = request["value"]
                load.BulkAmbientTemperature = request["ambient_c"] + _KELVIN_OFFSET
            code = sess._try(lambda: getattr(load, f"{stem}EndEdit")())
            if code not in (0, None):
                raise RuntimeError(
                    f"SOLIDWORKS did not set the {kind.replace('_', ' ')} (error {code})."
                )
            prop = {
                "temperature": "TemperatureValue",
                "heat_power": "HPValue",
                "heat_flux": "HFValue",
                "convection": "ConvectionCoefficient",
            }[kind]
            read = sess._try(lambda: float(getattr(load, prop)))
            if read is None or abs(read - request["value"]) > 1e-6 * max(
                1.0, abs(request["value"])
            ):
                raise RuntimeError(
                    f"SOLIDWORKS set the {kind.replace('_', ' ')} to {read}, not "
                    f"{request['value']} {unit}."
                )
            reply: dict[str, Any] = {
                "study": target.Name,
                "name": _read_name(
                    sess, load, f"{stem}-{len(thermal_kinds(sess, target))}"
                ),
                "load_type": kind,
                "value": read,
                "unit": unit,
                "faces": summaries,
            }
            if kind == "convection":
                bulk = sess._try(lambda: float(load.BulkAmbientTemperature))
                reply["ambient_c"] = (
                    None if bulk is None else round(bulk - _KELVIN_OFFSET, 4)
                )
            reply["thermal_loads"] = thermal_kinds(sess, target)
            return reply

        return self._sim("add_thermal_load", _add)
