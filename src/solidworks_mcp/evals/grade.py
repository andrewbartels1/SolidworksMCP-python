"""Grade one trial: measure what it saved and count what it did."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..selftest.results import ToolCaller
from .measure import grade_file
from .metrics import process_figures
from .report import GRADE
from .runner import RECORD, TRANSCRIPT, WORK
from .shape import PART_TOLERANCE
from .transcript import read_transcript


async def grade_trial(
    call: ToolCaller,
    folder: Path,
    key: dict[str, dict[str, Any]],
    tolerance: float = PART_TOLERANCE,
) -> dict[str, Any]:
    """Grade the trial in ``folder`` and write ``grade.json`` beside it.

    Args:
        call: The tool caller.
        folder: The trial folder (:func:`.runner.trial_folder`).
        key: The answer key's entries.
        tolerance: Relative tolerance for a part.

    Returns:
        dict[str, Any]: ``task``, ``arm``, ``trial``, ``model``, ``passed``,
        ``part_score``, ``files``, ``motion`` and ``process``.
    """
    record = json.loads((folder / RECORD).read_text(encoding="utf-8"))
    transcript_path = folder / TRANSCRIPT
    lines = (
        transcript_path.read_text(encoding="utf-8").splitlines()
        if transcript_path.exists()
        else []
    )
    transcript = read_transcript(lines)
    files = [
        (await grade_file(call, folder / WORK / name, key[entry], tolerance)).as_dict()
        for name, entry in record["outputs"].items()
    ]
    passed_files = sum(1 for f in files if f["passed"])
    assemblies = any(key[e]["kind"] == "assembly" for e in record["outputs"].values())
    result = {
        "task": record["task"],
        "arm": record["arm"]["name"],
        "trial": folder.name,
        "model": transcript.model or record["arm"]["model"],
        "effort": record["arm"]["effort"],
        "timed_out": record["timed_out"],
        "passed": passed_files == len(files),
        "part_score": passed_files / len(files),
        "files": files,
        "motion": "not graded" if assemblies else None,
        "process": process_figures(transcript),
    }
    (folder / GRADE).write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result
