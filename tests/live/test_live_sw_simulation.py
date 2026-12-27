"""What the stress and Motion Analysis tools do on a licence without them, and
``create_solid_copy``, which needs neither (spec: tools/simulation-studies).

SolidWorks shows an "authorization failed" box when it refuses an add-in; the tool answers
it, so nobody has to. On a licence that has Simulation and Motion the first test is skipped.

Run one with::

    powershell -ExecutionPolicy Bypass -File tests\\scripts\\live_demo.ps1 `
        -Test tests/live/test_live_sw_simulation.py::test_a_solid_copy

Collected only with ``SOLIDWORKS_MCP_RUN_REAL_INTEGRATION=1`` on Windows.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from tests.live.evidence import evidence
from tests.live.test_live_sw_appearance_and_reference import _iso, _ok
from tests.live.test_live_sw_assembly_depth import _tools
from tests.live.test_live_sw_motion import _assembly, _plate

pytestmark = pytest.mark.asyncio


async def test_a_licence_without_them_is_told_so(scratch: Any, tmp_path: Path) -> None:
    """Both add-ins refused: a plain answer, no study left, and the next tool works."""
    adapter = scratch.adapter
    tools = await _tools(adapter)
    disc = await _plate(scratch, tools, tmp_path / "disc.SLDPRT", None, [(0, 20)])

    refused = await tools["create_study"]({"name": "Bend"})
    if refused["status"] == "success":
        pytest.skip("this licence has Simulation")
    evidence("a stress study", refused, call="create_study({'name': 'Bend'})")
    assert refused["error_type"] == "license_missing", refused

    again = await tools["create_study"]({"name": "Bend"})
    assert again["error_type"] == "license_missing", again

    await _assembly(tools, [(disc, 0, 0, 0)])
    wanted = {"name": "Bounce", "analysis": True}
    motion = await tools["create_motion_study"](wanted)
    evidence("a Motion Analysis study", motion, call=f"create_motion_study({wanted})")
    assert motion["error_type"] == "license_missing", motion

    basic = await _ok(await tools["create_motion_study"]({"name": "Bounce"}))
    evidence("Basic Motion takes the same name, so nothing was left behind", basic)
    assert basic["analysis"] is False


async def test_a_solid_copy(scratch: Any, tmp_path: Path) -> None:
    """The copy opens with the part's volume and material, and none of its features."""
    adapter = scratch.adapter
    tools = await _tools(adapter)
    await _plate(scratch, tools, tmp_path / "disc.SLDPRT", None, [(0, 20)])
    await _ok(await tools["set_material"]({"material_name": "AISI 1020"}))
    _iso(adapter)

    want = tmp_path / "plain.SLDPRT"
    scratch.written_files += [str(want), str(want.with_suffix(".x_t"))]
    copied = (await _ok(await tools["create_solid_copy"]({"output_path": str(want)})))[
        "data"
    ]
    _iso(adapter)
    evidence("a plain copy, by hand 6,283.2 mm3", copied)
    info = await _ok(await tools["get_model_info"]())
    evidence("the copy is the open part", info)

    assert copied["volume_mm3"]["copy"] == pytest.approx(6283.185, abs=0.01)
    assert copied["volume_mm3"]["original"] == copied["volume_mm3"]["copy"]
    assert copied["material"] == "AISI 1020"
    assert want.exists()
    assert "plain" in str(info).lower()

    same = await tools["create_solid_copy"]({"output_path": str(want)})
    evidence("onto itself is refused", same)
    assert same["error_type"] == "invalid_input"

    again = (await _ok(await tools["create_solid_copy"]({})))["data"]
    evidence("with no path it goes beside the part", again)
    assert again["path"].lower().endswith("plain_solid.sldprt")
    scratch.written_files += [again["path"], again["parasolid_path"]]
