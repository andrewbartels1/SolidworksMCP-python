"""Steady-state thermal studies (``simulation_thermal``), pure and over fake COM.

The fakes follow the 2026-12-06 probe (the author's pitfall #83): thermal loads
are added with ``Add<Kind>(faces, err)`` and set between Begin/EndEdit;
results are ``GetMinMaxThermal`` on step 1.

From Anoymoboy's SolidworksMCP-python (MIT), with thanks:
https://github.com/Anoymoboy/SolidworksMCP-python,
``tests/solidworks_mcp/adapters/solidworks/test_simulation_thermal.py`` @ 1671cee5.
"""

from __future__ import annotations

from typing import Any

import pytest

from solidworks_mcp.adapters.solidworks import simulation as sim
from solidworks_mcp.adapters.solidworks import simulation_thermal as th
from tests.solidworks_mcp.adapters.solidworks import test_simulation_com as com
from tests.solidworks_mcp.adapters.solidworks.test_simulation_com import (  # noqa: F401
    _plain,
)

# ---- pure helpers ------------------------------------------------------------------


def test_thermal_request() -> None:
    assert th.thermal_request(" Heat Power ", 10) == {
        "load_type": "heat_power",
        "value": 10.0,
        "ambient_c": None,
    }
    assert th.thermal_request("convection", 25, 20)["ambient_c"] == 20.0
    for args, message in (
        (("radiation", 1), "load_type must be one of"),
        (("temperature", True), "value must be a number"),
        (("temperature", -300), "above absolute zero"),
        (("convection", 0, 20), "convection coefficient above 0"),
        (("convection", 25), "convection needs ambient_c"),
        (("convection", 25, -300), "ambient_c must be above absolute zero"),
        (("convection", 25, "x"), "ambient_c must be a number"),
        (("heat_flux", 5, 20), "ambient_c applies to convection only"),
    ):
        with pytest.raises(ValueError, match=message):
            th.thermal_request(*args)


def test_missing_and_minmax() -> None:
    assert th.missing_for_thermal("Steel", ["temperature", "heat_power"]) == []
    missing = th.missing_for_thermal(None, ["heat_power"])
    assert (
        missing[0].startswith("a material")
        and "temperature or convection" in missing[1]
    )
    assert th.minmax((1, -6e-06, 3, 116.27907)) == {
        "min": -0.0,
        "min_node": 1,
        "max": 116.2791,
        "max_node": 3,
    }
    assert th.minmax(None) is None and th.minmax((1, 2)) is None


# ---- fake COM ----------------------------------------------------------------------


class _Thermal:
    """A thermal load: only its own value property, as live."""

    def __init__(self, prop: str, stem: str, end: int = 0, drift: float = 0.0) -> None:
        object.__setattr__(self, "_prop", prop)
        object.__setattr__(self, "_stem", stem)
        object.__setattr__(self, "_end", end)
        object.__setattr__(self, "_drift", drift)
        object.__setattr__(self, "Unit", 0)
        object.__setattr__(self, prop, 0.0)
        if prop == "ConvectionCoefficient":
            object.__setattr__(self, "BulkAmbientTemperature", 0.0)

    def __setattr__(self, name: str, value: Any) -> None:
        if name == self._prop:
            value = value + self._drift
        object.__setattr__(self, name, value)

    def __getattr__(self, name: str) -> Any:
        if name == f"{self._stem}BeginEdit":
            return lambda: None
        if name == f"{self._stem}EndEdit":
            return lambda: self._end
        raise AttributeError(name)


class _ThermalLbc(com._Lbc):
    end = 0
    drift = 0.0

    def _thermal(self, name: str, prop: str, stem: str, args: Any) -> Any:
        return self._add(name, _Thermal(prop, stem, self.end, self.drift), args)

    def AddTemperature(self, *args: Any) -> Any:  # noqa: N802
        return self._thermal("AddTemperature", "TemperatureValue", "Temperature", args)

    def AddHeatPower(self, *args: Any) -> Any:  # noqa: N802
        return self._thermal("AddHeatPower", "HPValue", "HeatPower", args)

    def AddHeatFlux(self, *args: Any) -> Any:  # noqa: N802
        return self._thermal("AddHeatFlux", "HFValue", "HeatFlux", args)

    def AddConvection(self, *args: Any) -> Any:  # noqa: N802
        return self._thermal(
            "AddConvection", "ConvectionCoefficient", "Convection", args
        )


class _Adapter(com._Adapter, th.SolidWorksSimulationThermalMixin):
    pass


async def _thermal_study(adapter: _Adapter) -> com._Study:
    assert (await adapter.create_study("Heat", "thermal")).is_success
    assert (await adapter.set_study_material("Plain Carbon Steel")).is_success
    study = next(s for s in adapter.swApp.manager.studies if s.Name == "Heat")
    study.LoadsAndRestraintsManager = _ThermalLbc()
    return study


@pytest.fixture
def thermal_results(monkeypatch: pytest.MonkeyPatch) -> None:
    def minmax(self: Any, component: int, step: int, *_a: Any) -> Any:
        assert step == 1
        return (1, 0.0, 3, 116.279) if component == 0 else (1, 50000.0, 401, 50000.0)

    monkeypatch.setattr(com._Results, "GetMinMaxThermal", minmax, raising=False)


@pytest.mark.asyncio
async def test_a_heated_bar(thermal_results: None) -> None:
    adapter = _Adapter()
    study = await _thermal_study(adapter)

    cold = await adapter.add_thermal_load(["pr1:a"], "temperature", 0)
    hot = await adapter.add_thermal_load(["pr1:b"], "heat_power", 10)
    flux = await adapter.add_thermal_load(["pr1:b"], "heat_flux", 50000)
    air = await adapter.add_thermal_load(["pr1:b"], "convection", 25, 20)
    ran = await adapter.run_study()
    read = await adapter.get_study_results()

    assert (
        cold.data["unit"] == "degC"
        and study.LoadsAndRestraintsManager.items[0].Unit == 2
    )
    assert hot.data["value"] == 10.0 and hot.data["thermal_loads"] == [
        "temperature",
        "heat_power",
    ]
    assert flux.data["unit"] == "W/m^2"
    assert air.data["ambient_c"] == 20.0
    assert study.LoadsAndRestraintsManager.items[3].BulkAmbientTemperature == 293.15
    assert ran.is_success, ran.error
    assert read.data["study_type"] == "thermal"
    assert read.data["temperature_c"]["max"] == 116.279
    assert read.data["heat_flux_w_m2"]["max"] == 50000.0
    assert read.data["mesh"]["node_count"] == 11769


@pytest.mark.asyncio
async def test_thermal_refusals(monkeypatch: pytest.MonkeyPatch) -> None:
    adapter = _Adapter()
    assert (await adapter.create_study("Static")).is_success
    static = await adapter.add_thermal_load(["pr1:a"], "temperature", 0)
    study = await _thermal_study(adapter)
    lbc = study.LoadsAndRestraintsManager

    bad = await adapter.add_thermal_load([], "temperature", 0)
    bad_kind = await adapter.add_thermal_load(["pr1:a"], "glow", 0)
    no_boundary = await adapter.add_thermal_load(["pr1:b"], "heat_power", 10)
    run_short = await adapter.run_study()
    unread = await adapter.get_study_results()
    lbc.refuse = True
    refused = await adapter.add_thermal_load(["pr1:a"], "temperature", 0)
    lbc.refuse, lbc.end = False, 3
    not_set = await adapter.add_thermal_load(["pr1:a"], "temperature", 0)
    lbc.end, lbc.drift = 0, 1.0
    drifted = await adapter.add_thermal_load(["pr1:a"], "temperature", 0)
    adapter.currentModel = com._Model(doc_type=3)
    drawing = await adapter.add_thermal_load(["pr1:a"], "temperature", 0)

    assert "is not a thermal study" in (static.error or "")
    assert "faces must be" in (bad.error or "")
    assert "load_type must be one of" in (bad_kind.error or "")
    assert no_boundary.is_success
    assert "temperature or convection" in (run_short.error or "")
    assert "has no results" in (unread.error or "")
    assert "did not add the temperature" in (refused.error or "")
    assert "did not set the temperature (error 3)" in (not_set.error or "")
    assert "set the temperature to 1.0, not 0.0 degC" in (drifted.error or "")
    assert drawing.error


def test_classify_and_counts() -> None:
    sess = sim.SimulationSession(_Adapter())
    lbc = _ThermalLbc()
    lbc.items = [com._Restraint(), _Thermal("HPValue", "HeatPower"), None]
    study = type("S", (), {"LoadsAndRestraintsManager": lbc})()

    assert th.classify(sess, com._Force()) is None
    assert th.thermal_kinds(sess, study) == ["heat_power"]
    with pytest.raises(LookupError):
        th.read_thermal_results(sess, None)
    with pytest.raises(LookupError):
        th.read_thermal_results(sess, com._Results())
