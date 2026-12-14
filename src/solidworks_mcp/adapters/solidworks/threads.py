"""Modelled threads on SolidWorks (queue item 43): the Thread feature.

Measured on SolidWorks 2026 (design.md of the ``modelled-threads`` change):

- the profiles are ``.SLDLFP`` files in the folder
  ``GetUserPreferenceStringValue(swFileLocationsThreadProfiles)`` names;
  each size is a configuration, read by ``ISldWorks.GetConfigurationNames``
  without opening the file;
- ``IFeatureManager.CreateDefinition(swFmSweepThread)`` gives an
  ``IThreadFeatureData``; after ``InitializeThreadData`` it takes the
  circular ``Edge``, the profile's name as ``Type`` (SolidWorks finds the
  file), a configuration as ``Size``, ``ThreadMethod`` 0 (cut),
  ``EndCondition`` 0 (blind) and ``BlindDepth`` in metres;
  ``CreateFeature`` makes "Thread1". A size the profile doesn't hold is
  built on its nearest size with ``DiameterOverride``/``Diameter`` and
  ``PitchOverride``/``Pitch`` (metres) set (#288).

The thread is judged by the volume (``_measured``, direction -1): one that
cuts nothing is deleted and fails.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

from ...exceptions import InputRefused
from .. import runout_rules, sw_type_info
from .. import thread_rules as rules
from ..base import AdapterResult, AdapterResultStatus, ThreadParameters
from ..entity_ids import Pick, pick_name
from . import hole_library
from . import sw_folders as _sw_folders
from .edge_circles import circle_params, rim_params
from .features import _PICK_TOLERANCE_M, _BodyEntityPicker
from .thread_runout import SolidWorksThreadRunoutMixin, main_plane

#: ``swUserPreferenceStringValue_e.swFileLocationsThreadProfiles``.
_THREAD_PROFILES_FOLDER = 107
#: ``swFeatureNameID_e.swFmSweepThread``.
_SWEEP_THREAD = 87
#: ``swThreadMethod_e.swThreadMethod_Cut``.
_CUT = 0
#: ``swThreadEndCondition_e.swThreadEndCondition_Blind``.
_BLIND = 0
_PROFILE_SUFFIX = ".sldlfp"


class SolidWorksThreadsMixin(SolidWorksThreadRunoutMixin):
    """``list_thread_sizes`` and ``create_thread`` on SolidWorks."""

    def _profile_path(self, profile: str) -> Path:
        """The profile's file, in the folder SolidWorks names for them.

        Raises:
            RuntimeError: SolidWorks names no folder holding the profile.
        """
        adapter: Any = self
        folders = _sw_folders.search_folders(
            adapter,
            _THREAD_PROFILES_FOLDER,
            _sw_folders.data_defaults(adapter, "Thread Profiles"),
        )
        for folder in folders:
            for candidate in Path(folder).glob("*"):
                if candidate.name.lower() == profile.lower() + _PROFILE_SUFFIX:
                    return candidate
        setting = ";".join(_sw_folders.configured(adapter, _THREAD_PROFILES_FOLDER))
        raise RuntimeError(
            f"SolidWorks names no thread profile '{profile}' (Tools > Options > "
            f"File Locations > Thread Profiles: '{setting}'; searched: "
            f"{'; '.join(folders) or 'no folder that exists'})."
        )

    def _profile_sizes(self, standard: str, kind: str) -> list[str]:
        """The sizes (configurations) of a standard's die or tap profile."""
        adapter: Any = self
        path = self._profile_path(rules.PROFILES[(standard, kind)])
        names = adapter._attempt(lambda: adapter.swApp.GetConfigurationNames(str(path)))
        if not isinstance(names, (list, tuple)) or not names:
            raise RuntimeError(f"SolidWorks read no sizes from {path}.")
        return [str(name) for name in names]

    def _coarse_pitches(self, standard: str) -> dict[float, float]:
        """Metric coarse pitches from the installed Hole Wizard library.

        Empty for inch, or when the library can't be read; the size list
        then decides coarse and fine by itself.
        """
        adapter: Any = self
        if standard != "metric":
            return {}
        rows = adapter._attempt(
            lambda: hole_library.find_library().size_rows("iso", "DATA_HW_TappedHole"),
            default=[],
        )
        return rules.coarse_from_hole_rows(rows or [])

    def _edge_at(self, point: list[float]) -> Any:
        """The edge through ``point`` (mm), however the part is turned.

        SolidWorks's own pick looks along the view: from below, a point on a
        hole's far rim gave the near one (measured on 2026).

        Raises:
            InputRefused: No edge at the point.
        """
        adapter: Any = self
        adapter._attempt(lambda: adapter.currentModel.ForceRebuild3(True))
        x, y, z = (float(v) / 1000.0 for v in point)
        nearest = _BodyEntityPicker(adapter).nearest("GetEdges", (x, y, z))
        if nearest is None or nearest[1] > _PICK_TOLERANCE_M:
            raise InputRefused(
                f"No edge at {list(point)} mm; give a point on the circular "
                "edge where the thread starts."
            )
        return nearest[0]

    def _circular_edge_at(self, pick: Pick) -> tuple[Any, float]:
        """The circular edge at a point (mm) or with an id, and its diameter (mm).

        Raises:
            InputRefused: No such edge, one that isn't a circle, or a rim
                SolidWorks stores as another curve: its Thread feature makes
                nothing from one, however it is set (measured on 2026).
        """
        adapter: Any = self
        edge = sw_type_info.flagged(
            adapter.entity_by_id(pick, "edge")
            if isinstance(pick, str)
            else self._edge_at(pick),
            "IEdge",
        )
        circle = adapter._attempt(lambda: circle_params(adapter, edge))
        if not circle and adapter._attempt(lambda: rim_params(adapter, edge)):
            raise InputRefused(
                f"SolidWorks can't start a thread at {pick_name(pick)}: it stores "
                "that rim as a general curve. Start from the cylinder's other rim; "
                "list_edges gives its id, without `fitted`."
            )
        if not circle:
            raise InputRefused(
                f"The edge at {pick_name(pick)} is not a circle; a thread starts "
                "at a cylinder's circular edge."
            )
        return edge, round(circle[6] * 2000.0, 4)

    async def list_thread_sizes(self, standard: str) -> AdapterResult[dict[str, Any]]:
        """The sizes SolidWorks's die profile holds for a standard.

        Args:
            standard: ``metric`` or ``inch``.

        Returns:
            AdapterResult[dict[str, Any]]: ``standard``, ``profile``,
            ``sizes`` (see :func:`..thread_rules.size_table`), ``count`` and
            ``runout_basis``.
        """
        adapter: Any = self

        def read() -> dict[str, Any]:
            if standard not in rules.STANDARDS:
                raise InputRefused(
                    f"standard must be one of {', '.join(rules.STANDARDS)}."
                )
            sizes = rules.size_table(
                self._profile_sizes(standard, "external"),
                self._coarse_pitches(standard),
            )
            return {
                "standard": standard,
                "profile": rules.PROFILES[(standard, "external")],
                "sizes": sizes,
                "count": len(sizes),
                "runout_basis": rules.RUNOUT_BASIS[standard],
            }

        return cast(
            AdapterResult[dict[str, Any]],
            adapter._handle_com_operation("list_thread_sizes", read),
        )

    async def create_thread(
        self, params: ThreadParameters
    ) -> AdapterResult[dict[str, Any]]:
        """A modelled thread, cut by SolidWorks's Thread feature, measured.

        Args:
            params: The kind, standard, size, edge, length and hand.

        Returns:
            AdapterResult[dict[str, Any]]: ``name``, the size, pitch, depth,
            runout and edge diameter, plus the volume before, after and its
            change (``_measured``).
        """
        adapter: Any = self
        if not adapter.currentModel:
            return AdapterResult(
                status=AdapterResultStatus.ERROR, error="No active model"
            )

        def build() -> dict[str, Any]:
            rules.check_inputs(params)
            runout_rules.check_runout(params)
            profile = rules.PROFILES[(params.standard, params.kind)]
            resolved = rules.resolve_size(
                self._profile_sizes(params.standard, params.kind), params.size
            )
            size = resolved.size
            edge, diameter = self._circular_edge_at(params.edge_point)
            rules.check_diameter(size, params.kind, diameter)
            # The edge is replaced by the thread's cut, so its axis is read now.
            start_axis = self._thread_axis(edge)
            cut = None
            if params.runout.startswith("undercut"):
                cut = runout_rules.undercut(
                    size.pitch_mm, size.diameter_mm, params.runout
                )
                runout_rules.check_width(cut, params.length)
            if cut is not None or params.lead_in:
                main_plane(*start_axis)
            model = adapter.currentModel
            manager = sw_type_info.flagged(model.FeatureManager, "IFeatureManager")
            data = sw_type_info.flagged(
                manager.CreateDefinition(_SWEEP_THREAD), "IThreadFeatureData"
            )
            data.InitializeThreadData()
            data.Edge = edge
            data.Type = profile
            data.Size = resolved.base.size
            if resolved.overridden:
                # A size the profile doesn't hold (#288): its nearest size,
                # with the diameter and pitch set, in metres.
                data.DiameterOverride = True
                data.Diameter = size.diameter_mm / 1000.0
                data.PitchOverride = True
                data.Pitch = size.pitch_mm / 1000.0
            data.ThreadMethod = _CUT
            data.EndCondition = _BLIND
            data.BlindDepth = params.length / 1000.0
            data.RightHanded = params.hand == "right"
            # Start outside the part, the groove running out through the end
            # face; the length is kept from the edge (design.md 16).
            data.Offset = True
            data.OffsetDistance = rules.START_OUTSIDE_PITCHES * size.pitch_mm / 1000.0
            data.ReverseOffset = True
            data.MaintainThreadLength = True
            feature = manager.CreateFeature(data)
            if feature is None:
                raise RuntimeError(
                    f"SolidWorks made no thread ({profile} {size.size} on the "
                    f"{diameter:g} mm edge)."
                )
            entry = rules.size_entry(size, "")
            # Into the thread from its start, read while its end face is whole.
            inward = (
                (start_axis[0], self._end_face(feature, *start_axis)[1])
                if params.lead_in
                else start_axis
            )
            runout = self._runout(feature, start_axis, size, params, diameter, cut)
            lead = None
            if params.lead_in and not (runout or {}).get("error"):
                lead = self._step(
                    lambda: self._lead_in(
                        inward,
                        runout_rules.lead_in(size.pitch_mm, size.diameter_mm),
                        size.diameter_mm,
                    )
                )
            return {
                "runout": runout,
                "lead_in": lead,
                "name": str(sw_type_info.flagged(feature, "IFeature").Name),
                "kind": params.kind,
                "standard": params.standard,
                "profile": profile,
                "size": size.size,
                "override": resolved.override(),
                "pitch_mm": size.pitch_mm,
                "basic_depth_mm": entry["basic_depth_mm"],
                "runout_mm": entry["runout_mm"],
                "runout_basis": rules.RUNOUT_BASIS[params.standard],
                "length_mm": params.length,
                "hand": params.hand,
                "edge_diameter_mm": diameter,
                "turns": round(params.length / size.pitch_mm, 2),
            }

        result = cast(
            AdapterResult[dict[str, Any]],
            await adapter._measured("create_thread", build, direction=-1),
        )
        data = result.data or {}
        ends = [data.get("runout") or {}, data.get("lead_in") or {}]
        failed = [end["error"] for end in ends if end.get("error")]
        if not failed:
            return result
        # A runout or lead-in failed: the thread goes too, so nothing
        # half-made stays.
        made = [name for end in ends for name in end.get("features", [])]
        for name in [*reversed(made), data["name"]]:
            await adapter.delete_feature(name)
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error=f"{failed[0]} The thread was removed again.",
        )

    def _runout(
        self,
        feature: Any,
        start_axis: tuple[list[float], list[float]],
        size: rules.ThreadSize,
        params: ThreadParameters,
        diameter: float,
        cut: runout_rules.Undercut | None,
    ) -> dict[str, Any] | None:
        """End the thread as ``params.runout`` asks, measured on its own.

        Returns:
            dict[str, Any] | None: None for ``none``; else the runout's
            dimensions, the features it made and ``volume_change`` (mm³), or
            ``error`` when SolidWorks built nothing.
        """
        if params.runout == "none":
            return None
        if cut is None:
            return self._step(
                lambda: self._fade(
                    feature, start_axis, size.pitch_mm, params.kind, diameter
                )
            )
        return self._step(
            lambda: self._undercut(
                feature, start_axis, cut, size.diameter_mm, params.length
            )
        )

    def _step(self, make: Callable[[], dict[str, Any]]) -> dict[str, Any]:
        """Make one end of the thread, measured on its own.

        Returns:
            dict[str, Any]: What ``make`` returned, with ``volume_change``
            (mm³) when the volume could be read before and after.
        """
        before = self._volume_now()
        made = make()
        after = self._volume_now()
        if before is not None and after is not None:
            made["volume_change"] = round(after - before, 4)
        return made
