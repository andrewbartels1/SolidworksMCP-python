"""Fatigue studies from a solved static study.

Measured live on SOLIDWORKS 2025 (the author's pitfall #90), a 20 x 10 x 100 mm 7075-T6 (SN) bar on rollers,
50 kN axial: 250 MPa uniform in the static study.

* ``CreateNewStudy3(name, 7, 0, err)`` makes a constant-amplitude fatigue
  study. ``ICWFatigueStudyOptions.AddFatigueEventForConstantAmplitude(static,
  scale, 1, err)`` ties an event to the static study's step 1; its ``Cycles``
  and ``LoadingType`` (0 fully reversed, 1 zero based, 2 loading ratio with
  ``LoadingRatio``) are set between ``FatigueEventBeginEdit`` and
  ``FatigueEventEndEdit`` (0) and read back.
* The S-N curve is the material's. Only three library materials have one:
  7075-T6 (SN), Ductile Iron (SN) and Gray Cast Iron (SN). Without one
  ``RunAnalysis`` returns 9 (NoSNCurve); ``ICWSolidBody.GetSolidBodyMaterial``
  throws RPC_E_SERVERFAULT, so a curve cannot be given through the API.
* ``ICWResults.GetMinMaxFatigue(component, err)``: 0 life (cycles), 1 damage
  (percent), 2 load factor, as ``(min_node, min, max_node, max)``. Fully
  reversed 50 000 cycles read a life of 97 287-104 305 (hand 1e5, the curve
  at 250 MPa), damage 47.9-51.4 % (hand 50) and load factor 1.084-1.093
  (hand 271.9 / 250 = 1.088). A life beyond the curve reads its last cycles.
* ``FatigueStrengthReductionFactor`` (Kf) 0.8 read a life of 12 907 (hand
  13 000, the curve at 250 / 0.8 MPa). ``MeanStressCorrectionOption`` reads
  back but the solve ignores it (zero based, Goodman: the same life as none).

Adapted from Anoymoboy's SolidworksMCP-python (MIT), with the author's leave
and with thanks: https://github.com/Anoymoboy/SolidworksMCP-python,
``adapters/solidworks/simulation_fatigue.py``. The comment above each function names the commit it
comes from and the SolidWorks calls it makes. "Live" and "measured" in this
file are the author's runs, on SolidWorks 2025. It has not run here: the
licence we test with refuses Simulation.
"""

from __future__ import annotations

import math
from typing import Any

#: Loading types, with their ``swsFatigueLoadingType_e`` values.
LOADINGS = {"fully_reversed": 0, "zero_based": 1, "ratio": 2}
#: The library materials that have an S-N curve.
SN_MATERIALS = ("7075-T6 (SN)", "Ductile Iron (SN)", "Gray Cast Iron (SN)")
#: ``swsFatigueComponent_e``: life, damage, load factor.
_LIFE, _DAMAGE, _LOAD_FACTOR = 0, 1, 2
#: The static study's step an event uses.
_STEP = 1
#: The most cycles an event may take.
MAX_CYCLES = 1e12
#: ``swsFatigueEventEndEditError_e`` names, without the prefix.
EVENT_ERRORS = {
    1: "ImproperStudy",
    2: "ImproperEvent",
    3: "ImproperStudyNames",
    10: "ImproperNoOfCycles",
    11: "InvalidLoadingtype",
    12: "CannotApplyLoadingRatio",
    21: "AssociatedStudyShouldBeStaticNonlinearOrDynamicModalTimeHistory",
}

# ---- pure helpers ------------------------------------------------------------------


# From Anoymoboy's SolidworksMCP-python: simulation_fatigue.py:_number @ 6eef3d46.
def _number(value: Any, label: str) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
    ):
        raise ValueError(f"{label} must be a number.")
    return float(value)


# From Anoymoboy's SolidworksMCP-python: simulation_fatigue.py:fatigue_request @ 6eef3d46.
def fatigue_request(
    static_study: Any,
    cycles: Any,
    loading: Any = "fully_reversed",
    loading_ratio: Any = None,
    scale: Any = 1.0,
    strength_reduction_factor: Any = None,
) -> dict[str, Any]:
    """The checked fatigue event.

    Raises:
        ValueError: For a missing static study, bad cycles, loading, ratio,
            scale or reduction factor.
    """
    static = str(static_study or "").strip()
    if not static:
        raise ValueError("static_study must name the solved static study to cycle.")
    count = _number(cycles, "cycles")
    if count != int(count) or not 1 <= count <= MAX_CYCLES:
        raise ValueError(f"cycles must be a whole number from 1 to {MAX_CYCLES:g}.")
    kind = str(loading or "").strip().casefold().replace(" ", "_").replace("-", "_")
    if kind not in LOADINGS:
        raise ValueError("loading must be one of: fully_reversed, zero_based, ratio.")
    ratio = None
    if kind == "ratio":
        if loading_ratio is None:
            raise ValueError(
                "loading 'ratio' needs loading_ratio, the minimum over the maximum "
                "stress (from -1 to below 1)."
            )
        ratio = _number(loading_ratio, "loading_ratio")
        if not -1 <= ratio < 1:
            raise ValueError("loading_ratio must be from -1 to below 1.")
    elif loading_ratio is not None:
        raise ValueError("loading_ratio applies to loading 'ratio' only.")
    factor = _number(scale, "scale")
    if factor <= 0:
        raise ValueError("scale must be above 0 (the static results times it).")
    kf = None
    if strength_reduction_factor is not None:
        kf = _number(strength_reduction_factor, "strength_reduction_factor")
        if not 0 < kf <= 1:
            raise ValueError("strength_reduction_factor must be above 0, at most 1.")
    return {
        "static_study": static,
        "cycles": int(count),
        "loading": kind,
        "loading_ratio": ratio,
        "scale": factor,
        "strength_reduction_factor": kf,
    }


# From Anoymoboy's SolidworksMCP-python: simulation_fatigue.py:missing_for_fatigue @ 6eef3d46.
def missing_for_fatigue(events: int) -> list[str]:
    """What a fatigue study still needs before it can run."""
    if events < 1:
        return ["a fatigue event (add_fatigue_event)"]
    return []


# From Anoymoboy's SolidworksMCP-python: simulation_fatigue.py:no_curve_message @ 6eef3d46.
def no_curve_message(name: str) -> str:
    """The run error when the material has no S-N curve."""
    return (
        f"The solve of study {name!r} failed: its material has no S-N curve "
        f"(NoSNCurve). Of the library materials only {', '.join(SN_MATERIALS)} "
        "have one: set one of them on the part (set_material) before creating "
        "the static study."
    )


# From Anoymoboy's SolidworksMCP-python: simulation_fatigue.py:fatigue_payload @ 6eef3d46.
def fatigue_payload(life: Any, damage: Any, load_factor: Any) -> dict[str, Any] | None:
    """The fatigue results from ``GetMinMaxFatigue`` tuples (None: no results)."""
    from .simulation_thermal import minmax

    cycles = minmax(life)
    if cycles is None:
        return None
    return {
        "life_cycles": cycles,
        "damage_percent": minmax(damage),
        "load_factor": minmax(load_factor),
    }


# ---- COM side ---------------------------------------------------------------------


# From Anoymoboy's SolidworksMCP-python: simulation_fatigue.py:event_count @ 6eef3d46.
# SolidWorks calls: FatigueStudyOptions, LoadingEventCount.
def event_count(sess: Any, study: Any) -> int:
    """The fatigue study's events."""
    opts = sess._try(lambda: study.FatigueStudyOptions)
    return int(sess._try(lambda: opts.LoadingEventCount, 0) or 0)


# From Anoymoboy's SolidworksMCP-python: simulation_fatigue.py:read_fatigue_results @ 6eef3d46.
# SolidWorks calls: GetMinMaxFatigue.
def read_fatigue_results(sess: Any, results: Any) -> dict[str, Any]:
    """Life, damage and load factor of a solved fatigue study.

    Raises:
        LookupError: When there are no results.
    """
    from .simulation import _out_int

    if results is None:
        raise LookupError("no results")
    sess.flag(results, "GetMinMaxFatigue")
    raw = [
        sess._try(lambda c=c: results.GetMinMaxFatigue(c, _out_int()))
        for c in (_LIFE, _DAMAGE, _LOAD_FACTOR)
    ]
    payload = fatigue_payload(*raw)
    if payload is None:
        raise LookupError("no results")
    return payload


class SolidWorksSimulationFatigueMixin:
    """Fatigue events on a fatigue study."""

    currentModel: Any
    _sim: Any

    # From Anoymoboy's SolidworksMCP-python: simulation_fatigue.py:add_fatigue_event @ 6eef3d46.
    # SolidWorks calls: Name, FatigueStudyOptions, AddFatigueEventForConstantAmplitude,
    #   FatigueEventBeginEdit, Cycles, LoadingType, LoadingRatio, FatigueEventEndEdit,
    #   FatigueStrengthReductionFactor.
    async def add_fatigue_event(
        self,
        static_study: str,
        cycles: int,
        loading: str = "fully_reversed",
        loading_ratio: float | None = None,
        scale: float = 1.0,
        strength_reduction_factor: float | None = None,
        study: str | None = None,
    ) -> Any:
        """The ``add_fatigue_event`` tool (``tools/simulation.py``)."""
        from .simulation import _code, _invalid, _out_int, study_doc_problem
        from .simulation_modes import study_kind

        try:
            request = fatigue_request(
                static_study,
                cycles,
                loading,
                loading_ratio,
                scale,
                strength_reduction_factor,
            )
        except ValueError as exc:
            return _invalid(str(exc))
        failure = study_doc_problem(self, "add_fatigue_event")
        if failure:
            return failure

        def _add(sess: Any) -> dict[str, Any]:
            target = sess.study(study)
            if study_kind(sess, target) != "fatigue":
                raise ValueError(
                    f"Study {target.Name!r} is not a fatigue study; create one with "
                    "create_study(study_type='fatigue')."
                )
            static = sess.study(request["static_study"])
            if study_kind(sess, static) != "static":
                raise ValueError(
                    f"Study {static.Name!r} is not a static study: a fatigue event "
                    "cycles a solved static study."
                )
            target = sess.study(study)  # fetching the static one left it stale
            opts = sess.flag(
                target.FatigueStudyOptions, "AddFatigueEventForConstantAmplitude"
            )
            err = _out_int()
            event = opts.AddFatigueEventForConstantAmplitude(
                static.Name, request["scale"], _STEP, err
            )
            if event is None or _code(err) not in (0, None):
                raise RuntimeError(
                    f"SOLIDWORKS did not add the fatigue event (error {_code(err)})."
                )
            event = sess.flag(event, "FatigueEventBeginEdit", "FatigueEventEndEdit")
            sess._try(lambda: event.FatigueEventBeginEdit())
            event.Cycles = request["cycles"]
            event.LoadingType = LOADINGS[request["loading"]]
            if request["loading_ratio"] is not None:
                event.LoadingRatio = request["loading_ratio"]
            code = sess._try(lambda: event.FatigueEventEndEdit())
            if code not in (0, None):
                raise RuntimeError(
                    "SOLIDWORKS refused the fatigue event: "
                    f"{EVENT_ERRORS.get(code, 'error')} ({code})."
                )
            got_cycles = sess._try(lambda: int(event.Cycles))
            got_loading = sess._try(lambda: int(event.LoadingType))
            if (got_cycles, got_loading) != (
                request["cycles"],
                LOADINGS[request["loading"]],
            ):
                raise RuntimeError(
                    f"SOLIDWORKS set the event to {got_cycles} cycles, loading "
                    f"{got_loading}, not {request['cycles']} cycles "
                    f"{request['loading']}."
                )
            reply: dict[str, Any] = {
                "study": target.Name,
                "event": str(sess._try(lambda: event.Name) or "Event"),
                "static_study": static.Name,
                "cycles": got_cycles,
                "loading": request["loading"],
                "scale": request["scale"],
            }
            if request["loading_ratio"] is not None:
                reply["loading_ratio"] = sess._try(lambda: float(event.LoadingRatio))
            kf = request["strength_reduction_factor"]
            if kf is not None:
                opts.FatigueStrengthReductionFactor = kf
                read = sess._try(lambda: float(opts.FatigueStrengthReductionFactor))
                if read is None or abs(read - kf) > 1e-9:
                    raise RuntimeError(
                        f"SOLIDWORKS set the strength reduction factor to {read}, "
                        f"not {kf}."
                    )
            reply["strength_reduction_factor"] = sess._try(
                lambda: float(opts.FatigueStrengthReductionFactor)
            )
            reply["events"] = event_count(sess, target)
            return reply

        return self._sim("add_fatigue_event", _add)
