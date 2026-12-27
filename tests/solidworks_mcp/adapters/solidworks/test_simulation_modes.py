"""Frequency and buckling helpers (adapters/solidworks/simulation_modes.py).

From Anoymoboy's SolidworksMCP-python (MIT), with thanks:
https://github.com/Anoymoboy/SolidworksMCP-python,
``tests/solidworks_mcp/adapters/solidworks/test_simulation_modes.py`` @ 1671cee5.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from solidworks_mcp.adapters.solidworks import simulation_modes as modes


class _Sess:
    """The one ``SimulationSession`` member the helpers use."""

    @staticmethod
    def _try(fn: Any, default: Any = None) -> Any:
        try:
            return fn()
        except Exception:  # noqa: BLE001 - mirror SimulationSession._try
            return default


def test_normalize_modes_defaults_and_limits() -> None:
    assert modes.normalize_modes("frequency", None) == 5
    assert modes.normalize_modes("buckling", None) == 1
    assert modes.normalize_modes("frequency", 50) == 50
    assert modes.normalize_modes("buckling", 3.0) == 3
    assert modes.normalize_modes("static", None) is None
    with pytest.raises(ValueError, match="not to a static study"):
        modes.normalize_modes("static", 2)
    for bad in (0, 51, 2.5, True, "3"):
        with pytest.raises(ValueError, match="whole number from 1 to 50"):
            modes.normalize_modes("frequency", bad)


def test_check_adaptive() -> None:
    modes.check_adaptive("static", "h")
    modes.check_adaptive("frequency", "none")
    with pytest.raises(ValueError, match="a buckling study takes adaptive 'none'"):
        modes.check_adaptive("buckling", "h")


def test_with_prestress_note() -> None:
    data = {"name": "Force-1"}
    assert modes.with_prestress_note(data, "static") is data
    assert modes.with_prestress_note(data, "buckling") is data
    noted = modes.with_prestress_note(data, "frequency")
    assert noted == {"name": "Force-1", "note": modes.PRESTRESS_NOTE}
    assert "note" not in data


def test_study_kind() -> None:
    sess = _Sess()
    for code, name in (
        (0, "static"),
        (1, "frequency"),
        (2, "buckling"),
        (3, "thermal"),
        (7, "fatigue"),
        (5, "other"),
    ):
        assert modes.study_kind(sess, SimpleNamespace(AnalysisType=code)) == name
    assert modes.study_kind(sess, SimpleNamespace(AnalysisType="x")) == "other"
    assert modes.study_kind(sess, SimpleNamespace(AnalysisType=None)) == "other"


def test_set_and_read_study_modes() -> None:
    sess = _Sess()
    study = SimpleNamespace(
        FrequencyStudyOptions=SimpleNamespace(NoOfFrequencies=5, Options=1),
        BucklingStudyOptions=SimpleNamespace(BucklingModes=1),
    )
    assert modes.set_study_modes(sess, study, "frequency", 4) == 4
    assert study.FrequencyStudyOptions.Options == 0
    assert modes.set_study_modes(sess, study, "buckling", 3) == 3
    assert modes.set_study_modes(sess, study, "buckling", None) == 3  # left as is
    assert modes.set_study_modes(sess, study, "frequency", None) == 4
    assert modes.set_study_modes(sess, study, "static", 4) is None
    assert modes.study_modes(sess, study, "static") is None
    unreadable = SimpleNamespace()
    assert modes.study_modes(sess, unreadable, "frequency") is None
    assert modes.study_modes(sess, unreadable, "buckling") is None


def test_frequency_payload() -> None:
    raw = (1, 658.496, 104.8029, 0.0095417, 2, 4079.57, 649.2832, 0.0015402, 3)
    shares = (1, 0.0, 0.4, 0.1, 2, 0.0, 0.2, 0.3)

    out = modes.frequency_payload(raw, shares)

    assert [m["mode"] for m in out["modes"]] == [1, 2]  # the short tail is dropped
    first = out["modes"][0]
    assert first["frequency_hz"] == 104.8029
    assert first["angular_rad_s"] == pytest.approx(2 * 3.14159265 * 104.8029, abs=1e-3)
    assert first["period_s"] == pytest.approx(1 / 104.8029, abs=1e-8)
    assert first["mass_participation"] == {"x": 0.0, "y": 0.4, "z": 0.1}
    assert out["cumulative_mass_participation"] == {"x": 0.0, "y": 0.6, "z": 0.4}

    bare = modes.frequency_payload((1, 0.0, 0.0, 0.0), None)
    assert bare["modes"][0]["period_s"] is None
    assert bare["modes"][0]["mass_participation"] is None
    assert bare["cumulative_mass_participation"] is None
    assert modes.frequency_payload(None, None)["modes"] == []
    assert modes.frequency_payload(("x", 1, 2, 3), None)["modes"] == []


def test_buckling_payload_and_critical_factor() -> None:
    out = modes.buckling_payload((1, -12.0, 2, 43.18995, 3, 382.5))
    assert out["modes"] == [
        {"mode": 1, "load_factor": -12.0},
        {"mode": 2, "load_factor": 43.19},
        {"mode": 3, "load_factor": 382.5},
    ]
    assert out["critical_load_factor"] == 43.19
    tension = modes.buckling_payload((1, -43.19, 2, -43.19))
    assert tension["critical_load_factor"] is None
    assert modes.critical_load_factor([]) is None


class _Res:
    def GetResonantFrequencies(self, err: Any) -> Any:  # noqa: N802
        return (1, 6.2832, 1.0, 1.0)

    def GetMassParticipation(self, err: Any) -> Any:  # noqa: N802
        return None

    def GetBucklingLoadFactors(self, err: Any) -> Any:  # noqa: N802
        return (1, 2.5)


class _FlagSess(_Sess):
    @staticmethod
    def flag(obj: Any, *names: str) -> Any:
        return obj


def test_read_mode_results(monkeypatch: pytest.MonkeyPatch) -> None:
    from solidworks_mcp.adapters.solidworks import simulation as sim

    # No pywin32 VARIANT off Windows (CI): a plain stand-in, as elsewhere.
    monkeypatch.setattr(sim, "_variant", lambda kind, value: value)
    sess = _FlagSess()
    freq = modes.read_mode_results(sess, _Res(), "frequency")
    assert freq["modes"][0]["frequency_hz"] == 1.0
    assert (
        modes.read_mode_results(sess, _Res(), "buckling")["critical_load_factor"] == 2.5
    )
    with pytest.raises(LookupError):
        modes.read_mode_results(sess, None, "frequency")
