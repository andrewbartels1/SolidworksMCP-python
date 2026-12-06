"""Feature-tree edits on a fake tree (queue item 49). Spec: tools/tree-edits."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from solidworks_mcp.adapters import sw_type_info
from solidworks_mcp.adapters.base import (
    FeatureFolderParameters,
    MoveFeatureParameters,
    RollbackParameters,
)
from solidworks_mcp.adapters.solidworks.tree_edits import SolidWorksTreeEditsMixin

from .appearance_fakes import Harness


@pytest.fixture(autouse=True)
def plain_com(monkeypatch: pytest.MonkeyPatch) -> None:
    """No flagging."""
    monkeypatch.setattr(sw_type_info, "flagged", lambda obj, *_: obj)


class Feature:
    """IFeature in the fake tree."""

    def __init__(self, name: str, model: Model) -> None:
        self.Name, self.model = name, model

    def GetTypeName2(self) -> str:
        return "OriginProfileFeature" if self.Name == "Origin" else "Feature"

    def IsRolledBack(self) -> bool:
        return self.model.names().index(self.Name) >= self.model.bar

    def Select2(self, append: bool, mark: int) -> bool:
        self.model.selected = [*(self.model.selected if append else []), self]
        return True

    def GetSpecificFeature2(self) -> Any:
        return SimpleNamespace(GetFeatures=lambda: tuple(self.model.selected))


class Model:
    """A part with a plane, a boss, a cut and a fillet."""

    def __init__(self) -> None:
        self.features = [
            Feature(n, self)
            for n in ("Right", "Boss", "Cut", "Fillet", "F___EndTag___")
        ]
        self.bar = 9
        self.selected: list[Feature] = []
        self.allowed = True
        self.rebuilds = [True, True]
        self.calls: list[Any] = []
        self.Extension = SimpleNamespace(ReorderFeature2=self._reorder)
        self.FeatureManager = SimpleNamespace(
            GetFeatures=lambda top: tuple(self.features),
            EditRollback=self._roll,
            InsertFeatureTreeFolder2=self._folder,
        )

    def names(self) -> list[str]:
        return [feature.Name for feature in self.features]

    def ForceRebuild3(self, top: bool) -> bool:
        return self.rebuilds.pop(0) if self.rebuilds else True

    def ClearSelection2(self, everything: bool) -> None:
        self.calls.append("cleared")

    def _reorder(self, name: str, target: str, where: int) -> bool:
        if self.allowed:
            moved = self.features.pop(self.names().index(name))
            self.features.insert(self.names().index(target) + (where == 3), moved)
        return self.allowed

    def _roll(self, where: int, name: str) -> bool:
        self.calls.append((where, name))
        self.bar = self.names().index(name) + (where == 4) if name else 9
        return self.allowed

    def _folder(self, kind: int) -> Any:
        return Feature("Folder1", self) if self.allowed and kind == 2 else None


class Tree(SolidWorksTreeEditsMixin, Harness):
    """The mixin on the fake tree."""


@pytest.mark.asyncio
async def test_a_feature_moved() -> None:
    tree = Tree(Model())

    first = await tree.move_feature(
        MoveFeatureParameters(name="Fillet", target="Cut", before=True)
    )
    back = await tree.move_feature(MoveFeatureParameters(name="Fillet", target="Cut"))

    assert first.data == {"name": "Fillet", "order": ["Right", "Boss", "Fillet", "Cut"]}
    assert back.data is not None
    assert back.data["order"] == ["Right", "Boss", "Cut", "Fillet"]


@pytest.mark.asyncio
async def test_a_move_that_breaks_the_part_is_put_back() -> None:
    model = Model()
    model.rebuilds = [True, False]

    result = await Tree(model).move_feature(
        MoveFeatureParameters(name="Fillet", target="Boss")
    )

    assert "it was put back" in str(result.error)
    assert model.names()[:4] == ["Right", "Boss", "Cut", "Fillet"]


@pytest.mark.asyncio
async def test_a_part_that_never_rebuilt_may_still_be_reordered() -> None:
    model = Model()
    model.rebuilds = [False, False]

    result = await Tree(model).move_feature(
        MoveFeatureParameters(name="Fillet", target="Boss")
    )

    assert result.is_success


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("name", "target", "words"),
    [
        ("Nope", "Cut", "named 'Nope'. The part's features: Right, Boss, Cut, Fillet."),
        ("Cut", "Cut", "the same feature"),
        ("Cut", "Boss", "would not move 'Cut'. A feature stays"),
    ],
)
async def test_moves_refused(name: str, target: str, words: str) -> None:
    model = Model()
    model.allowed = False

    result = await Tree(model).move_feature(
        MoveFeatureParameters(name=name, target=target)
    )

    assert words in str(result.error)


@pytest.mark.asyncio
async def test_a_refusal_lists_only_the_features_after_the_origin() -> None:
    model = Model()
    model.features.insert(1, Feature("Origin", model))
    tree = Tree(model)

    moved = await tree.move_feature(MoveFeatureParameters(name="Nope", target="Cut"))
    rolled = await tree.set_rollback_bar(RollbackParameters(feature="Nope"))
    folder = await tree.create_feature_folder(
        FeatureFolderParameters(name="Holes", features=["Nope"])
    )

    for result in (moved, rolled, folder):
        assert str(result.error).endswith("The part's features: Boss, Cut, Fillet.")


@pytest.mark.asyncio
async def test_the_rollback_bar() -> None:
    model = Model()
    tree = Tree(model)

    after = await tree.set_rollback_bar(RollbackParameters(feature="Boss"))
    before = await tree.set_rollback_bar(
        RollbackParameters(feature="Boss", before=True)
    )
    end = await tree.set_rollback_bar(RollbackParameters())

    assert after.data == {"rolled_back": ["Cut", "Fillet"]}
    assert before.data == {"rolled_back": ["Boss", "Cut", "Fillet"]}
    assert end.data == {"rolled_back": []}
    assert model.calls == [(4, "Boss"), (3, "Boss"), (1, "")]


@pytest.mark.asyncio
async def test_a_bar_solidworks_does_not_move() -> None:
    model = Model()
    model.allowed = False

    result = await Tree(model).set_rollback_bar(RollbackParameters(feature="Cut"))

    assert "would not move the rollback bar" in str(result.error)


@pytest.mark.asyncio
async def test_a_folder() -> None:
    model = Model()

    result = await Tree(model).create_feature_folder(
        FeatureFolderParameters(name="Holes", features=["Boss", "Cut"])
    )

    assert result.data == {"name": "Holes", "features": ["Boss", "Cut"]}
    assert model.calls == ["cleared"]


@pytest.mark.asyncio
async def test_a_folder_solidworks_does_not_make() -> None:
    model = Model()
    model.allowed = False

    result = await Tree(model).create_feature_folder(
        FeatureFolderParameters(name="Holes", features=["Boss", "Fillet"])
    )

    assert "made no folder" in str(result.error)
