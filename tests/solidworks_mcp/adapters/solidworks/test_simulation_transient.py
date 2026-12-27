"""Transient thermal studies (``simulation_transient``), pure and over fake COM.

The fakes follow the 2026-12-06 probe (the author's pitfall #89): the study's
``ThermalStudyOptions`` take ``SolutionType`` 0, ``TotalTime`` and
``TimeIncrement``; a temperature on the body with ``TemperatureType`` 0 is the
starting temperature; results are read step by step up to
``GetMaximumAvailableSteps``.

From Anoymoboy's SolidworksMCP-python (MIT), with thanks:
https://github.com/Anoymoboy/SolidworksMCP-python,
``tests/solidworks_mcp/adapters/solidworks/test_simulation_transient.py`` @ 1671cee5.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from solidworks_mcp.adapters.solidworks import io as sw_io
from solidworks_mcp.adapters.solidworks import simulation as sim
from solidworks_mcp.adapters.solidworks import simulation_thermal as th
from solidworks_mcp.adapters.solidworks import simulation_transient as tr
from tests.solidworks_mcp.adapters.solidworks import test_simulation_com as com
from tests.solidworks_mcp.adapters.solidworks import test_simulation_thermal as tht
from tests.solidworks_mcp.adapters.solidworks.test_simulation_com import (  # noqa: F401
    _plain,
)

# ---- pure helpers ------------------------------------------------------------------


def test_transient_request() -> None:
    assert tr.transient_request(1000, 50, 100) == {
        "total_time_s": 1000.0,
        "time_step_s": 50.0,
        "steps": 20,
        "initial_temperature_c": 100.0,
    }
    assert tr.transient_request(0.5, 0.5, -10)["steps"] == 1
    for args, message in (
        ((0, 1, 20), "total_time_s must be a number of seconds above 0"),
        ((10, True, 20), "time_step_s must be a number of seconds above 0"),
        ((10, float("inf"), 20), "time_step_s must be"),
        ((1, 2, 20), "total_time_s must be at least time_step_s"),
        ((2000, 1, 20), "is 2000 steps; at most 1000"),
        ((10, 1, "hot"), "initial_temperature_c must be a number"),
        ((10, 1, -300), "initial_temperature_c must be a temperature above"),
    ):
        with pytest.raises(ValueError, match=message):
            tr.transient_request(*args)


def test_history_row_and_missing() -> None:
    assert tr.history_row(3, 50.0, {"min": 76.8, "max": 77.9}) == {
        "step": 3,
        "time_s": 150.0,
        "min_c": 76.8,
        "max_c": 77.9,
    }
    assert th.missing_for_thermal("Steel", ["initial_temperature"], True) == []
    assert th.missing_for_thermal("Steel", ["heat_power"], True) == [
        "a starting temperature (set_thermal_transient with initial_temperature_c)"
    ]


# ---- fake COM ----------------------------------------------------------------------


class _ThermalOptions:
    def __init__(self, stuck: bool = False) -> None:
        object.__setattr__(self, "stuck", stuck)
        object.__setattr__(self, "SolutionType", tr.STEADY)
        object.__setattr__(self, "TotalTime", 1.0)
        object.__setattr__(self, "TimeIncrement", 0.1)

    def __setattr__(self, name: str, value: Any) -> None:
        if not self.stuck:
            object.__setattr__(self, name, value)


class _Model(com._Model):
    def __init__(self, bodies: int = 1, doc_type: int = 1) -> None:
        super().__init__(doc_type)
        self.bodies = [SimpleNamespace(name=f"body{i}") for i in range(bodies)]

    def GetBodies2(self, kind: int, visible: bool) -> list[Any]:  # noqa: N802
        return self.bodies


class _Adapter(
    com._Adapter,
    th.SolidWorksSimulationThermalMixin,
    tr.SolidWorksSimulationTransientMixin,
):
    def __init__(self, bodies: int = 1) -> None:
        super().__init__(model=_Model(bodies))


#: A cool-down from 100 degC: step n reads 20 + 80 / 1.1166^n.
def _cooling(step: int) -> float:
    return 20 + 80 / (1 + 50 / 429) ** step


@pytest.fixture
def stepped_results(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    state: dict[str, Any] = {"steps": 20, "missing": set()}

    def minmax(self: Any, component: int, step: int, *_a: Any) -> Any:
        if not 1 <= step <= state["steps"] or step in state["missing"]:
            raise RuntimeError("error 2")
        t = _cooling(step)
        return (1, t - 0.1, 9, t + 0.1) if component == 0 else (1, 10.0, 9, 900.0)

    monkeypatch.setattr(com._Results, "GetMinMaxThermal", minmax, raising=False)
    monkeypatch.setattr(
        com._Results,
        "GetMaximumAvailableSteps",
        lambda self: state["steps"],
        raising=False,
    )
    monkeypatch.setattr(sw_io._sw_type_info, "flagged", lambda obj, *names: obj)
    return state


async def _transient_study(adapter: _Adapter, stuck: bool = False) -> com._Study:
    study = await tht._thermal_study(adapter)
    study.ThermalStudyOptions = _ThermalOptions(stuck)
    return study


@pytest.mark.asyncio
async def test_a_bar_cools(stepped_results: dict[str, Any]) -> None:
    adapter = _Adapter()
    study = await _transient_study(adapter)

    air = await adapter.add_thermal_load(["pr1:a"], "convection", 25, 20)
    made = await adapter.set_thermal_transient(1000, 50, 100)
    again = await adapter.set_thermal_transient(1000, 50, 90)
    ran = await adapter.run_study()
    read = await adapter.get_study_results()

    assert air.is_success, air.error
    assert made.data == {
        "study": "Heat",
        "solution": "transient",
        "total_time_s": 1000.0,
        "time_step_s": 50.0,
        "steps": 20,
        "initial_temperature_c": 100.0,
    }
    lbc = study.LoadsAndRestraintsManager
    assert [name for name, _ in lbc.calls] == ["AddConvection", "AddTemperature"]
    assert again.data["initial_temperature_c"] == 90.0
    assert lbc.items[1].TemperatureType == tr.INITIAL and lbc.items[1].Unit == 2
    assert th.thermal_kinds(sim.SimulationSession(adapter), study) == [
        "convection",
        "initial_temperature",
    ]
    assert ran.is_success, ran.error
    assert read.data["solution"] == "transient" and read.data["time_s"] == 1000.0
    assert read.data["temperature_c"]["max"] == round(_cooling(20) + 0.1, 4)
    assert read.data["heat_flux_w_m2"]["max"] == 900.0
    history = read.data["history"]
    assert len(history) == 20 and history[0]["time_s"] == 50.0
    assert history[-1]["min_c"] == round(_cooling(20) - 0.1, 4)


@pytest.mark.asyncio
async def test_a_missing_step_is_skipped(stepped_results: dict[str, Any]) -> None:
    adapter = _Adapter()
    await _transient_study(adapter)
    await adapter.set_thermal_transient(100, 50, 100)
    stepped_results["steps"], stepped_results["missing"] = 2, {1}
    assert (await adapter.run_study()).is_success
    read = await adapter.get_study_results()
    stepped_results["steps"] = 0
    none = await adapter.get_study_results()

    assert [row["step"] for row in read.data["history"]] == [2]
    assert "has no results" in (none.error or "")


@pytest.mark.asyncio
async def test_transient_refusals(stepped_results: dict[str, Any]) -> None:
    bad = await _Adapter().set_thermal_transient(0, 1, 20)
    nothing = _Adapter()
    nothing.currentModel = None
    no_model = await nothing.set_thermal_transient(10, 1, 20)
    assembly = _Adapter()
    assembly.currentModel = _Model(doc_type=2)
    on_assembly = await assembly.set_thermal_transient(10, 1, 20)

    adapter = _Adapter()
    assert (await adapter.create_study("Static")).is_success
    static = await adapter.set_thermal_transient(10, 1, 20)
    study = await _transient_study(adapter)
    no_start = await adapter.add_thermal_load(["pr1:a"], "heat_power", 5)
    # Transient: heat power alone is fine once it is transient, but not before.
    steady_short = await adapter.run_study()
    study.ThermalStudyOptions = _ThermalOptions()
    study.ThermalStudyOptions.SolutionType = tr.TRANSIENT
    transient_short = await adapter.run_study()

    stuck = _Adapter()
    await _transient_study(stuck, stuck=True)
    not_transient = await stuck.set_thermal_transient(10, 1, 20)

    bodiless = _Adapter(bodies=0)
    await _transient_study(bodiless)
    no_body = await bodiless.set_thermal_transient(10, 1, 20)

    refusing = _Adapter()
    lbc = (await _transient_study(refusing)).LoadsAndRestraintsManager
    lbc.refuse = True
    refused = await refusing.set_thermal_transient(10, 1, 20)
    lbc.refuse, lbc.end = False, 3
    not_set = await refusing.set_thermal_transient(10, 1, 20)
    lbc.items.clear()
    lbc.end, lbc.drift = 0, 1.0
    drifted = await refusing.set_thermal_transient(10, 1, 20)

    assert "total_time_s must be" in (bad.error or "")
    assert no_model.error
    assert on_assembly.error == "set_thermal_transient works on a part."
    assert "is not a thermal study" in (static.error or "")
    assert no_start.is_success
    assert "temperature or convection" in (steady_short.error or "")
    assert "a starting temperature (set_thermal_transient" in (
        transient_short.error or ""
    )
    assert "did not make study 'Heat' transient" in (not_transient.error or "")
    assert "no solid body to start warm" in (no_body.error or "")
    assert "did not add the starting temperature" in (refused.error or "")
    assert "did not set the starting temperature (error 3)" in (not_set.error or "")
    assert "set the starting temperature to 21.0 (type 0), not 20.0" in (
        drifted.error or ""
    )


def test_transient_times_and_initial_lookup() -> None:
    sess = sim.SimulationSession(_Adapter())
    opts = _ThermalOptions()
    study = SimpleNamespace(ThermalStudyOptions=opts)
    assert tr.transient_times(sess, SimpleNamespace()) is None
    assert tr.transient_times(sess, study) is None  # steady state
    opts.SolutionType, opts.TotalTime = tr.TRANSIENT, 0.0
    assert tr.transient_times(sess, study) is None  # no time
    opts.TotalTime = 60.0
    assert tr.transient_times(sess, study) == (60.0, 0.1)

    lbc = tht._ThermalLbc()
    fixed = tht._Thermal("TemperatureValue", "Temperature")
    fixed.TemperatureType = tr.FIXED
    start = tht._Thermal("TemperatureValue", "Temperature")
    start.TemperatureType = tr.INITIAL
    lbc.items = [com._Restraint(), fixed, None, start]
    holder = SimpleNamespace(LoadsAndRestraintsManager=lbc)
    assert tr.initial_temperature_load(sess, holder) is start
    lbc.items = [fixed]
    assert tr.initial_temperature_load(sess, holder) is None
    assert th.classify(sess, fixed) == "temperature"
