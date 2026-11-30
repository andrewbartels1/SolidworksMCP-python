"""Fake COM objects for a thread runout, shaped like SolidWorks 2026's.

The probe of 2026-11-28 (design.md of the modelled-threads change): an M6
thread 12 mm down a 6 mm rod whose end edge is at y = 25 mm; the Thread
feature's planar faces are its start (y 24.1 to 25) and its end (y 12.1 to
13), each 0.3 mm² with its normal along z.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any


class Face:
    """A face of the Thread feature."""

    def __init__(self, box_mm: list[float], plane: bool = True) -> None:
        self.box = [v / 1000 for v in box_mm]
        self.plane = plane
        self.Normal = (0.0, 0.0, 1.0)
        self.selected_with: Any = None

    def GetSurface(self) -> Any:
        return SimpleNamespace(IsPlane=lambda: self.plane)

    def GetBox(self) -> list[float]:
        return self.box

    def Select4(self, append: bool, data: Any) -> bool:
        self.selected_with = data.Mark
        return True


#: The probe's faces: the helical one, the start, the end.
START = Face([-3.0, 24.125, 0.0, -2.459, 25.0, 0.0])
END = Face([-3.0, 12.125, 0.0, -2.459, 13.0, 0.0])


def thread(faces: list[Face] | None = None) -> Any:
    """A Thread feature with the probe's faces."""
    if faces is None:
        faces = [Face([-3, 12, -3, 3, 25, 3], plane=False), START, END]
    return SimpleNamespace(Name="Thread1", GetFaces=lambda: faces)


class Sketches:
    """``ISketchManager``: records what is drawn."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple[float, ...]]] = []
        self.AddToDB = False
        self.ActiveSketch = SimpleNamespace(ModelToSketchTransform="model-to-sketch")

    def _record(self, name: str) -> Any:
        def call(*args: Any) -> bool:
            self.calls.append((name, args))
            return True

        return call

    def __getattr__(self, name: str) -> Any:
        if name.startswith(("Insert", "Create")):
            return self._record(name)
        raise AttributeError(name)


class Model:
    """A part with a threaded rod; the runout's feature is made or not."""

    def __init__(self, made: bool = True, volumes: list[float] | None = None) -> None:
        self.made = made
        self.volumes = [100.0, 99.0] if volumes is None else list(volumes)
        self.SketchManager = Sketches()
        self.picked: list[tuple[str, str, int]] = []
        self.SelectionManager = SimpleNamespace(
            CreateSelectData=lambda: SimpleNamespace(Mark=0)
        )
        self.Extension = SimpleNamespace(
            SelectByID2=self._select, CreateMassProperty=self._mass
        )
        self.FeatureManager = SimpleNamespace(
            InsertCutSwept5=lambda *a: (
                SimpleNamespace(Name="Cut-Sweep1") if self.made else None
            ),
            FeatureRevolve2=lambda *a: (
                SimpleNamespace(Name="Cut-Revolve1") if self.made else None
            ),
        )

    def _select(self, name: str, kind: str, *rest: Any) -> bool:
        self.picked.append((name, kind, rest[4]))
        return True

    def _mass(self) -> Any:
        return SimpleNamespace(Volume=self.volumes.pop(0) / 1e9)

    def FeatureByPositionReverse(self, index: int) -> Any:
        return SimpleNamespace(Name="Sketch9")

    def ClearSelection2(self, everything: bool) -> None:
        return None


def math_app() -> Any:
    """``ISldWorks`` whose sketch transform leaves points where they are."""

    def point(array: Any) -> Any:
        values = list(getattr(array, "value", array))
        return SimpleNamespace(
            MultiplyTransform=lambda xf: SimpleNamespace(ArrayData=values)
        )

    return SimpleNamespace(GetMathUtility=lambda: SimpleNamespace(CreatePoint=point))


#: The rod's end edge: centre at y = 25 mm, axis along -y (as SolidWorks
#: may give it), radius 3 mm.
START_AXIS = ([0.0, 0.025, 0.0], [0.0, -1.0, 0.0])
