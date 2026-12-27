"""Basic Motion studies (queue item 75), on real SolidWorks, against hand values.

1. A wheel and a falling disc: a hinged disc on a 60 rpm motor turns 360 degrees in 1 s,
   while a loose one falls g t^2 / 2 = 4,903 mm. On purpose: a motor on the fixed disc and
   a study name already used are refused.
2. A slide: 20 mm out over half a second and held, then swung back and forth, then pushed
   back, then moved relative to another part.
3. A crank and piston: a 20 mm crank at 60 rpm drives a piston by a 60 mm rod. Its place
   is 20 cos a + sqrt(60^2 - (20 sin a)^2) at every step.

The first scene and its hand values are adapted from Anoymoboy's SolidworksMCP-python
(MIT), ``tests/live/test_live_sw_motion_study.py``, commit 515fa381.

Run one with::

    powershell -ExecutionPolicy Bypass -File tests\\scripts\\live_demo.ps1 `
        -Test tests/live/test_live_sw_motion.py::test_a_crank_drives_a_piston

Collected only with ``SOLIDWORKS_MCP_RUN_REAL_INTEGRATION=1`` on Windows.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import pytest

from solidworks_mcp.adapters.motion_rules import motor_travel
from tests.live.evidence import evidence
from tests.live.test_live_sw_appearance_and_reference import _iso, _ok
from tests.live.test_live_sw_assembly_depth import _tools

pytestmark = pytest.mark.asyncio

_G = 9.80665
_CRANK, _ROD = 20.0, 60.0


async def _saved(scratch: Any, path: Path) -> str:
    """Save the open part."""
    assert (await scratch.adapter.save_file(str(path))).is_success
    scratch.written_files.append(str(path))
    return str(path)


async def _plate(
    scratch: Any,
    tools: dict[str, Any],
    path: Path,
    box: tuple[float, float, float, float] | None,
    circles: list[tuple[float, float]],
) -> str:
    """A 5 mm plate on the Front Plane: an outline (or none) and circles ``(x, r)``."""
    await _ok(await tools["create_part"]({"name": path.stem}))
    await _ok(await tools["create_sketch"]({"plane": "Front"}))
    if box:
        corners = dict(zip(("x1", "y1", "x2", "y2"), box, strict=True))
        await _ok(await tools["add_rectangle"](corners))
    for x, radius in circles:
        circle = {"center_x": x, "center_y": 0, "radius": radius}
        await _ok(await tools["add_circle"](circle))
    await _ok(await tools["exit_sketch"]())
    await _ok(await tools["create_extrusion"]({"depth": 5}))
    return await _saved(scratch, path)


async def _assembly(
    tools: dict[str, Any], placed: list[tuple[str, float, float, float]]
) -> dict[str, str]:
    """An assembly of parts, each with its box's centre at ``(file, x, y, z)``; the first
    is fixed. File stem to name."""
    await _ok(await tools["create_assembly"]({"name": "motion"}))
    names: dict[str, str] = {}
    for index, (file, x, y, z) in enumerate(placed):
        await _ok(
            await tools["insert_component"]({"file_path": file, "x": x, "y": y, "z": z})
        )
        listed = (await _ok(await tools["list_components"]()))["components"]
        (new,) = set(listed) - set(names.values())
        names[f"{Path(file).stem}{index}"] = new
    return names


async def _mate(tools: dict[str, Any], a: str, b: str, **how: Any) -> None:
    await _ok(await tools["add_mate"]({"component_a": a, "component_b": b, **how}))


def _show(adapter: Any, tools_name: str, study: str, seconds: list[float]) -> None:
    """Step the timeline, so a recording shows the motion."""
    found = adapter._motion_study(study)
    for second in seconds:
        found.SetTime(second)
        adapter._attempt(lambda: adapter.currentModel.GraphicsRedraw2())
        evidence(f"{tools_name} at {second:g} s", {"time_s": second}, quick=True)
    found.SetTime(0.0)


async def test_a_wheel_turns_and_a_disc_falls(scratch: Any, tmp_path: Path) -> None:
    """A motor and gravity in one study."""
    adapter = scratch.adapter
    tools = await _tools(adapter)
    disc = await _plate(scratch, tools, tmp_path / "disc.SLDPRT", None, [(0, 20)])
    names = await _assembly(
        tools, [(disc, 0, 0, 0), (disc, 100, 0, 0), (disc, 0, 200, 0)]
    )
    base, wheel, loose = names.values()
    rim = [20, 0, 2]
    await _mate(tools, base, wheel, mate_type="concentric", face_a=rim, face_b=rim)
    await _mate(tools, base, wheel, entity_a="Front Plane", entity_b="Front Plane")
    _iso(adapter)

    study = {"name": "Spin", "duration_s": 1, "gravity": "-y"}
    made = await _ok(await tools["create_motion_study"](study))
    evidence("a study, 1 s with gravity", made, call=f"create_motion_study({study})")
    taken = await tools["create_motion_study"](study)
    evidence("the same name again is refused", taken)
    assert taken["error_type"] == "invalid_input"

    motor = {"study": "Spin", "component": wheel, "face_point": rim, "speed": 60}
    fixed = await tools["add_motion_motor"]({**motor, "component": base})
    evidence("a motor on the fixed disc is refused", fixed)
    assert fixed["error_type"] == "invalid_input"
    added = await _ok(await tools["add_motion_motor"](motor))
    evidence(
        "60 rpm on the hinged disc", added["motor"], call=f"add_motion_motor({motor})"
    )

    run = {"study": "Spin", "components": [wheel, loose, base], "samples": 5}
    went = (await _ok(await tools["measure_motion"](run)))["components"]
    turned, fell, stayed = went[wheel], went[loose], went[base]
    evidence(
        "360 degrees by hand, and 4,903 mm fallen",
        {"turned": turned["rotation_deg"], "fell": fell["displacement_mm"]},
        call=f"measure_motion({run})",
    )
    assert turned["rotation_deg"] == pytest.approx(360, abs=0.5)
    assert turned["displacement_mm"] == pytest.approx([0, 0, 0], abs=0.01)
    assert [abs(v) for v in turned["rotation_axis"]] == pytest.approx(
        [0, 0, 1], abs=1e-3
    )
    assert fell["displacement_mm"] == pytest.approx(
        [0, -_G / 2 * 1000, 0], rel=0.005, abs=1
    )
    assert (stayed["path_length_mm"], stayed["rotation_axis"]) == (0, None)
    again = (await _ok(await tools["measure_motion"](run)))["components"]
    assert again == went, "a second run gives other frames"


async def test_a_slide_moves_every_way(scratch: Any, tmp_path: Path) -> None:
    """The three motions, a reversed one, and one relative to a moving part."""
    adapter = scratch.adapter
    tools = await _tools(adapter)
    box = (-20.0, -10.0, 20.0, 10.0)
    block = await _plate(scratch, tools, tmp_path / "block.SLDPRT", box, [])
    names = await _assembly(
        tools, [(block, 0, 0, 0), (block, 0, 0, 10), (block, 0, 0, 20)]
    )
    base, slider, rider = names.values()
    for moving in (slider, rider):
        await _mate(tools, base, moving, entity_a="Top Plane", entity_b="Top Plane")
    await _mate(tools, base, slider, mate_type="distance", distance=10)
    await _mate(tools, base, rider, mate_type="distance", distance=20)
    _iso(adapter)

    end = {"component": slider, "face_point": [20, 0, 2], "motor_type": "linear"}
    profiles: list[dict[str, Any]] = [
        {"motion": "distance", "distance": 20, "start_s": 0.25, "duration_s": 0.5},
        {"motion": "oscillating", "distance": 10, "frequency_hz": 1},
        {"motion": "constant", "speed": -20},
    ]
    for number, profile in enumerate(profiles):
        study = f"Slide {number}"
        await _ok(await tools["create_motion_study"]({"name": study}))
        motor = {"study": study, **end, **profile}
        await _ok(await tools["add_motion_motor"](motor))
        run = {"study": study, "components": [slider], "samples": 17}
        went = (await _ok(await tools["measure_motion"](run)))["components"][slider]
        start = went["frames"][0]["position_mm"][0]
        given = _parameters(motor)
        rows = [
            (f["time_s"], f["position_mm"][0] - start, motor_travel(given, f["time_s"]))
            for f in went["frames"]
        ]
        evidence(
            f"{profile['motion']}: seconds, mm, mm by hand",
            [tuple(round(v, 2) for v in row) for row in rows[::4]],
            call=f"add_motion_motor({motor})",
        )
        near = 0.25 if profile["motion"] == "oscillating" else 0.01
        assert [r[1] for r in rows] == pytest.approx([r[2] for r in rows], abs=near)

    study = "Together"
    await _ok(await tools["create_motion_study"]({"name": study}))
    await _ok(await tools["add_motion_motor"]({"study": study, **end, "speed": 20}))
    motor = {
        "study": study,
        **end,
        "component": rider,
        "speed": 20,
        "relative_to": slider,
    }
    await _ok(await tools["add_motion_motor"](motor))
    run = {"study": study, "components": [slider, rider]}
    went = (await _ok(await tools["measure_motion"](run)))["components"]
    moved = [went[name]["displacement_mm"][0] for name in (slider, rider)]
    second = went[rider]["frames"][1]
    after = went[rider]["frames"][-1]
    speed = (after["position_mm"][0] - second["position_mm"][0]) / (
        after["time_s"] - second["time_s"]
    )
    evidence(
        "20 mm/s on a part moving at 20 mm/s",
        {"moved_mm": moved, "speed_mm_s": round(speed, 2)},
        call=f"add_motion_motor({motor})",
    )
    # A motor relative to a moving part starts late, by 0.5 mm here and less than one
    # step of 1.25 mm; the loss doesn't grow over 3 s.
    assert speed == pytest.approx(40, abs=0.05)
    assert moved[0] == pytest.approx(20, abs=0.05)
    assert 40 - 1.25 < moved[1] < 40.05


def _parameters(motor: dict[str, Any]) -> Any:
    from solidworks_mcp.adapters.base import MotionMotorParameters

    return MotionMotorParameters(**motor)


async def test_a_crank_drives_a_piston(scratch: Any, tmp_path: Path) -> None:
    """Four parts and seven mates; one motor moves them all."""
    adapter = scratch.adapter
    tools = await _tools(adapter)

    async def plate(name: str, box: tuple[float, ...], holes: list[float]) -> str:
        path = tmp_path / f"{name}.SLDPRT"
        return await _plate(scratch, tools, path, box, [(x, 3) for x in holes])  # type: ignore[arg-type]

    frame = await plate("frame", (-30, -15, 110, 15), [0])
    crank = await plate("crank", (-6, -6, _CRANK + 6, 6), [0, _CRANK])
    rod = await plate("rod", (-5, -5, _ROD + 5, 5), [0, _ROD])
    piston = await plate("piston", (-10, -12, 14, 12), [0])
    names = await _assembly(
        tools,
        [
            (frame, 40, 0, 0),
            (crank, _CRANK / 2, 0, 5),
            (rod, _CRANK + _ROD / 2, 0, 10),
            (piston, _CRANK + _ROD + 2, 0, 5),
        ],
    )
    base, arm, link, slide = names.values()

    def bore(x: float) -> list[float]:
        return [x + 3, 0, 2]

    pinned = [(base, 0.0, arm, 0.0), (arm, _CRANK, link, 0.0), (link, _ROD, slide, 0.0)]
    for a, at_a, b, at_b in pinned:
        faces = {"face_a": bore(at_a), "face_b": bore(at_b)}
        await _mate(tools, a, b, mate_type="concentric", **faces)
    for part, height in ((arm, 5), (link, 10), (slide, 5)):
        await _mate(tools, base, part, mate_type="distance", distance=height)
    await _mate(tools, base, slide, entity_a="Top Plane", entity_b="Top Plane")
    _iso(adapter)

    study = {"name": "Engine", "duration_s": 2}
    await _ok(await tools["create_motion_study"](study))
    motor = {"study": "Engine", "component": arm, "face_point": bore(0), "speed": 60}
    added = await _ok(await tools["add_motion_motor"](motor))
    evidence("60 rpm on the crank", added["motor"], call=f"add_motion_motor({motor})")

    run = {"study": "Engine", "components": [slide], "samples": 33}
    went = (await _ok(await tools["measure_motion"](run)))["components"][slide]
    rows = []
    for shot in went["frames"]:
        a = 2 * math.pi * shot["time_s"]
        hand = _CRANK * math.cos(a) + math.sqrt(_ROD**2 - (_CRANK * math.sin(a)) ** 2)
        rows.append((shot["time_s"], shot["position_mm"][0], round(hand, 3)))
    evidence(
        "the piston: seconds, mm, mm by hand",
        rows[::4],
        call=f"measure_motion({run})",
    )
    pin = {**run, "components": [arm], "point": [_CRANK, 0, 0]}
    circle = (await _ok(await tools["measure_motion"](pin)))["components"][arm]
    evidence(
        "the crank pin: two turns of a 20 mm circle",
        {k: circle[k] for k in ("path_length_mm", "rotation_deg", "displacement_mm")},
        call=f"measure_motion({pin})",
    )
    _show(adapter, "the engine", "Engine", [n / 8 for n in range(17)])
    # The crank runs 0.2 degrees ahead over two turns: 0.07 mm on a 20 mm crank.
    assert [r[1] for r in rows] == pytest.approx([r[2] for r in rows], abs=0.1)
    chords = 32 * 2 * _CRANK * math.sin(math.pi / 16)
    assert circle["path_length_mm"] == pytest.approx(chords, rel=0.001)
    assert circle["rotation_deg"] == pytest.approx(720, abs=0.5)
