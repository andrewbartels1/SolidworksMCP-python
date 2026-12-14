"""Thread profiles on SolidWorks: finding them, and adding a size (#288).

Measured on SolidWorks 2027 SP0, 2026-12-14 (design.md of the
``thread-size-profiles`` change):

- each profile (``Metric Die``, ``Metric Tap``, ``Inch Die``, ``Inch Tap``)
  is a part with a design table; each size is a configuration of its
  ``ThreadProfile`` sketch (``Pitch``, ``Profile_Land``, ``Profile_Height``,
  ``Profile_Angle``). There is no diameter: the thread takes the edge's;
- a configuration added with ``AddConfiguration2`` and sized with
  ``SetSystemValue3`` for that configuration stays after saving;
- saving a shipped profile in place asks "Older version file ... Do you
  still want to save?" and blocks; opening it read-only and ``SaveAs3`` to a
  new file, silent, asks nothing.

So a size is added to the server's own profile, ``<profile> (MCP).SLDLFP``,
beside SolidWorks's in the folder that holds it. SolidWorks finds it by name,
no option is changed, and SolidWorks's own file is never written.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, cast

from ...exceptions import InputRefused
from .. import sw_type_info
from .. import thread_rules as rules
from ..base import AdapterResult, AdapterResultStatus
from . import sw_folders as _sw_folders

#: ``swUserPreferenceStringValue_e.swFileLocationsThreadProfiles``.
_THREAD_PROFILES_FOLDER = 107
_PROFILE_SUFFIX = ".sldlfp"
#: ``swDocumentTypes_e.swDocPART``.
_PART = 1
#: ``swOpenDocOptions_Silent | swOpenDocOptions_ReadOnly``.
_SILENT_READ_ONLY = 1 | 2
#: ``swSaveAsVersion_e.swSaveAsCurrentVersion``.
_CURRENT_VERSION = 0
#: ``swSaveAsOptions_e.swSaveAsOptions_Silent``.
_SILENT = 1


def _byref_int() -> Any:
    """A pass-by-reference int for ``OpenDoc6``'s errors and warnings."""
    import pythoncom
    import win32com.client

    return win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)


class SolidWorksThreadProfilesMixin:
    """The thread profiles' files and ``add_thread_size``."""

    def _profile_folders(self) -> list[str]:
        """The Thread Profiles folders that exist, SolidWorks's setting first."""
        adapter: Any = self
        return _sw_folders.search_folders(
            adapter,
            _THREAD_PROFILES_FOLDER,
            _sw_folders.data_defaults(adapter, "Thread Profiles"),
        )

    def _find_profile(self, profile: str) -> Path | None:
        """The profile's file, or None if no folder holds it."""
        for folder in self._profile_folders():
            for candidate in Path(folder).glob("*"):
                if candidate.name.lower() == profile.lower() + _PROFILE_SUFFIX:
                    return candidate
        return None

    def _profile_path(self, profile: str) -> Path:
        """The profile's file, in the folder SolidWorks names for them.

        Raises:
            RuntimeError: SolidWorks names no folder holding the profile.
        """
        adapter: Any = self
        found = self._find_profile(profile)
        if found is not None:
            return found
        setting = ";".join(_sw_folders.configured(adapter, _THREAD_PROFILES_FOLDER))
        raise RuntimeError(
            f"SolidWorks names no thread profile '{profile}' (Tools > Options > "
            f"File Locations > Thread Profiles: '{setting}'; searched: "
            f"{'; '.join(self._profile_folders()) or 'no folder that exists'})."
        )

    def _sizes_in(self, path: Path) -> list[str]:
        """The sizes (configurations) a profile file holds."""
        adapter: Any = self
        names = adapter._attempt(lambda: adapter.swApp.GetConfigurationNames(str(path)))
        if not isinstance(names, (list, tuple)) or not names:
            raise RuntimeError(f"SolidWorks read no sizes from {path}.")
        return [str(name) for name in names]

    def _added_sizes(self, profile: str) -> list[str]:
        """The sizes added to the server's copy of ``profile``; none if no copy.

        The copy also holds every size of SolidWorks's profile it was made
        from; those are left out.
        """
        found = self._find_profile(profile + rules.ADDED_SUFFIX)
        if found is None:
            return []
        shipped = set(self._sizes_in(self._profile_path(profile)))
        return [size for size in self._sizes_in(found) if size not in shipped]

    async def add_thread_size(
        self, standard: str, size: str
    ) -> AdapterResult[dict[str, Any]]:
        """Add a size to the server's own die and tap profiles.

        Args:
            standard: ``metric`` or ``inch``.
            size: The size as diameter and pitch, e.g. ``M1x0.25``.

        Returns:
            AdapterResult[dict[str, Any]]: ``size``, ``diameter_mm``,
            ``pitch_mm`` and ``profiles``: per kind, the file, whether it
            was added or already there, and the sketch's lengths.
        """
        adapter: Any = self
        checked = adapter._handle_com_operation(
            "add_thread_size", lambda: self._check_new_size(standard, size)
        )
        if not checked.is_success:
            return cast(AdapterResult[dict[str, Any]], checked)
        wanted, plans = checked.data
        profiles = []
        for kind, source, target in plans:
            done = await self._add_to_profile(kind, wanted, source, target)
            if not done.is_success:
                return done
            profiles.append(done.data)
        return AdapterResult(
            status=AdapterResultStatus.SUCCESS,
            data={
                "standard": standard,
                "size": wanted.size,
                "diameter_mm": wanted.diameter_mm,
                "pitch_mm": wanted.pitch_mm,
                "profiles": profiles,
            },
        )

    def _check_new_size(
        self, standard: str, size: str
    ) -> tuple[rules.ThreadSize, list[tuple[str, Path, Path]]]:
        """Refuse before anything is written; else what to copy where.

        Raises:
            InputRefused: The standard, the size's form, its pitch, a size
                SolidWorks holds, or a folder that can't be written.
        """
        if standard not in rules.STANDARDS:
            raise InputRefused(f"standard must be one of {', '.join(rules.STANDARDS)}.")
        wanted = rules.added_size(standard, size)
        plans = []
        for kind in ("external", "internal"):
            profile = rules.PROFILES[(standard, kind)]
            source = self._profile_path(profile)
            held = [s for n in self._sizes_in(source) if (s := rules.parse_size(n))]
            if any(rules.same_size(s, wanted) for s in held):
                raise InputRefused(
                    f"SolidWorks's {profile} profile already holds {wanted.size}; "
                    "create_thread takes it as it is."
                )
            if not os.access(source.parent, os.W_OK):
                raise InputRefused(
                    f"Can't write to {source.parent}, where SolidWorks keeps its "
                    "thread profiles, so no size can be added there."
                )
            target = source.with_name(profile + rules.ADDED_SUFFIX + source.suffix)
            plans.append((kind, source, target))
        return wanted, plans

    async def _add_to_profile(
        self, kind: str, wanted: rules.ThreadSize, source: Path, target: Path
    ) -> AdapterResult[dict[str, Any]]:
        """Add ``wanted`` to ``target``, made from ``source`` the first time.

        The file read (the copy, or SolidWorks's profile the first time) is
        opened read-only and saved under a temporary name, silently; only
        then does that file replace ``target``. So nothing is saved over a
        profile, and a failure leaves the old copy whole.
        """
        adapter: Any = self
        entry: dict[str, Any] = {"kind": kind, "file": str(target)}
        start = target if target.exists() else source
        if start == target and wanted.size in self._sizes_in(target):
            return AdapterResult(
                status=AdapterResultStatus.SUCCESS, data={**entry, "added": False}
            )
        lengths = rules.profile_dimensions(wanted.pitch_mm, kind)
        saving = target.with_name("~" + target.name)
        previous = adapter.currentModel
        opened = adapter._handle_com_operation(
            "open_thread_profile", lambda: self._open_profile(start)
        )
        if not opened.is_success:
            adapter._handle_com_operation(
                "close_thread_profile", lambda: self._close_profile(start)
            )
            adapter.currentModel = previous
            return cast(AdapterResult[dict[str, Any]], opened)
        steps = [
            await adapter.create_configuration(wanted.size, activate=True),
            *[
                await adapter.set_dimension(f"{name}@ThreadProfile", mm, [wanted.size])
                for name, mm in lengths.items()
            ],
        ]
        failed = next((step for step in steps if not step.is_success), None)
        saved = (
            failed
            if failed is not None
            else adapter._handle_com_operation(
                "save_thread_profile", lambda: self._save_profile(saving)
            )
        )
        adapter._handle_com_operation(
            "close_thread_profile", lambda: self._close_profile(start, saving)
        )
        adapter.currentModel = previous
        if not saved.is_success:
            saving.unlink(missing_ok=True)
            return AdapterResult(
                status=AdapterResultStatus.ERROR,
                error=f"Could not add {wanted.size} to {target.name}: {saved.error}",
            )
        os.replace(saving, target)
        return AdapterResult(
            status=AdapterResultStatus.SUCCESS,
            data={**entry, "added": True, "dimensions_mm": lengths},
        )

    def _open_profile(self, path: Path) -> bool:
        """Open a profile read-only and silently, as the adapter's model.

        Raises:
            RuntimeError: SolidWorks opened nothing, or a dimension is missing.
        """
        adapter: Any = self
        errors, warnings = _byref_int(), _byref_int()
        model = adapter.swApp.OpenDoc6(
            str(path), _PART, _SILENT_READ_ONLY, "", errors, warnings
        )
        if model is None:
            raise RuntimeError(
                f"SolidWorks didn't open {path.name} (error {errors.value})."
            )
        sw_type_info.flag_doc(model, _PART)
        adapter.currentModel = model
        missing = [
            name
            for name in rules.PROFILE_DIMENSIONS
            if model.Parameter(f"{name}@ThreadProfile") is None
        ]
        if missing:
            raise RuntimeError(
                f"{path.name} has no {', '.join(missing)} in its ThreadProfile "
                "sketch, so a size can't be added to it."
            )
        return True

    def _save_profile(self, path: Path) -> bool:
        """Save the open profile as ``path``, silently.

        Raises:
            RuntimeError: SolidWorks wrote nothing.
        """
        adapter: Any = self
        adapter.currentModel.SaveAs3(str(path), _CURRENT_VERSION, _SILENT)
        if not path.exists():
            raise RuntimeError(f"SolidWorks wrote no {path.name}.")
        return True

    def _close_profile(self, *paths: Path) -> bool:
        """Close the profile, under whichever name it has now."""
        adapter: Any = self
        for path in paths:
            adapter._attempt(lambda path=path: adapter.swApp.CloseDoc(str(path)))
        return True
