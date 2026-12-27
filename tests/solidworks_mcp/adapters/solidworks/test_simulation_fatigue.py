"""Fatigue studies (``simulation_fatigue``), pure and over fake COM.

The fakes follow the 2026-12-06 probe (the author's pitfall #90): events are
added with ``AddFatigueEventForConstantAmplitude(static, scale, 1, err)`` and
edited between Begin/EndEdit; results are ``GetMinMaxFatigue(component, err)``.

From Anoymoboy's SolidworksMCP-python (MIT), with thanks:
https://github.com/Anoymoboy/SolidworksMCP-python,
``tests/solidworks_mcp/adapters/solidworks/test_simulation_fatigue.py`` @ 1671cee5.
"""

from __future__ import annotations

from typing import Any

import pytest

from solidworks_mcp.adapters.solidworks import simulation as sim
from solidworks_mcp.adapters.solidworks import simulation_fatigue as fat
from tests.solidworks_mcp.adapters.solidworks import test_simulation_com as com
from tests.solidworks_mcp.adapters.solidworks.test_simulation_com import (  # noqa: F401
    _plain,
)

# ---- pure helpers ------------------------------------------------------------------


def test_fatigue_request() -> None:
    assert fat.fatigue_request(" Static ", 1e5) == {
        "static_study": "Static",
        "cycles": 100000,
        "loading": "fully_reversed",
        "loading_ratio": None,
        "scale": 1.0,
        "strength_reduction_factor": None,
    }
    made = fat.fatigue_request("S", 10, "Ratio", -0.5, 2, 0.8)
    assert made["loading"] == "ratio" and made["loading_ratio"] == -0.5
    assert fat.fatigue_request("S", 10, "zero-based")["loading"] == "zero_based"
    for args, message in (
        (("", 10), "static_study must name"),
        (("S", 1.5), "cycles must be a whole number"),
        (("S", 0), "cycles must be a whole number"),
        (("S", True), "cycles must be a number"),
        (("S", 10, "random"), "loading must be one of"),
        (("S", 10, "ratio"), "needs loading_ratio"),
        (("S", 10, "ratio", 1), "loading_ratio must be from -1"),
        (("S", 10, "zero_based", 0.5), "applies to loading 'ratio' only"),
        (("S", 10, "fully_reversed", None, 0), "scale must be above 0"),
        (("S", 10, "fully_reversed", None, 1, 1.5), "strength_reduction_factor"),
        (("S", 10, "fully_reversed", None, 1, "x"), "must be a number"),
    ):
        with pytest.raises(ValueError, match=message):
            fat.fatigue_request(*args)


def test_missing_payload_and_message() -> None:
    assert fat.missing_for_fatigue(0) == ["a fatigue event (add_fatigue_event)"]
    assert fat.missing_for_fatigue(2) == []
    assert fat.fatigue_payload(None, None, None) is None
    got = fat.fatigue_payload((5, 97286.9, 9, 104305.3), (9, 47.9, 5, 51.4), None)
    assert got == {
        "life_cycles": {"min": 97286.9, "min_node": 5, "max": 104305.3, "max_node": 9},
        "damage_percent": {"min": 47.9, "min_node": 9, "max": 51.4, "max_node": 5},
        "load_factor": None,
    }
    assert "7075-T6 (SN)" in fat.no_curve_message("Fat")


# ---- fake COM ----------------------------------------------------------------------


class _Event:
    def __init__(self, end: int = 0, drift: int = 0) -> None:
        self.Name = "Event-1"
        self.Cycles, self.LoadingType, self.LoadingRatio = 1000, 0, 0.5
        self.end, self.drift = end, drift

    def __setattr__(self, name: str, value: Any) -> None:
        if name == "Cycles" and getattr(self, "drift", 0):
            value += self.drift
        object.__setattr__(self, name, value)

    def FatigueEventBeginEdit(self) -> None:  # noqa: N802
        return None

    def FatigueEventEndEdit(self) -> int:  # noqa: N802
        return self.end


class _FatigueOptions:
    def __init__(self) -> None:
        self.events: list[_Event] = []
        self.calls: list[tuple[Any, ...]] = []
        self.FatigueStrengthReductionFactor = 1.0
        self.err, self.refuse, self.end, self.drift = 0, False, 0, 0
        self.kf_stuck = False

    @property
    def LoadingEventCount(self) -> int:  # noqa: N802
        return len(self.events)

    def __setattr__(self, name: str, value: Any) -> None:
        if name == "FatigueStrengthReductionFactor" and getattr(self, "kf_stuck", 0):
            return
        object.__setattr__(self, name, value)

    def AddFatigueEventForConstantAmplitude(self, *args: Any) -> Any:  # noqa: N802
        self.calls.append(args[:3])
        args[-1].value = self.err
        if self.refuse:
            return None
        self.events.append(_Event(self.end, self.drift))
        return self.events[-1]


class _Adapter(com._Adapter, fat.SolidWorksSimulationFatigueMixin):
    pass


@pytest.fixture
def fatigue_results(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    state: dict[str, Any] = {"life": (5, 97286.9, 9, 104305.3)}

    def minmax(self: Any, component: int, err: Any) -> Any:
        return [state["life"], (9, 47.9, 5, 51.4), (5, 1.084, 9, 1.093)][component]

    monkeypatch.setattr(com._Results, "GetMinMaxFatigue", minmax, raising=False)
    return state


async def _studies(adapter: _Adapter) -> com._Study:
    assert (await adapter.create_study("Static")).is_success
    made = await adapter.create_study("Fat", "fatigue")
    assert made.is_success and made.data["study_type"] == "fatigue"
    study = next(s for s in adapter.swApp.manager.studies if s.Name == "Fat")
    study.FatigueStudyOptions = _FatigueOptions()
    return study


@pytest.mark.asyncio
async def test_a_cycled_bar(fatigue_results: dict[str, Any]) -> None:
    adapter = _Adapter()
    study = await _studies(adapter)

    short = await adapter.run_study()
    made = await adapter.add_fatigue_event(
        "Static", 50000, strength_reduction_factor=0.8
    )
    ratio = await adapter.add_fatigue_event("Static", 10, "ratio", 0.1, 2.0)
    ran = await adapter.run_study()
    read = await adapter.get_study_results()

    assert "needs a fatigue event (add_fatigue_event)" in (short.error or "")
    assert made.data == {
        "study": "Fat",
        "event": "Event-1",
        "static_study": "Static",
        "cycles": 50000,
        "loading": "fully_reversed",
        "scale": 1.0,
        "strength_reduction_factor": 0.8,
        "events": 1,
    }
    assert ratio.data["loading_ratio"] == 0.1 and ratio.data["events"] == 2
    assert study.FatigueStudyOptions.calls == [("Static", 1.0, 1), ("Static", 2.0, 1)]
    assert ran.is_success, ran.error
    assert study.mesh_calls == []  # the static study's mesh is used
    assert read.data["study_type"] == "fatigue"
    assert read.data["life_cycles"]["min"] == 97286.9
    assert read.data["damage_percent"]["max"] == 51.4
    assert read.data["load_factor"]["min"] == 1.084


@pytest.mark.asyncio
async def test_fatigue_refusals(fatigue_results: dict[str, Any]) -> None:
    adapter = _Adapter()
    bad = await adapter.add_fatigue_event("", 10)
    study = await _studies(adapter)
    opts = study.FatigueStudyOptions
    assert (await adapter.create_study("Modes", "frequency")).is_success

    not_fatigue = await adapter.add_fatigue_event("Static", 10, study="Static")
    not_static = await adapter.add_fatigue_event("Modes", 10, study="Fat")
    opts.err = 4
    refused = await adapter.add_fatigue_event("Static", 10, study="Fat")
    opts.err, opts.end = 0, 10
    ended = await adapter.add_fatigue_event("Static", 10, study="Fat")
    opts.end, opts.drift = 0, 1
    drifted = await adapter.add_fatigue_event("Static", 10, study="Fat")
    opts.drift, opts.kf_stuck = 0, True
    stuck = await adapter.add_fatigue_event(
        "Static", 10, "fully_reversed", None, 1, 0.5, "Fat"
    )
    unread = await adapter.get_study_results("Fat")
    study.run_code = sim.NO_SN_CURVE
    no_curve = await adapter.run_study("Fat")
    adapter.currentModel = com._Model(doc_type=3)
    drawing = await adapter.add_fatigue_event("Static", 10)

    assert "static_study must name" in (bad.error or "")
    assert "is not a fatigue study" in (not_fatigue.error or "")
    assert "'Modes' is not a static study" in (not_static.error or "")
    assert "did not add the fatigue event (error 4)" in (refused.error or "")
    assert "refused the fatigue event: ImproperNoOfCycles (10)" in (ended.error or "")
    assert "set the event to 11 cycles" in (drifted.error or "")
    assert "strength reduction factor to 1.0, not 0.5" in (stuck.error or "")
    assert "has no results" in (unread.error or "")
    assert "no S-N curve (NoSNCurve)" in (no_curve.error or "")
    assert drawing.error


def test_unread_results() -> None:
    sess = sim.SimulationSession(_Adapter())
    with pytest.raises(LookupError):
        fat.read_fatigue_results(sess, None)
    with pytest.raises(LookupError):
        fat.read_fatigue_results(sess, com._Results())
