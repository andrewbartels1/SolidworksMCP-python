"""The answer key: SolidWorks' U-Joint sample, measured.

Each sample file is opened, measured through the tools and closed unsaved
(:mod:`.measure`); the sample is never written to.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..selftest.results import ToolCaller
from .measure import measure
from .tasks import ASSEMBLY_INPUTS, key_name

#: Every sample file, parts first, then the sub-assembly and the main one.
SAMPLE_FILES = (*ASSEMBLY_INPUTS["ujoint"], "UJoint.SLDASM")


def sample_folder(year: int) -> Path:
    """Where SolidWorks installs the U-Joint sample for ``year``.

    Args:
        year: The SolidWorks release year.

    Returns:
        Path: ``...\\Public\\Documents\\SOLIDWORKS\\SOLIDWORKS <year>\\samples\\learn\\U-Joint``.
    """
    return Path(
        rf"C:\Users\Public\Documents\SOLIDWORKS\SOLIDWORKS {year}\samples\learn\U-Joint"
    )


async def build_key(
    call: ToolCaller, folder: Path, revision: str | None
) -> dict[str, Any]:
    """Measure every sample file.

    Args:
        call: The tool caller.
        folder: The sample folder.
        revision: The SolidWorks revision it was measured on.

    Returns:
        dict[str, Any]: ``measured_on`` and ``entries`` (key name -> signature).

    Raises:
        FileNotFoundError: A sample file is missing; nothing is measured.
    """
    paths = [folder / name for name in SAMPLE_FILES]
    absent = [str(p) for p in paths if not p.exists()]
    if absent:
        raise FileNotFoundError(f"The U-Joint sample is incomplete: {absent}")
    entries = {key_name(p.name): await measure(call, p) for p in paths}
    return {"measured_on": revision, "entries": entries}


def load_key(path: Path) -> dict[str, dict[str, Any]]:
    """The key's entries from its JSON file.

    Args:
        path: ``answer_key.json``.

    Returns:
        dict[str, dict[str, Any]]: Key name -> signature.
    """
    return dict(json.loads(path.read_text(encoding="utf-8"))["entries"])
