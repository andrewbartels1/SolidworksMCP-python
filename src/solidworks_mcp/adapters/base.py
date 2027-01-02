"""Base adapter interface for SolidWorks integration.

Defines the common interface that all SolidWorks adapters must implement, following the
adapter pattern from the original TypeScript implementation.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from .entity_ids import Pick


class AdapterHealth(BaseModel):
    """Health status information for adapters.

    Attributes:
        average_response_time (float): The average response time value.
        connection_status (str): The connection status value.
        error_count (int): The error count value.
        healthy (bool): The healthy value.
        last_check (datetime): The last check value.
        metrics (dict[str, Any] | None): The metrics value.
        success_count (int): The success count value.
    """

    healthy: bool
    last_check: datetime
    error_count: int
    success_count: int
    average_response_time: float
    connection_status: str
    metrics: dict[str, Any] | None = None

    def __getitem__(self, key: str) -> Any:
        """Build internal getitem.

        Args:
            key (str): The key value.

        Returns:
            Any: The result produced by the operation.
        """
        if key == "status":
            return "healthy" if self.healthy else "unhealthy"
        if key == "connected":
            return self.connection_status == "connected"
        if key == "adapter_type":
            return (self.metrics or {}).get("adapter_type")
        if key == "version":
            return (self.metrics or {}).get("version", "mock-1.0")
        if key == "uptime":
            return (self.metrics or {}).get("uptime", 0.0)
        return self.model_dump().get(key)

    def __contains__(self, key: str) -> bool:
        """Build internal contains.

        Args:
            key (str): The key value.

        Returns:
            bool: True if contains, otherwise False.
        """
        legacy_keys = {"status", "connected", "adapter_type", "version", "uptime"}
        if key in legacy_keys:
            return True
        return key in self.model_dump()


class AdapterResultStatus(StrEnum):
    """Result status for adapter operations.

    Attributes:
        ERROR (Any): The error value.
        SUCCESS (Any): The success value.
        TIMEOUT (Any): The timeout value.
        WARNING (Any): The warning value.
    """

    SUCCESS = "success"
    ERROR = "error"
    WARNING = "warning"
    TIMEOUT = "timeout"


@dataclass
class AdapterResult[T]:
    """Result wrapper for adapter operations.

    Attributes:
        data (T | None): The data value.
        error (str | None): The error value.
        execution_time (float | None): The execution time value.
        metadata (dict[str, Any] | None): The metadata value.
        refused (bool): The adapter refused an input (``InputRefused``).
        status (AdapterResultStatus): The status value.
    """

    status: AdapterResultStatus
    data: T | None = None
    error: str | None = None
    execution_time: float | None = None
    metadata: dict[str, Any] | None = None
    refused: bool = False

    @property
    def is_success(self) -> bool:
        """Check if operation was successful.

        Returns:
            bool: True if success, otherwise False.
        """
        return self.status == AdapterResultStatus.SUCCESS

    @property
    def is_error(self) -> bool:
        """Check if operation had an error.

        Returns:
            bool: True if error, otherwise False.
        """
        return self.status == AdapterResultStatus.ERROR


# SolidWorks data models
class SolidWorksModel(BaseModel):
    """SolidWorks model information.

    Attributes:
        configuration (str | None): The configuration value.
        is_active (bool): The is active value.
        name (str): The name value.
        path (str): The path value.
        properties (dict[str, Any] | None): The properties value.
        type (str): The type value.
    """

    path: str
    name: str
    type: str  # "Part", "Assembly", "Drawing"
    is_active: bool
    configuration: str | None = None
    properties: dict[str, Any] | None = None

    def __getitem__(self, key: str) -> Any:
        """Build internal getitem.

        Args:
            key (str): The key value.

        Returns:
            Any: The result produced by the operation.
        """
        if key == "title":
            return self.name
        if key == "units":
            return (self.properties or {}).get("units")
        return self.model_dump().get(key)


class SolidWorksFeature(BaseModel):
    """SolidWorks feature information.

    Attributes:
        id (str | None): The id value.
        name (str): The name value.
        parameters (dict[str, Any] | None): The parameters value.
        parent (str | None): The parent value.
        properties (dict[str, Any] | None): The properties value.
        type (str): The type value.
    """

    name: str
    type: str
    id: str | None = None
    parent: str | None = None
    properties: dict[str, Any] | None = None
    parameters: dict[str, Any] | None = None

    def __getitem__(self, key: str) -> Any:
        """Build internal getitem.

        Args:
            key (str): The key value.

        Returns:
            Any: The result produced by the operation.
        """
        if self.parameters and key in self.parameters:
            return self.parameters.get(key)
        return self.model_dump().get(key)


class ExtrusionParameters(BaseModel):
    """Parameters for extrusion operations.

    Attributes:
        auto_select (bool): The auto select value.
        both_directions (bool): The both directions value.
        depth (float): The depth value.
        draft_angle (float): The draft angle value.
        end_condition (str): The end condition value.
        feature_scope (bool): The feature scope value.
        merge_result (bool): The merge result value.
        reverse_direction (bool): The reverse direction value.
        sketch_name (str | None): Explicit sketch to operate on. When set,
            callers (e.g. create_cut_extrude) must select exactly this
            sketch and fail with a clear error if it doesn't exist rather
            than silently falling back to some other sketch.
        thin_feature (bool): The thin feature value.
        thin_thickness (float | None): The thin thickness value.
        thin_side (str): Which side of the sketch a thin wall grows on:
            ``one_side``, ``other_side`` or ``mid_plane``.
        up_to_surface (str | None): The up to surface value.
    """

    depth: float
    draft_angle: float = 0.0
    reverse_direction: bool = False
    both_directions: bool = False
    thin_feature: bool = False
    thin_thickness: float | None = None
    thin_side: str = "one_side"
    auto_fillet_corners: bool = False
    fillet_corners_radius: float = 0.0
    end_condition: str = "Blind"
    up_to_surface: str | None = None
    merge_result: bool = True
    feature_scope: bool = False
    auto_select: bool = True
    sketch_name: str | None = None


class RevolveParameters(BaseModel):
    """Parameters for revolve operations.

    Attributes:
        angle (float): The angle value.
        both_directions (bool): The both directions value.
        merge_result (bool): The merge result value.
        reverse_direction (bool): The reverse direction value.
        thin_feature (bool): The thin feature value.
        thin_thickness (float | None): The thin thickness value.
        sketch_name (str | None): The sketch to revolve, by its tree name;
            ``None`` for the sketch closed last.
        axis_entity (str | None): The axis to revolve about: a sketch line's
            id (``add_centerline``) or a reference axis by its tree name;
            ``None`` for the sketch's own centreline.
    """

    angle: float
    reverse_direction: bool = False
    both_directions: bool = False
    thin_feature: bool = False
    thin_thickness: float | None = None
    merge_result: bool = True
    sketch_name: str | None = None
    axis_entity: str | None = None


class SweepParameters(BaseModel):
    """Parameters for a sweep that adds material, or (``create_cut_sweep``) removes it.

    The profile is, in order of preference: a circle of
    ``circular_profile_diameter``, the sketch named ``profile``, or the
    sketch closed last that isn't the path.

    Attributes:
        path (str): The path: a sketch, or a curve such as a helix.
        profile (str | None): The profile sketch's name.
        circular_profile_diameter (float | None): Sweep a circle this wide,
            mm, with no profile sketch.
        twist_along_path (bool): Twist the profile at a constant rate.
        twist_angle (float): The twist, degrees.
        merge_result (bool): Merge with the existing bodies (not used by a
            cut).
    """

    path: str
    profile: str | None = None
    circular_profile_diameter: float | None = None
    twist_along_path: bool = False
    twist_angle: float = 0.0
    merge_result: bool = True


class HelixParameters(BaseModel):
    """Parameters for a helix, or a flat spiral, on a sketch holding one circle.

    Two of ``height``, ``pitch`` and ``revolutions`` define it, as
    ``defined_by`` names (``spiral`` takes pitch and revolutions). Lengths
    are mm and angles degrees.

    Attributes:
        sketch (str): The base sketch: exactly one circle.
        defined_by (str): ``height_and_pitch``, ``height_and_revolutions``,
            ``pitch_and_revolutions`` or ``spiral``.
        height (float | None): The height, mm.
        pitch (float | None): The distance between turns, mm.
        revolutions (float | None): The number of turns.
        clockwise (bool): Wind clockwise.
        reverse (bool): Grow from the other side of the sketch.
        start_angle (float): Where on the circle it starts, degrees.
        taper_angle (float | None): A taper, degrees; none for straight.
        taper_outward (bool): The taper widens rather than narrows.
    """

    sketch: str
    defined_by: str = "height_and_pitch"
    height: float | None = None
    pitch: float | None = None
    revolutions: float | None = None
    clockwise: bool = False
    reverse: bool = False
    start_angle: float = 0.0
    taper_angle: float | None = None
    taper_outward: bool = False


class CombineBodiesParameters(BaseModel):
    """Combine a main body with tool bodies: add, subtract or keep the common.

    Attributes:
        operation (str): ``add``, ``subtract`` or ``common``.
        main_body (str): The body the others are combined into.
        tool_bodies (list[str]): The bodies added to, subtracted from or
            intersected with the main body; they are consumed.
    """

    operation: str
    main_body: str
    tool_bodies: list[str]


class SplitBodyParameters(BaseModel):
    """Split a part's bodies with a plane or a sketch.

    Every body the tool crosses is split, as in SolidWorks.

    Attributes:
        tool (str): The plane or sketch that cuts the bodies.
    """

    tool: str


class MoveCopyBodyParameters(BaseModel):
    """Move bodies, or copy them, by a translation and a rotation.

    Attributes:
        bodies (list[str]): The bodies to move or copy.
        translate (list[float]): ``[x, y, z]``, mm.
        rotate (list[float]): ``[x, y, z]`` about ``rotation_point``, degrees.
        rotation_point (list[float]): ``[x, y, z]``, mm.
        as_copy (bool): Copy the bodies instead of moving them.
        copies (int): How many copies, when ``as_copy``.
    """

    bodies: list[str]
    translate: list[float] = [0.0, 0.0, 0.0]
    rotate: list[float] = [0.0, 0.0, 0.0]
    rotation_point: list[float] = [0.0, 0.0, 0.0]
    as_copy: bool = False
    copies: int = 1


class DeleteBodiesParameters(BaseModel):
    """Delete bodies, or keep only them.

    Attributes:
        bodies (list[str]): The bodies named.
        keep (bool): Keep the named bodies and delete the rest.
    """

    bodies: list[str]
    keep: bool = False


class ScaleBodyParameters(BaseModel):
    """Scale bodies, uniformly or per axis.

    Attributes:
        scale (float | None): One factor for every axis.
        scale_xyz (list[float] | None): ``[x, y, z]`` factors.
        about (str): ``centroid`` or ``origin``.
        bodies (list[str] | None): The bodies to scale; all when None.
    """

    scale: float | None = None
    scale_xyz: list[float] | None = None
    about: str = "centroid"
    bodies: list[str] | None = None


class ListFacesParameters(BaseModel):
    """Which of the part's faces to list.

    Attributes:
        body (str | None): Only this body's, as ``list_bodies`` names it.
        type (str | None): Only this type (``topology_rules.FACE_TYPES``).
        side (str | None): Only flat faces facing this side, e.g. ``top``.
        limit (int): How many to list at most.
    """

    body: str | None = None
    type: str | None = None
    side: str | None = None
    limit: int = 200


class ListEdgesParameters(BaseModel):
    """Which of the part's edges to list.

    Attributes:
        face (str | None): Only the edges of the face with this id.
        curve (str | None): Only this type (``topology_rules.CURVE_TYPES``).
        convexity (str | None): ``convex``, ``concave`` or ``smooth``.
        limit (int): How many to list at most.
    """

    face: str | None = None
    curve: str | None = None
    convexity: str | None = None
    limit: int = 200


class ParabolaParameters(BaseModel):
    """A parabola in the open sketch, each point ``[x, y]`` in sketch mm.

    Attributes:
        focus (list[float]): Its focus.
        vertex (list[float]): Its vertex.
        start (list[float]): One end.
        end (list[float]): The other end.
    """

    focus: list[float]
    vertex: list[float]
    start: list[float]
    end: list[float]


class EquationCurveParameters(BaseModel):
    """A curve in the open sketch given by two expressions in ``t``.

    Attributes:
        x (str): The x coordinate in sketch mm.
        y (str): The y coordinate in sketch mm.
        t_start (float): Where ``t`` starts.
        t_end (float): Where ``t`` ends.
    """

    x: str
    y: str
    t_start: float
    t_end: float


class CutRevolveParameters(BaseModel):
    """A cut made by turning a closed sketch about an axis.

    Attributes:
        sketch_name (str | None): The sketch; None for the one closed last.
        axis_entity (str | None): A sketch line's id or a reference axis; None for
            the sketch's centreline.
        angle (float): How far, in degrees.
        reverse_direction (bool): The other way.
    """

    sketch_name: str | None = None
    axis_entity: str | None = None
    angle: float = 360.0
    reverse_direction: bool = False


class CutLoftParameters(BaseModel):
    """A cut lofted through closed sketches.

    Attributes:
        profiles (list[str]): The sketches, in order.
        guide_curves (list[str]): Sketches or curves the sides follow.
    """

    profiles: list[str]
    guide_curves: list[str] = []


class DomeParameters(BaseModel):
    """A dome on a face.

    Attributes:
        face_point (Pick): ``[x, y, z]`` mm on the face, or its id.
        height (float): How high, mm.
        concave (bool): Into the part.
        elliptical (bool): Half an ellipsoid.
    """

    face_point: Pick
    height: float
    concave: bool = False
    elliptical: bool = False


class DeleteFacesParameters(BaseModel):
    """Faces to delete.

    Attributes:
        faces (list[str]): Their ids.
        fill (bool): Fill the gap with one face instead of extending those around it.
    """

    faces: list[str]
    fill: bool = False


class ModelViewParameters(BaseModel):
    """How to show the model.

    Attributes:
        orientation (str | None): A standard or saved view.
        display_mode (str | None): A key of ``view_rules.DISPLAY_MODES``.
        zoom_to (list[str]): Ids of faces or edges to fill the window with.
        save_as (str | None): Save the view under this name.
    """

    orientation: str | None = None
    display_mode: str | None = None
    zoom_to: list[str] = []
    save_as: str | None = None


class ModelSectionParameters(BaseModel):
    """Where to show the model cut open.

    Attributes:
        plane (str): The plane to cut at.
        offset (float): How far from it, mm.
        reverse_direction (bool): Hide the other half.
        remove (bool): Show the model whole again.
    """

    plane: str = "Front"
    offset: float = 0.0
    reverse_direction: bool = False
    remove: bool = False


class MotionStudyParameters(BaseModel):
    """A new motion study.

    Attributes:
        name (str): Its name.
        duration_s (float): Its length, seconds.
        gravity (str | None): The assembly axis things fall along, such as ``-y``.
        analysis (bool): Motion Analysis, which needs SolidWorks Motion, rather
            than Basic Motion.
    """

    name: str
    duration_s: float = 1.0
    gravity: str | None = None
    analysis: bool = False


class MotionMotorParameters(BaseModel):
    """A motor in a motion study.

    Attributes:
        study (str): The study.
        component (str): The component it drives.
        face_point (list[float]): A point on its face, mm in the component's coordinates.
        motor_type (Literal): ``rotary`` or ``linear``.
        motion (Literal): ``constant``, ``distance`` or ``oscillating``.
        speed (float | None): rpm or mm/s, for ``constant``.
        distance (float | None): Degrees or mm, for ``distance`` and ``oscillating``.
        start_s (float | None): When a ``distance`` motion starts.
        duration_s (float | None): How long a ``distance`` motion takes.
        frequency_hz (float | None): Swings a second, for ``oscillating``.
        relative_to (str | None): The component the motion is relative to.
    """

    study: str
    component: str
    face_point: list[float]
    motor_type: Literal["rotary", "linear"] = "rotary"
    motion: Literal["constant", "distance", "oscillating"] = "constant"
    speed: float | None = None
    distance: float | None = None
    start_s: float | None = None
    duration_s: float | None = None
    frequency_hz: float | None = None
    relative_to: str | None = None


class MotionRunParameters(BaseModel):
    """A motion study to solve, and what to follow.

    Attributes:
        study (str): The study.
        components (list[str]): The components to follow.
        point (list[float]): The point followed on each, mm in its own coordinates.
        samples (int): The most frames to return for each.
    """

    study: str
    components: list[str]
    point: list[float] = Field(default_factory=lambda: [0.0, 0.0, 0.0])
    samples: int = 20


class MoveFeatureParameters(BaseModel):
    """A feature to move in the tree.

    Attributes:
        name (str): The feature.
        target (str): The feature to put it next to.
        before (bool): Before the target, not after it.
    """

    name: str
    target: str
    before: bool = False


class RollbackParameters(BaseModel):
    """Where the rollback bar goes.

    Attributes:
        feature (str | None): After this feature; None for the end.
        before (bool): Before it instead.
    """

    feature: str | None = None
    before: bool = False


class FeatureFolderParameters(BaseModel):
    """A folder in the feature tree.

    Attributes:
        name (str): Its name.
        features (list[str]): What goes in it.
    """

    name: str
    features: list[str]


class RayParameters(BaseModel):
    """A ray through the part.

    Attributes:
        origin (list[float]): ``[x, y, z]`` mm where it starts.
        direction (list[float]): Which way it goes; any length but zero.
    """

    origin: list[float]
    direction: list[float]


class SelectionParameters(BaseModel):
    """Faces and edges to select.

    Attributes:
        ids (list[str]): Their ids; none clears the selection.
        append (bool): Add to the selection instead of replacing it.
    """

    ids: list[str] = []
    append: bool = False


class PointMarksParameters(BaseModel):
    """What to mark on the part; nothing clears the marks.

    Attributes:
        ids (list[str]): Face and edge ids.
        points (list[list[float]]): ``[x, y, z]`` mm each.
        append (bool): Keep the marks already shown.
    """

    ids: list[str] = []
    points: list[list[float]] = []
    append: bool = False


class AppearanceTarget(BaseModel):
    """What a colour is read from or set on: one of these, or none for the part.

    Attributes:
        feature (str | None): A feature, by its name in the tree.
        body (str | None): A solid body, as ``list_bodies`` names it.
        face_point (list[float] | None): ``[x, y, z]`` mm on a face.
    """

    feature: str | None = None
    body: str | None = None
    face_point: Pick | None = None


class AppearanceParameters(AppearanceTarget):
    """A colour to set on a target, or ``reset`` to remove the target's own.

    Attributes:
        color (list[int] | str | None): ``[r, g, b]`` 0-255 or ``#rrggbb``.
        transparency (float): 0 opaque to 1 clear.
        reset (bool): Remove the target's own colour instead.
    """

    color: list[int] | str | None = None
    transparency: float = 0.0
    reset: bool = False


class CoordinateSystemParameters(BaseModel):
    """A coordinate system at a point, with the model's axes.

    Attributes:
        origin (list[float]): ``[x, y, z]`` mm.
    """

    origin: list[float]


class BoundingBoxParameters(BaseModel):
    """SolidWorks's Bounding Box feature around the part's bodies.

    Attributes:
        include_hidden (bool): Include hidden bodies.
    """

    include_hidden: bool = False


class SectionPropertiesParameters(BaseModel):
    """A planar face, picked by a point on it.

    Attributes:
        face_point (list[float]): ``[x, y, z]`` mm on the face.
    """

    face_point: Pick


class ThreadParameters(BaseModel):
    """A modelled thread with SolidWorks's Thread feature.

    Attributes:
        kind (str): ``external`` (die) or ``internal`` (tap).
        standard (str): ``metric`` or ``inch``.
        size (str): A profile size, e.g. ``M6x1.0`` or ``1/4-20``.
        edge_point (list[float]): ``[x, y, z]`` mm on the circular edge where
            the thread starts.
        length (float): The thread's length, mm; with an undercut, to the
            shoulder.
        hand (str): ``right`` or ``left``.
        runout (str): ``none``, ``fade``, ``undercut_a`` or ``undercut_b``.
        lead_in (bool): Chamfer the thread's start 45° (ISO 4753), last.
    """

    kind: str = "external"
    standard: str = "metric"
    size: str
    edge_point: Pick
    length: float
    hand: str = "right"
    runout: str = "none"
    lead_in: bool = False


class AddSheetParameters(BaseModel):
    """A new drawing sheet.

    Attributes:
        name (str): The sheet's name.
        sheet_format (str): A format name (``a3 - iso``) or a ``.slddrt`` path.
        paper_size (str | None): a4 to a0; read from the format name when None.
        scale (str): The sheet scale, e.g. ``1:2``.
        projection (str | None): ``first`` or ``third`` angle; the active
            sheet's when None.
    """

    name: str
    sheet_format: str = "a3 - iso"
    paper_size: str | None = None
    scale: str = "1:1"
    projection: str | None = None


class LoftParameters(BaseModel):
    """Parameters for loft operations.

    Attributes:
        end_tangent (str | None): The end tangent value.
        guide_curves (list[str] | None): The guide curves value.
        merge_result (bool): The merge result value.
        profiles (list[str]): The profiles value.
        start_tangent (str | None): The start tangent value.
    """

    profiles: list[str]
    guide_curves: list[str] | None = None
    start_tangent: str | None = None
    end_tangent: str | None = None
    merge_result: bool = True


class MassProperties(BaseModel):
    """Mass properties information.

    Attributes:
        center_of_mass (list[float]): The center of mass value.
        mass (float): The mass value.
        moments_of_inertia (dict[str, float]): The moments of inertia value.
        principal_axes (dict[str, list[float]] | None): The principal axes value.
        principal_moments (list[float] | None): The principal moments of
            inertia about the centre of mass, kg·m², as SolidWorks gives them;
            ``None`` when not read.
        surface_area (float): The surface area value.
        volume (float): The volume value.
    """

    volume: float
    surface_area: float
    mass: float
    center_of_mass: list[float]  # [x, y, z]
    moments_of_inertia: dict[str, float]
    principal_axes: dict[str, list[float]] | None = None
    principal_moments: list[float] | None = None


class SolidWorksAdapter(ABC):
    """Base adapter interface for SolidWorks integration.

    Args:
        config (object | None): Configuration values for the operation. Defaults to None.

    Attributes:
        _metrics (Any): The metrics value.
        config (Any): The config value.
        config_dict (Any): The config dict value.
    """

    def __init__(self, config: object | None = None):
        """Initialize adapter with configuration.

        Args:
            config (object | None): Configuration values for the operation. Defaults to None.
        """
        if config is None:
            normalized_config: dict[str, Any] = {}
        elif isinstance(config, Mapping):
            normalized_config = dict(config)
        elif hasattr(config, "model_dump"):
            normalized_config = dict(config.model_dump())
        else:
            normalized_config = {}

        # Preserve original config object for compatibility with tests and
        # call sites that compare object identity/equality.
        self.config = config
        # Keep a normalized mapping for adapter internals.
        self.config_dict = normalized_config
        self._metrics = {
            "operations_count": 0,
            "errors_count": 0,
            "average_response_time": 0.0,
        }
        # SolidWorks-as-Code session logging. Set soc_session_id to enable
        # automatic ToolCallRecord writes for every adapter operation.
        self.soc_session_id: str | None = None
        self.soc_db_path: Path | None = None

    # Connection Management
    @abstractmethod
    async def connect(self) -> None:
        """Connect to SolidWorks application.

        Returns:
            None: None.
        """
        pass

    @abstractmethod
    async def disconnect(self) -> None:
        """Disconnect from SolidWorks application.

        Returns:
            None: None.
        """
        pass

    @abstractmethod
    def is_connected(self) -> bool:
        """Check if connected to SolidWorks.

        Returns:
            bool: True if connected, otherwise False.
        """
        pass

    @abstractmethod
    async def health_check(self) -> AdapterHealth:
        """Get adapter health status.

        Returns:
            AdapterHealth: The result produced by the operation.
        """
        pass

    # Model Operations
    @abstractmethod
    async def open_model(self, file_path: str) -> AdapterResult[SolidWorksModel]:
        """Open a SolidWorks model (part, assembly, or drawing).

        Args:
            file_path (str): Path to the target file.

        Returns:
            AdapterResult[SolidWorksModel]: The result produced by the operation.
        """
        pass

    @abstractmethod
    async def close_model(self, save: bool = False) -> AdapterResult[None]:
        """Close the current model.

        Args:
            save (bool): The save value. Defaults to False.

        Returns:
            AdapterResult[None]: The result produced by the operation.
        """
        pass

    async def save_file(self, file_path: str | None = None) -> AdapterResult[Any]:
        """Save the active model to the existing path or the provided path.

        Args:
            file_path (str | None): Path to the target file. Defaults to None.

        Returns:
            AdapterResult[Any]: The result produced by the operation.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="save_file is not implemented by this adapter",
        )

    # Added in 2.2.0 (#276).
    async def save_copy(self, file_path: str) -> AdapterResult[dict[str, Any]]:
        """Write a copy of the active document and keep the original open.

        Args:
            file_path (str): Where to write the copy.

        Returns:
            AdapterResult[dict[str, Any]]: The result produced by the operation.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="save_copy is not implemented by this adapter",
        )

    async def create_base_flange(
        self,
        thickness: float,
        bend_radius: float,
        k_factor: float = 0.5,
        depth: float | None = None,
        sketch: str | None = None,
        reverse: bool = False,
    ) -> AdapterResult[dict[str, Any]]:
        """A sheet-metal base flange from a sketch.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="create_base_flange is not implemented by this adapter",
        )

    async def add_edge_flange(
        self,
        edge_point: Pick,
        length: float,
        angle: float = 90.0,
        bend_radius: float | None = None,
        flip: bool = False,
    ) -> AdapterResult[dict[str, Any]]:
        """A flange off the sheet edge nearest a point.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="add_edge_flange is not implemented by this adapter",
        )

    async def create_sketched_bend(
        self,
        angle: float = 90.0,
        bend_radius: float | None = None,
        sketch: str | None = None,
        reverse: bool = False,
    ) -> AdapterResult[dict[str, Any]]:
        """Bend the sheet along a sketched line.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="create_sketched_bend is not implemented by this adapter",
        )

    async def set_flat_pattern(self, flat: bool) -> AdapterResult[dict[str, Any]]:
        """Flatten the sheet-metal part, or fold it back.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="set_flat_pattern is not implemented by this adapter",
        )

    async def get_template_folders(self) -> AdapterResult[dict[str, Any]]:
        """SolidWorks' document template folders and the active document's template extension.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="get_template_folders is not implemented by this adapter",
        )

    async def save_as_template(self, file_path: str) -> AdapterResult[dict[str, Any]]:
        """Save a copy of the active document as a template.

        Args:
            file_path: The template's full path, with the document's template
                extension (.prtdot, .asmdot or .drwdot).

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="save_as_template is not implemented by this adapter",
        )

    @abstractmethod
    async def get_model_info(self) -> AdapterResult[dict[str, Any]]:
        """Get metadata for the active model.

        Returns:
            AdapterResult[dict[str, Any]]: The result produced by the operation.
        """
        pass

    @abstractmethod
    async def list_features(
        self, include_suppressed: bool = False, max_assembly_depth: int = 2
    ) -> AdapterResult[list[dict[str, Any]]]:
        """List model features from the feature tree.

        For a Part document, returns that document's own feature list,
        unchanged from prior behavior. For an Assembly document, returns a
        single flat list containing the assembly's own top-level features
        plus every resolved component's features, recursing into
        sub-assemblies up to ``max_assembly_depth``. Every descriptor gains
        ``component``, ``component_path``, and ``component_parent`` keys:
        ``None`` for a document's own features (Part features, or an Assembly's
        top-level features), or the owning component's name/path for a
        component-derived feature. ``component_parent`` is the immediate parent
        component name when the component is nested inside a sub-assembly,
        otherwise ``None``. A component that cannot be resolved (suppressed,
        lightweight-and-unloaded, missing file) is represented by one descriptor
        with ``type: "UnresolvedComponent"`` instead of being silently dropped.

        Args:
            include_suppressed (bool): The include suppressed value. Defaults to False.
                Applied independently to the assembly's own features and to
                each component's features.
            max_assembly_depth (int): How many levels of sub-assembly to
                recurse into. Defaults to 2. Ignored for Part documents. A
                component beyond the configured depth still appears in the
                result as a single descriptor (name + path), not expanded.

        Returns:
            AdapterResult[list[dict[str, Any]]]: The result produced by the operation.
        """
        pass

    @abstractmethod
    async def list_configurations(self) -> AdapterResult[list[str]]:
        """List configuration names for the active model.

        Returns:
            AdapterResult[list[str]]: The result produced by the operation.
        """
        pass

    @abstractmethod
    async def create_part(
        self,
        name: str | None = None,
        units: str | None = None,
        template: str | None = None,
    ) -> AdapterResult[SolidWorksModel]:
        """Create a new part document.

        Args:
            name (str | None): The name value. Defaults to None.
            units (str | None): The units value. Defaults to None.
            template (str | None): Template file path. Defaults to None.

        Returns:
            AdapterResult[SolidWorksModel]: The result produced by the operation.
        """
        pass

    @abstractmethod
    async def create_assembly(
        self, name: str | None = None, template: str | None = None
    ) -> AdapterResult[SolidWorksModel]:
        """Create a new assembly document.

        Args:
            name (str | None): The name value. Defaults to None.
            template (str | None): Template file path. Defaults to None.

        Returns:
            AdapterResult[SolidWorksModel]: The result produced by the operation.
        """
        pass

    @abstractmethod
    async def create_drawing(
        self, name: str | None = None, template: str | None = None
    ) -> AdapterResult[SolidWorksModel]:
        """Create a new drawing document.

        Args:
            name (str | None): The name value. Defaults to None.
            template (str | None): Template file path. Defaults to None.

        Returns:
            AdapterResult[SolidWorksModel]: The result produced by the operation.
        """
        pass

    # Feature Operations
    @abstractmethod
    async def create_extrusion(
        self, params: ExtrusionParameters
    ) -> AdapterResult[SolidWorksFeature]:
        """Create an extrusion feature.

        Args:
            params (ExtrusionParameters): The params value.

        Returns:
            AdapterResult[SolidWorksFeature]: The result produced by the operation.
        """
        pass

    @abstractmethod
    async def create_revolve(
        self, params: RevolveParameters
    ) -> AdapterResult[SolidWorksFeature]:
        """Create a revolve feature.

        Args:
            params (RevolveParameters): The params value.

        Returns:
            AdapterResult[SolidWorksFeature]: The result produced by the operation.
        """
        pass

    @abstractmethod
    async def create_sweep(
        self, params: SweepParameters
    ) -> AdapterResult[SolidWorksFeature]:
        """Create a sweep feature.

        Args:
            params (SweepParameters): The params value.

        Returns:
            AdapterResult[SolidWorksFeature]: The result produced by the operation.
        """
        pass

    async def create_cut_sweep(
        self, params: SweepParameters
    ) -> AdapterResult[SolidWorksFeature]:
        """Sweep a closed profile along a path and remove material.

        Args:
            params: The path and profile, as for :meth:`create_sweep`.

        Returns:
            AdapterResult[SolidWorksFeature]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="create_cut_sweep is not implemented by this adapter",
        )

    async def create_helix(
        self, params: HelixParameters
    ) -> AdapterResult[dict[str, Any]]:
        """A helix or a flat spiral on a sketch holding one circle.

        Args:
            params: The base sketch and the values that define the helix.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="create_helix is not implemented by this adapter",
        )

    async def list_bodies(self) -> AdapterResult[dict[str, Any]]:
        """The active part's solid bodies: name, volume and box.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="list_bodies is not implemented by this adapter",
        )

    async def combine_bodies(
        self, params: CombineBodiesParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Add, subtract or keep the common volume of bodies.

        Args:
            params: The operation, the main body and the tool bodies.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="combine_bodies is not implemented by this adapter",
        )

    async def split_body(
        self, params: SplitBodyParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Split bodies with a plane or a sketch.

        Args:
            params: The cutting tool and the bodies to split.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="split_body is not implemented by this adapter",
        )

    async def move_copy_body(
        self, params: MoveCopyBodyParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Move bodies, or copy them.

        Args:
            params: The bodies, the translation, the rotation and the copies.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="move_copy_body is not implemented by this adapter",
        )

    async def delete_bodies(
        self, params: DeleteBodiesParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Delete bodies, or keep only them.

        Args:
            params: The bodies and whether to keep them.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="delete_bodies is not implemented by this adapter",
        )

    async def scale_body(
        self, params: ScaleBodyParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Scale bodies about their centroid or the origin.

        Args:
            params: The factors, the centre and the bodies.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="scale_body is not implemented by this adapter",
        )

    async def list_sheets(self) -> AdapterResult[dict[str, Any]]:
        """The active drawing's sheets: name, paper, scale, projection, active.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="list_sheets is not implemented by this adapter",
        )

    async def add_sheet(
        self, params: AddSheetParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Add a sheet to the active drawing and make it the active one.

        Args:
            params: The name, format, paper, scale and projection.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="add_sheet is not implemented by this adapter",
        )

    async def activate_sheet(self, name: str) -> AdapterResult[dict[str, Any]]:
        """Make a sheet of the active drawing the active one.

        Args:
            name: The sheet.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="activate_sheet is not implemented by this adapter",
        )

    async def list_thread_sizes(self, standard: str) -> AdapterResult[dict[str, Any]]:
        """The sizes SolidWorks's thread profiles hold for a standard.

        Args:
            standard: ``metric`` or ``inch``.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="list_thread_sizes is not implemented by this adapter",
        )

    async def create_thread(
        self, params: ThreadParameters
    ) -> AdapterResult[dict[str, Any]]:
        """A modelled thread, external or internal, measured.

        Args:
            params: The kind, standard, size, edge, length and hand.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="create_thread is not implemented by this adapter",
        )

    async def add_thread_size(
        self, standard: str, size: str
    ) -> AdapterResult[dict[str, Any]]:
        """Add a thread size SolidWorks's profiles don't hold (#288).

        Args:
            standard: ``metric`` or ``inch``.
            size: The size as diameter and pitch, e.g. ``M1x0.25``.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="add_thread_size is not implemented by this adapter",
        )

    async def list_faces(
        self, params: ListFacesParameters
    ) -> AdapterResult[dict[str, Any]]:
        """List the part's faces, each with an id and its geometry.

        Args:
            params: The filters and the cap.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="list_faces is not implemented by this adapter",
        )

    async def list_edges(
        self, params: ListEdgesParameters
    ) -> AdapterResult[dict[str, Any]]:
        """List the part's edges, or one face's, each with an id.

        Args:
            params: The filters and the cap.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="list_edges is not implemented by this adapter",
        )

    async def list_sketch_entities(
        self, sketch_name: str | None = None
    ) -> AdapterResult[dict[str, Any]]:
        """List the open sketch's entities and relations, or a named sketch's.

        Args:
            sketch_name: A closed sketch; None for the open one.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="list_sketch_entities is not implemented by this adapter",
        )

    async def sketch_fully_define(
        self, relations: bool = True, dimensions: bool = True
    ) -> AdapterResult[dict[str, Any]]:
        """Add what the open sketch lacks to be fully defined.

        Args:
            relations: Add relations.
            dimensions: Add dimensions.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="sketch_fully_define is not implemented by this adapter",
        )

    async def add_parabola(
        self, params: ParabolaParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Draw a parabola in the open sketch.

        Args:
            params: Its focus, vertex and ends.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="add_parabola is not implemented by this adapter",
        )

    async def add_equation_curve(
        self, params: EquationCurveParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Draw a curve in the open sketch from its equation.

        Args:
            params: The expressions and the range of ``t``.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="add_equation_curve is not implemented by this adapter",
        )

    async def create_cut_revolve(
        self, params: CutRevolveParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Cut by turning a closed sketch about an axis.

        Args:
            params: The sketch, the axis and the angle.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="create_cut_revolve is not implemented by this adapter",
        )

    async def create_cut_loft(
        self, params: CutLoftParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Cut by lofting through closed sketches.

        Args:
            params: The profiles and guide curves.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="create_cut_loft is not implemented by this adapter",
        )

    async def add_dome(self, params: DomeParameters) -> AdapterResult[dict[str, Any]]:
        """Dome a face.

        Args:
            params: The face, the height and which way.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="add_dome is not implemented by this adapter",
        )

    async def delete_faces(
        self, params: DeleteFacesParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Delete faces and close the gap.

        Args:
            params: The faces, and how to close the gap.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="delete_faces is not implemented by this adapter",
        )

    async def get_model_view(self) -> AdapterResult[dict[str, Any]]:
        """How the model is shown now.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="get_model_view is not implemented by this adapter",
        )

    async def set_model_view(
        self, params: ModelViewParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Turn, draw, zoom or save the view.

        Args:
            params: What to set.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="set_model_view is not implemented by this adapter",
        )

    async def set_display_state(
        self, name: str, create: bool = False
    ) -> AdapterResult[dict[str, Any]]:
        """Switch to a display state.

        Args:
            name: The display state.
            create: Add it when there is none of that name.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="set_display_state is not implemented by this adapter",
        )

    async def set_model_section(
        self, params: ModelSectionParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Show the model cut open at a plane.

        Args:
            params: The plane, or to remove the cut.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="set_model_section is not implemented by this adapter",
        )

    async def create_motion_study(
        self, params: MotionStudyParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Add a Basic Motion study.

        Args:
            params: The study.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="create_motion_study is not implemented by this adapter",
        )

    async def add_motion_motor(
        self, params: MotionMotorParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Add a motor to a motion study.

        Args:
            params: The motor.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="add_motion_motor is not implemented by this adapter",
        )

    async def measure_motion(
        self, params: MotionRunParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Solve a motion study and follow components.

        Args:
            params: The study and what to follow.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="measure_motion is not implemented by this adapter",
        )

    async def move_feature(
        self, params: MoveFeatureParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Move a feature in the tree.

        Args:
            params: The feature, and where to.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="move_feature is not implemented by this adapter",
        )

    async def set_rollback_bar(
        self, params: RollbackParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Move the rollback bar.

        Args:
            params: The feature; None for the end.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="set_rollback_bar is not implemented by this adapter",
        )

    async def create_feature_folder(
        self, params: FeatureFolderParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Put features into a folder.

        Args:
            params: The folder's name, and the features.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="create_feature_folder is not implemented by this adapter",
        )

    async def measure_design(
        self, direction: list[float] | None
    ) -> AdapterResult[dict[str, Any]]:
        """Measure the active part's walls, holes, inside radii and drafts.

        Args:
            direction: The pull direction or the cutter's axis; None for the
                part's Top Plane normal.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="measure_design is not implemented by this adapter",
        )

    async def list_ray_hits(
        self, params: RayParameters
    ) -> AdapterResult[dict[str, Any]]:
        """List where a ray meets the part, nearest first.

        Args:
            params: The ray.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="list_ray_hits is not implemented by this adapter",
        )

    async def set_selection(
        self, params: SelectionParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Select faces and edges by id, or clear the selection.

        Args:
            params: The ids, and whether to add to the selection.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="set_selection is not implemented by this adapter",
        )

    async def set_point_marks(
        self, params: PointMarksParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Show coloured marks on the part, or clear them.

        Args:
            params: The faces, edges and points to mark.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="set_point_marks is not implemented by this adapter",
        )

    async def set_appearance(
        self, params: AppearanceParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Colour the part, a feature, a body or a face, or remove a colour.

        Args:
            params: The target, the colour and transparency, or ``reset``.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="set_appearance is not implemented by this adapter",
        )

    async def get_appearance(
        self, params: AppearanceTarget
    ) -> AdapterResult[dict[str, Any]]:
        """Read the colour a target shows, and the level it comes from.

        Args:
            params: The target; none for the part.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="get_appearance is not implemented by this adapter",
        )

    async def create_coordinate_system(
        self, params: CoordinateSystemParameters
    ) -> AdapterResult[dict[str, Any]]:
        """A coordinate system at a point, with the model's axes.

        Args:
            params: The origin.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="create_coordinate_system is not implemented by this adapter",
        )

    async def create_center_of_mass_point(self) -> AdapterResult[dict[str, Any]]:
        """SolidWorks's Center of Mass reference point on the active part.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="create_center_of_mass_point is not implemented by this adapter",
        )

    async def create_bounding_box(
        self, params: BoundingBoxParameters
    ) -> AdapterResult[dict[str, Any]]:
        """SolidWorks's Bounding Box feature around the part's bodies.

        Args:
            params: Whether to include hidden bodies.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="create_bounding_box is not implemented by this adapter",
        )

    async def get_section_properties(
        self, params: SectionPropertiesParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Area, centroid and second moments of area of a planar face.

        Args:
            params: A point on the face.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="get_section_properties is not implemented by this adapter",
        )

    @abstractmethod
    async def create_loft(
        self, params: LoftParameters
    ) -> AdapterResult[SolidWorksFeature]:
        """Create a loft feature.

        Args:
            params (LoftParameters): The params value.

        Returns:
            AdapterResult[SolidWorksFeature]: The result produced by the operation.
        """
        pass

    # Sketch Operations
    @abstractmethod
    async def create_sketch(
        self,
        plane: str | None,
        face_point: tuple[float, float, float] | str | None = None,
    ) -> AdapterResult[str]:
        """Create a new sketch on a plane, or on the flat face at a point.

        Args:
            plane (str | None): The plane's name; None when ``face_point`` is given.
            face_point (tuple[float, float, float] | None): ``(x, y, z)`` in mm on
                a flat face of the active part, in place of ``plane``.

        Returns:
            AdapterResult[str]: The result produced by the operation.
        """
        pass

    @abstractmethod
    async def add_line(
        self, x1: float, y1: float, x2: float, y2: float
    ) -> AdapterResult[str]:
        """Add a line to the current sketch.

        Args:
            x1 (float): The x1 value.
            y1 (float): The y1 value.
            x2 (float): The x2 value.
            y2 (float): The y2 value.

        Returns:
            AdapterResult[str]: The result produced by the operation.
        """
        pass

    @abstractmethod
    async def add_circle(
        self, center_x: float, center_y: float, radius: float
    ) -> AdapterResult[str]:
        """Add a circle to the current sketch.

        Args:
            center_x (float): The center x value.
            center_y (float): The center y value.
            radius (float): The radius value.

        Returns:
            AdapterResult[str]: The result produced by the operation.
        """
        pass

    @abstractmethod
    async def add_rectangle(
        self, x1: float, y1: float, x2: float, y2: float, from_center: bool = False
    ) -> AdapterResult[str]:
        """Add a rectangle to the current sketch.

        Args:
            x1 (float): The x1 value (the centre's, with ``from_center``).
            y1 (float): The y1 value (the centre's, with ``from_center``).
            x2 (float): The x2 value.
            y2 (float): The y2 value.
            from_center (bool): ``x1``/``y1`` is the centre, ``x2``/``y2`` a corner.

        Returns:
            AdapterResult[str]: The result produced by the operation.
        """
        pass

    async def add_arc(
        self,
        center_x: float,
        center_y: float,
        start_x: float,
        start_y: float,
        end_x: float,
        end_y: float,
        kind: str = "center",
        through: tuple[float, float] | None = None,
    ) -> AdapterResult[str]:
        """Add an arc to the current sketch.

        Args:
            center_x (float): The center x value.
            center_y (float): The center y value.
            start_x (float): The start x value.
            start_y (float): The start y value.
            end_x (float): The end x value.
            end_y (float): The end y value.
            kind (str): ``center``, ``three_point`` or ``tangent``.
            through (tuple[float, float] | None): A point on a three-point arc.

        Returns:
            AdapterResult[str]: The result produced by the operation.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="add_arc is not implemented by this adapter",
        )

    async def add_spline(self, points: list[dict[str, float]]) -> AdapterResult[str]:
        """Add a spline through the provided points.

        Args:
            points (list[dict[str, float]]): The points value.

        Returns:
            AdapterResult[str]: The result produced by the operation.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="add_spline is not implemented by this adapter",
        )

    async def add_centerline(
        self, x1: float, y1: float, x2: float, y2: float
    ) -> AdapterResult[str]:
        """Add a centerline to the current sketch.

        Args:
            x1 (float): The x1 value.
            y1 (float): The y1 value.
            x2 (float): The x2 value.
            y2 (float): The y2 value.

        Returns:
            AdapterResult[str]: The result produced by the operation.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="add_centerline is not implemented by this adapter",
        )

    async def add_polygon(
        self,
        center_x: float,
        center_y: float,
        radius: float,
        sides: int,
        angle: float = 0.0,
    ) -> AdapterResult[str]:
        """Add a regular polygon to the current sketch.

        Args:
            center_x (float): The center x value.
            center_y (float): The center y value.
            radius (float): The radius value.
            sides (int): The sides value.
            angle (float): Degrees the first vertex is turned from +x.

        Returns:
            AdapterResult[str]: The result produced by the operation.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="add_polygon is not implemented by this adapter",
        )

    async def add_ellipse(
        self,
        center_x: float,
        center_y: float,
        major_axis: float,
        minor_axis: float,
        angle: float = 0.0,
        arc: tuple[float, float] | None = None,
    ) -> AdapterResult[str]:
        """Add an ellipse to the current sketch.

        Args:
            center_x (float): The center x value.
            center_y (float): The center y value.
            major_axis (float): The major axis value.
            minor_axis (float): The minor axis value.
            angle (float): The major axis's turn from +x, in degrees.
            arc (tuple[float, float] | None): Draw only from one angle to the
                other, degrees anticlockwise from the major axis.

        Returns:
            AdapterResult[str]: The result produced by the operation.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="add_ellipse is not implemented by this adapter",
        )

    async def add_sketch_text(
        self,
        text: str,
        x: float = 0.0,
        y: float = 0.0,
        height: float = 3.5,
        center_at: list[float] | None = None,
    ) -> AdapterResult[dict[str, Any]]:
        """Add text to the current sketch.

        Args:
            text (str): The text; ``$PRP:"name"`` shows a custom property.
            x (float): Start x in mm (sketch coordinates).
            y (float): Start y in mm (the baseline).
            height (float): Letter height in mm.
            center_at (list[float] | None): A model point [x, y, z] in mm for
                the text's middle.

        Returns:
            AdapterResult[dict[str, Any]]: ``id``, ``text`` and ``height``.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="add_sketch_text is not implemented by this adapter",
        )

    async def set_sketch_text(
        self, sketch_name: str, text: str
    ) -> AdapterResult[dict[str, Any]]:
        """Rewrite the text in a sketch, with the sketch open, then rebuild.

        Args:
            sketch_name (str): The sketch, e.g. ``Sketch12``.
            text (str): The new text.

        Returns:
            AdapterResult[dict[str, Any]]: ``sketch``, ``before`` and ``after``.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="set_sketch_text is not implemented by this adapter",
        )

    async def add_sketch_fillet(
        self, corners: list[list[float]], radius: float
    ) -> AdapterResult[dict[str, Any]]:
        """Round sketch corners picked by point.

        Args:
            corners (list[list[float]]): ``[x, y]`` sketch mm, one per corner.
            radius (float): Fillet radius in mm.

        Returns:
            AdapterResult[dict[str, Any]]: ``ids`` (one per corner) and ``corners``.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="add_sketch_fillet is not implemented by this adapter",
        )

    async def add_sketch_chamfer(
        self,
        corners: list[list[float]],
        distance: float,
        distance2: float | None = None,
        angle: float | None = None,
    ) -> AdapterResult[dict[str, Any]]:
        """Bevel sketch corners picked by point.

        Args:
            corners (list[list[float]]): ``[x, y]`` sketch mm, one per corner.
            distance (float): Distance along the first side, mm.
            distance2 (float | None): Distance along the second side, mm.
            angle (float | None): Angle from the first side, degrees.

        Returns:
            AdapterResult[dict[str, Any]]: ``ids`` (one per corner) and ``corners``.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="add_sketch_chamfer is not implemented by this adapter",
        )

    async def add_slot(
        self,
        kind: str,
        width: float,
        start: list[float],
        end: list[float],
        center: list[float] | None = None,
    ) -> AdapterResult[str]:
        """Draw a straight or arc slot.

        Args:
            kind (str): ``straight`` or ``arc``.
            width (float): Slot width, mm.
            start (list[float]): Straight: first arc centre; arc: start on the arc.
            end (list[float]): Straight: second arc centre; arc: end on the arc.
            center (list[float] | None): Arc slot: the arc's centre.

        Returns:
            AdapterResult[str]: The slot's id.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="add_slot is not implemented by this adapter",
        )

    async def sketch_trim(self, point: list[float]) -> AdapterResult[dict[str, Any]]:
        """Trim the piece of a sketch entity nearest a point.

        Args:
            point (list[float]): ``[x, y]`` sketch mm on the piece to remove.

        Returns:
            AdapterResult[dict[str, Any]]: ``point``, ``segments_before`` and
            ``segments_after``.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="sketch_trim is not implemented by this adapter",
        )

    async def sketch_extend(self, point: list[float]) -> AdapterResult[dict[str, Any]]:
        """Extend a sketch entity from its end nearest a point.

        Args:
            point (list[float]): ``[x, y]`` sketch mm near the end to extend.

        Returns:
            AdapterResult[dict[str, Any]]: ``point``, ``segments_before`` and
            ``segments_after``.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="sketch_extend is not implemented by this adapter",
        )

    async def set_construction_geometry(
        self, entities: list[str], construction: bool = True
    ) -> AdapterResult[dict[str, Any]]:
        """Make sketch entities construction geometry, or normal again.

        Args:
            entities (list[str]): Sketch entity ids.
            construction (bool): ``True`` for construction, ``False`` for normal.

        Returns:
            AdapterResult[dict[str, Any]]: ``entities`` (id to state) and
            ``construction``.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="set_construction_geometry is not implemented by this adapter",
        )

    async def create_exploded_view(
        self, steps: list[dict[str, Any]] | None = None
    ) -> AdapterResult[dict[str, Any]]:
        """Explode the active assembly, automatically or step by step, and show it.

        Args:
            steps (list[dict[str, Any]] | None): ``components``, ``direction``, ``distance``, ``reverse``; none explodes it automatically.

        Returns:
            AdapterResult[dict[str, Any]]: The result produced by the operation.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="create_exploded_view is not implemented by this adapter",
        )

    async def set_exploded_view(self, exploded: bool) -> AdapterResult[dict[str, Any]]:
        """Show the assembly's exploded view, or collapse it.

        Args:
            exploded (bool): ``True`` explodes, ``False`` collapses.

        Returns:
            AdapterResult[dict[str, Any]]: The result produced by the operation.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="set_exploded_view is not implemented by this adapter",
        )

    async def pattern_components(
        self,
        components: list[str],
        axis: str,
        count: int,
        kind: str = "linear",
        spacing: float | None = None,
        angle: float | None = None,
    ) -> AdapterResult[dict[str, Any]]:
        """Repeat components along or around a reference axis.

        Args:
            components (list[str]): The seed components' instance names.
            axis (str): A reference axis's name.
            count (int): Instances, the seeds included.
            kind (str): ``linear`` or ``circular``.
            spacing (float | None): Linear spacing, mm.
            angle (float | None): Circular angle, degrees.

        Returns:
            AdapterResult[dict[str, Any]]: The result produced by the operation.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="pattern_components is not implemented by this adapter",
        )

    async def mirror_components(
        self, components: list[str], plane: str
    ) -> AdapterResult[dict[str, Any]]:
        """Mirror components about a plane, as instances of the same parts.

        Args:
            components (list[str]): Instance names.
            plane (str): The plane's name.

        Returns:
            AdapterResult[dict[str, Any]]: The result produced by the operation.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="mirror_components is not implemented by this adapter",
        )

    async def replace_component(
        self, component: str, file_path: str, all_instances: bool = False
    ) -> AdapterResult[dict[str, Any]]:
        """Swap a component for another part or assembly file.

        Args:
            component (str): The instance name.
            file_path (str): The part or assembly to put in its place.
            all_instances (bool): Replace every instance of the same file.

        Returns:
            AdapterResult[dict[str, Any]]: The result produced by the operation.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="replace_component is not implemented by this adapter",
        )

    # Forwarded by both wrappers since 2.2.0 (#267).
    async def pack_and_go_assembly(
        self, source_path: str, target_dir: str
    ) -> AdapterResult[dict[str, Any]]:
        """Copy an assembly and every file it uses into one folder.

        Args:
            source_path (str): The ``.sldasm`` file.
            target_dir (str): The folder to copy into.

        Returns:
            AdapterResult[dict[str, Any]]: The result produced by the operation.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="pack_and_go_assembly is not implemented by this adapter",
        )

    async def set_component_appearance(
        self,
        component: str,
        visible: bool | None = None,
        transparent: bool | None = None,
    ) -> AdapterResult[dict[str, Any]]:
        """Hide or show a component, and make it transparent or opaque.

        Args:
            component (str): The instance name.
            visible (bool | None): Show (``True``) or hide (``False``).
            transparent (bool | None): Transparent or opaque.

        Returns:
            AdapterResult[dict[str, Any]]: The result produced by the operation.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="set_component_appearance is not implemented by this adapter",
        )

    async def add_balloons(
        self, view_name: str, layout: str = "square"
    ) -> AdapterResult[dict[str, Any]]:
        """Number a drawing view's parts with balloons, one per part.

        Args:
            view_name (str): The drawing view.
            layout (str): ``square``, ``circle``, ``top``, ``bottom``, ``left`` or ``right``.

        Returns:
            AdapterResult[dict[str, Any]]: The result produced by the operation.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="add_balloons is not implemented by this adapter",
        )

    async def add_sketch_constraint(
        self,
        entity1: str,
        entity2: str | None,
        relation_type: str,
        entity3: str | None = None,
    ) -> AdapterResult[str]:
        """Apply a geometric constraint between sketch entities.

        Args:
            entity1 (str): The entity1 value.
            entity2 (str | None): The entity2 value.
            relation_type (str): The relation type value.
            entity3 (str | None): Third entity ID — only used by the
                ``symmetric`` relation (the centerline of symmetry). All
                other relation types reject a non-null ``entity3``.

        Returns:
            AdapterResult[str]: The result produced by the operation.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="add_sketch_constraint is not implemented by this adapter",
        )

    async def add_sketch_dimension(
        self,
        entity1: str,
        entity2: str | None,
        dimension_type: str,
        value: float | str,
    ) -> AdapterResult[str]:
        """Add a sketch dimension.

        Args:
            entity1 (str): The entity1 value.
            entity2 (str | None): The entity2 value.
            dimension_type (str): The dimension type value.
            value (float | str): mm or degrees, or an expression such as ``=Width``.

        Returns:
            AdapterResult[str]: The result produced by the operation.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="add_sketch_dimension is not implemented by this adapter",
        )

    async def check_sketch_fully_defined(
        self, sketch_name: str | None = None
    ) -> AdapterResult[dict[str, Any]]:
        """Check whether a sketch is fully defined.

        Args:
            sketch_name (str | None): Optional sketch name to inspect. Defaults to None.

        Returns:
            AdapterResult[dict[str, Any]]: Definition status payload.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="check_sketch_fully_defined is not implemented by this adapter",
        )

    async def sketch_linear_pattern(
        self,
        entities: list[str],
        direction_x: float,
        direction_y: float,
        spacing: float,
        count: int,
    ) -> AdapterResult[str]:
        """Create a linear pattern of sketch entities.

        Args:
            entities (list[str]): The entities value.
            direction_x (float): The direction x value.
            direction_y (float): The direction y value.
            spacing (float): The spacing value.
            count (int): The count value.

        Returns:
            AdapterResult[str]: The result produced by the operation.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="sketch_linear_pattern is not implemented by this adapter",
        )

    async def sketch_circular_pattern(
        self,
        entities: list[str],
        angle: float,
        count: int,
    ) -> AdapterResult[str]:
        """Create a circular pattern of sketch entities around the sketch origin.

        The rotation axis is always the sketch origin — SW's
        ``CreateCircularSketchStepAndRepeat`` has no pattern-centre
        parameter and derives the axis from the seed's geometry. Place
        the seed entity at the desired radius from the origin.

        Args:
            entities (list[str]): The entities value.
            angle (float): The angle value.
            count (int): The count value.

        Returns:
            AdapterResult[str]: The result produced by the operation.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="sketch_circular_pattern is not implemented by this adapter",
        )

    async def sketch_mirror(
        self, entities: list[str], mirror_line: str
    ) -> AdapterResult[str]:
        """Mirror sketch entities about a mirror line.

        Args:
            entities (list[str]): The entities value.
            mirror_line (str): The mirror line value.

        Returns:
            AdapterResult[str]: The result produced by the operation.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="sketch_mirror is not implemented by this adapter",
        )

    async def sketch_offset(
        self,
        entities: list[str],
        offset_distance: float,
        reverse_direction: bool,
    ) -> AdapterResult[str]:
        """Offset sketch entities.

        Args:
            entities (list[str]): The entities value.
            offset_distance (float): The offset distance value.
            reverse_direction (bool): The reverse direction value.

        Returns:
            AdapterResult[str]: The result produced by the operation.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="sketch_offset is not implemented by this adapter",
        )

    async def add_sketch_circle(
        self,
        center_x: float,
        center_y: float,
        radius: float,
        construction: bool = False,
    ) -> AdapterResult[str]:
        """Alias for add_circle used by some tool flows.

        Args:
            center_x (float): The center x value.
            center_y (float): The center y value.
            radius (float): The radius value.
            construction (bool): The construction value. Defaults to False.

        Returns:
            AdapterResult[str]: The result produced by the operation.
        """
        return await self.add_circle(center_x, center_y, radius)

    async def create_cut(self, sketch_name: str, depth: float) -> AdapterResult[str]:
        """Create a cut feature from an existing sketch.

        Args:
            sketch_name (str): The sketch name value.
            depth (float): The depth value.

        Returns:
            AdapterResult[str]: The result produced by the operation.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="create_cut is not implemented by this adapter",
        )

    async def create_cut_extrude(
        self, params: ExtrusionParameters
    ) -> AdapterResult[Any]:
        """Create a cut-extrude feature from the active sketch.

        Cuts material from the current solid body using the active sketch profile.
        Equivalent to SolidWorks Insert > Cut > Extrude.

        Args:
            params (ExtrusionParameters): Depth and direction parameters.

        Returns:
            AdapterResult: Feature result or error.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="create_cut_extrude is not implemented by this adapter",
        )

    async def add_fillet(
        self, radius: float, edge_names: list[str]
    ) -> AdapterResult[Any]:
        """Add a fillet feature to selected edges.

        Rounds the selected edges of the current solid body with the given radius.

        Args:
            radius (float): Fillet radius in millimeters.
            edge_names (list[str]): List of edge names to fillet.

        Returns:
            AdapterResult: Feature result or error.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="add_fillet is not implemented by this adapter",
        )

    async def add_chamfer(
        self,
        distance: float,
        edge_names: list[str],
        angle: float = 45.0,
        flip: bool = False,
    ) -> AdapterResult[Any]:
        """Add an angle-distance chamfer to the named or selected edges.

        At the default 45 degrees both legs equal ``distance``.

        Args:
            distance (float): Chamfer distance in millimeters, along one face.
            edge_names (list[str]): List of edge names to chamfer.
            angle (float): Chamfer angle in degrees. Defaults to 45.
            flip (bool): Measure ``distance`` along the other face.

        Returns:
            AdapterResult: Feature result or error.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="add_chamfer is not implemented by this adapter",
        )

    async def get_selected_entities(self) -> AdapterResult[list[dict[str, Any]]]:
        """Report the faces/edges/vertices currently selected in the live UI.

        Lets an agent see exactly what the user has clicked on in SolidWorks
        (e.g. "chamfer THIS face") instead of inferring it from a screenshot.

        Returns:
            AdapterResult[list[dict[str, Any]]]: One descriptor per selected
            entity. See the PyWin32 adapter's implementation for the field
            set (varies by entity type).
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="get_selected_entities is not implemented by this adapter",
        )

    async def select_feature(
        self, feature_name: str, append: bool = False
    ) -> AdapterResult[dict[str, Any]]:
        """Select a named feature, sketch, plane or component.

        Args:
            feature_name (str): The feature name, optionally ``@document``
                qualified.
            append (bool): Add to the current selection instead of replacing
                it. Defaults to False.

        Returns:
            AdapterResult[dict[str, Any]]: On success ``selected`` (True),
            ``feature_name``, ``selected_name``, ``entity_type`` and
            ``selection_count``. ERROR when nothing could be selected - never
            SUCCESS with ``selected: False``.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="select_feature is not implemented by this adapter",
        )

    async def select_face_edges(
        self,
        point: list[float] | None = None,
        side: str | None = None,
        plane: str | None = None,
        edge_type: str = "all",
        append: bool = False,
    ) -> AdapterResult[dict[str, Any]]:
        """Multi-select every edge bounding one face of the active part.

        Exactly one of ``point``/``side``/``plane`` identifies the face.

        Args:
            point (list[float] | None): ``[x, y, z]`` in mm on the face.
            side (str | None): ``+X``..``-Z`` or ``top/bottom/front/back/
                right/left``; the furthest planar face facing that way.
            plane (str | None): Reference plane name; the body face(s) lying
                on it.
            edge_type (str): ``all``, ``linear`` or ``circular``.
            append (bool): Add to the current selection. Defaults to False.

        Returns:
            AdapterResult[dict[str, Any]]: ``face`` (or ``faces``), ``edges``
            (one descriptor per selected edge) and ``selection_count``.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="select_face_edges is not implemented by this adapter",
        )

    async def rebuild_model(
        self, top_level_only: bool = False
    ) -> AdapterResult[dict[str, Any]]:
        """Force a rebuild and report per-feature rebuild errors.

        Args:
            top_level_only (bool): Rebuild only the top level of an assembly.
                Defaults to False (full rebuild).

        Returns:
            AdapterResult[dict[str, Any]]: ``rebuilt``, ``top_level_only``,
            ``errors`` (one entry per failing feature with ``feature``,
            ``type``, ``code``, ``code_name``, ``severity``, ``description``,
            ``parents``, ``hint``), ``error_count`` and ``warning_count``.
            ERROR (still carrying ``data``) when any error-severity entry
            remains.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="rebuild_model is not implemented by this adapter",
        )

    async def create_reference_plane(
        self,
        reference: str,
        offset: float = 0.0,
        angle: float = 0.0,
        flip: bool = False,
        axis: str | None = None,
        face_point: Pick | None = None,
    ) -> AdapterResult[dict[str, Any]]:
        """Create a reference plane offset from, angled to, or on a plane or face.

        Args:
            reference (str): Name of the reference plane.
            offset (float): Offset distance in millimetres. Defaults to 0.0.
            angle (float): Angle in degrees about ``axis``. Defaults to 0.0.
            flip (bool): Reverse the offset or angle direction. Defaults to False.
            axis (str | None): Named axis to rotate about; needed with ``angle``.
            face_point (list[float] | None): ``[x, y, z]`` mm on a flat face to
                use as the reference instead of ``reference``.

        Returns:
            AdapterResult[dict[str, Any]]: The new plane's name and parameters, or error.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="create_reference_plane is not implemented by this adapter",
        )

    async def create_axis(self, reference: str) -> AdapterResult[dict[str, Any]]:
        """Create a reference axis along a principal direction.

        Args:
            reference (str): "x", "y" or "z" (case-insensitive, leading +/- stripped).

        Returns:
            AdapterResult[dict[str, Any]]: The plane pair used and feature counts, or error.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="create_axis is not implemented by this adapter",
        )

    async def create_reference_point(
        self,
        mode: str,
        x: float,
        y: float,
        z: float,
        distance: float | None = None,
        percent: float | None = None,
    ) -> AdapterResult[dict[str, Any]]:
        """Create a reference point on the active part.

        Args:
            mode (str): "along_curve" or "face_center".
            x (float): X of a point on the target edge/face, in millimetres.
            y (float): Y of a point on the target edge/face, in millimetres.
            z (float): Z of a point on the target edge/face, in millimetres.
            distance (float | None): For "along_curve", offset from the edge
                start in millimetres.
            percent (float | None): For "along_curve", position as 0-100 of
                the edge length.

        Returns:
            AdapterResult[dict[str, Any]]: The mode and feature counts, or error.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="create_reference_point is not implemented by this adapter",
        )

    async def mirror_feature(
        self,
        features: list[str],
        mirror_plane: str,
        merge: bool = True,
        mirror_bodies: bool = True,
    ) -> AdapterResult[dict[str, Any]]:
        """Mirror solid bodies or features about a plane.

        Args:
            features (list[str]): Body or feature names to mirror.
            mirror_plane (str): Plane name to mirror about.
            merge (bool): Merge the mirrored result with the original. Defaults to True.
            mirror_bodies (bool): Mirror whole bodies rather than features. Defaults to True.

        Returns:
            AdapterResult[dict[str, Any]]: The mirror feature's name, inputs and volume
            before/after, or error.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="mirror_feature is not implemented by this adapter",
        )

    async def pattern_circular(
        self,
        features: list[str],
        axis: str,
        count: int,
        angle: float = 360.0,
        equal_spacing: bool = True,
    ) -> AdapterResult[dict[str, Any]]:
        """Pattern features around an axis.

        Args:
            features (list[str]): Names of the features to pattern.
            axis (str): Name of the axis to rotate about.
            count (int): Total number of instances including the original.
            angle (float): Total angle in degrees to spread them over. Defaults to 360.0.
            equal_spacing (bool): Space instances evenly across ``angle``. Defaults to True.

        Returns:
            AdapterResult[dict[str, Any]]: What was patterned and the volume
            before/after, or error.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="pattern_circular is not implemented by this adapter",
        )

    async def pattern_linear(
        self,
        features: list[str],
        direction: list[float] | str,
        count: int,
        spacing: float,
        direction2: list[float] | str | None = None,
        count2: int = 1,
        spacing2: float = 0.0,
        reverse: bool = False,
        reverse2: bool = False,
    ) -> AdapterResult[dict[str, Any]]:
        """Repeat features along one or two directions.

        Returns:
            AdapterResult[dict[str, Any]]: Not implemented by this adapter.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="pattern_linear is not implemented by this adapter",
        )

    async def create_shell(
        self,
        thickness: float,
        faces: list[list[float]],
        outward: bool = False,
    ) -> AdapterResult[dict[str, Any]]:
        """Hollow the body to a wall thickness.

        Returns:
            AdapterResult[dict[str, Any]]: Not implemented by this adapter.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="create_shell is not implemented by this adapter",
        )

    async def add_draft(
        self,
        angle: float,
        faces: list[list[float]],
        neutral_face: list[float],
        reverse: bool = False,
    ) -> AdapterResult[dict[str, Any]]:
        """Draft faces against a neutral face.

        Returns:
            AdapterResult[dict[str, Any]]: Not implemented by this adapter.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="add_draft is not implemented by this adapter",
        )

    async def create_rib(
        self,
        sketch: str,
        thickness: float,
        both_sides: bool = True,
        flip_material: bool = False,
        normal_to_sketch: bool = False,
    ) -> AdapterResult[dict[str, Any]]:
        """Add a rib from an open sketch.

        Returns:
            AdapterResult[dict[str, Any]]: Not implemented by this adapter.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="create_rib is not implemented by this adapter",
        )

    async def list_hole_sizes(
        self,
        standard: str,
        hole_type: str,
        fastener: str | None = None,
        size: str | None = None,
    ) -> AdapterResult[dict[str, Any]]:
        """List the Hole Wizard hole types and sizes of a standard.

        Returns:
            AdapterResult[dict[str, Any]]: Not implemented by this adapter.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="list_hole_sizes is not implemented by this adapter",
        )

    async def create_hole(
        self,
        face_point: list[float],
        hole_type: str,
        standard: str,
        size: str,
        end_condition: str = "through_all",
        depth: float | None = None,
        positions: list[list[float]] | None = None,
        fastener: str | None = None,
        face_id: str | None = None,
    ) -> AdapterResult[dict[str, Any]]:
        """Add a Hole Wizard hole at a point on a flat face.

        Returns:
            AdapterResult[dict[str, Any]]: Not implemented by this adapter.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="create_hole is not implemented by this adapter",
        )

    async def add_cosmetic_thread(
        self,
        edge_point: Pick,
        size: str,
        diameter: float,
        end_type: str = "blind",
        depth: float | None = None,
        standard: str = "iso",
    ) -> AdapterResult[dict[str, Any]]:
        """Add a cosmetic thread on a circular edge.

        Returns:
            AdapterResult[dict[str, Any]]: Not implemented by this adapter.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="add_cosmetic_thread is not implemented by this adapter",
        )

    async def sketch_convert_entities(
        self,
        edge_points: Sequence[Pick] | None = None,
        face_point: Pick | None = None,
        construction: bool = False,
    ) -> AdapterResult[dict[str, Any]]:
        """Copy model edges or a face outline into the open sketch.

        Returns:
            AdapterResult[dict[str, Any]]: Not implemented by this adapter.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="sketch_convert_entities is not implemented by this adapter",
        )

    async def create_configuration(
        self,
        name: str,
        parent: str | None = None,
        description: str = "",
        activate: bool = False,
    ) -> AdapterResult[dict[str, Any]]:
        """Add a configuration to the active model.

        Returns:
            AdapterResult[dict[str, Any]]: Not implemented by this adapter.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="create_configuration is not implemented by this adapter",
        )

    async def activate_configuration(
        self,
        name: str,
    ) -> AdapterResult[dict[str, Any]]:
        """Make a configuration active.

        Returns:
            AdapterResult[dict[str, Any]]: Not implemented by this adapter.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="activate_configuration is not implemented by this adapter",
        )

    async def delete_configuration(
        self,
        name: str,
    ) -> AdapterResult[dict[str, Any]]:
        """Delete a configuration.

        Returns:
            AdapterResult[dict[str, Any]]: Not implemented by this adapter.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="delete_configuration is not implemented by this adapter",
        )

    async def list_equations(self) -> AdapterResult[list[dict[str, Any]]]:
        """List the active model's equations and global variables.

        Returns:
            AdapterResult[list[dict[str, Any]]]: Not implemented by this adapter.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="list_equations is not implemented by this adapter",
        )

    async def set_equation(
        self,
        name: str,
        expression: str,
        configurations: str | list[str] = "all",
    ) -> AdapterResult[dict[str, Any]]:
        """Add an equation, or change the one ``name`` has.

        Args:
            name (str): A global variable or a dimension (``D1@Sketch1``).
            expression (str): The right-hand side.
            configurations (str | list[str]): "all", "this" or names.

        Returns:
            AdapterResult[dict[str, Any]]: Not implemented by this adapter.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="set_equation is not implemented by this adapter",
        )

    async def delete_equation(self, name: str) -> AdapterResult[dict[str, Any]]:
        """Delete the equation for ``name``.

        Returns:
            AdapterResult[dict[str, Any]]: Not implemented by this adapter.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="delete_equation is not implemented by this adapter",
        )

    async def active_configuration(
        self,
    ) -> AdapterResult[str]:
        """Read the active configuration's name.

        Returns:
            AdapterResult[str]: Not implemented by this adapter.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="active_configuration is not implemented by this adapter",
        )

    # Assembly Operations
    async def insert_component(
        self, file_path: str, x: float = 0.0, y: float = 0.0, z: float = 0.0
    ) -> AdapterResult[dict[str, Any]]:
        """Insert a part or sub-assembly into the active assembly.

        Args:
            file_path (str): Absolute path to the ``.sldprt`` or ``.sldasm``.
            x (float): X position in millimetres. Defaults to 0.0.
            y (float): Y position in millimetres. Defaults to 0.0.
            z (float): Z position in millimetres. Defaults to 0.0.

        Returns:
            AdapterResult[dict[str, Any]]: Component name and counts, or error.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="insert_component is not implemented by this adapter",
        )

    async def list_components(self) -> AdapterResult[list[str]]:
        """List the top-level components of the active assembly.

        Returns:
            AdapterResult[list[str]]: Component instance names, or error.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="list_components is not implemented by this adapter",
        )

    async def reset_circuit_breakers(
        self, operation: str | None = None
    ) -> AdapterResult[dict[str, list[str]]]:
        """Re-open operations a circuit breaker paused.

        An adapter without a circuit breaker has nothing paused; the breaker
        and the connection pool override this.

        Args:
            operation: The operation to reset; ``None`` resets every one.

        Returns:
            AdapterResult[dict[str, list[str]]]: ``reset``, the operations that were paused.
        """
        return AdapterResult(status=AdapterResultStatus.SUCCESS, data={"reset": []})

    async def get_model_geometry_summary(self) -> AdapterResult[dict[str, Any]]:
        """Summarise the active part or assembly without changing it.

        Must not rebuild the model, modify it, or clear the selection, so
        callers can read it around a feature call. Values the adapter cannot
        determine are ``None``, never guessed.

        Returns:
            AdapterResult[dict[str, Any]]: ``document_type`` (``"part"`` or
            ``"assembly"``), ``volume_mm3``, ``bounding_box_mm`` (``min``,
            ``max`` and ``size`` as ``[x, y, z]``), ``bounding_box_method``,
            ``solid_body_count``, and for assemblies ``component_count`` and
            ``mate_count``. Error when there is no active part or assembly.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="get_model_geometry_summary is not implemented by this adapter",
        )

    async def get_application_info(self) -> AdapterResult[dict[str, Any]]:
        """Describe the connected SolidWorks without changing anything.

        Only file names leave the adapter, never full paths, so the result
        can be pasted into a public report. A value that cannot be read is
        ``None``, never guessed.

        Returns:
            AdapterResult[dict[str, Any]]: ``revision`` (e.g. ``"34.4.0"``),
            ``language`` (e.g. ``"english"``) and ``templates``: for each of
            ``part``, ``assembly`` and ``drawing``, the default template's
            ``file_name`` and whether the file ``exists``.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="get_application_info is not implemented by this adapter",
        )

    async def set_component_state(
        self,
        component: str,
        fixed: bool | None = None,
        flexible: bool | None = None,
    ) -> AdapterResult[dict[str, Any]]:
        """Fix or float a component, and make a sub-assembly rigid or flexible.

        Args:
            component (str): Instance name, as ``list_components`` reports it.
            fixed (bool | None): True fixes it, False floats it.
            flexible (bool | None): True flexible, False rigid.

        Returns:
            AdapterResult[dict[str, Any]]: The state before and after, or error.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="set_component_state is not implemented by this adapter",
        )

    async def add_mate(
        self,
        component_a: str,
        component_b: str,
        entity_a: str = "Front Plane",
        entity_b: str = "Front Plane",
        mate_type: str = "coincident",
        alignment: str = "aligned",
        distance: float = 0.0,
        angle: float = 0.0,
        face_a: list[float] | None = None,
        face_b: list[float] | None = None,
    ) -> AdapterResult[dict[str, Any]]:
        """Mate two components together in the active assembly.

        Args:
            component_a (str): First component instance name.
            component_b (str): Second component instance name.
            entity_a (str): Named feature on the first component. Defaults to
                "Front Plane".
            entity_b (str): Named feature on the second component. Defaults to
                "Front Plane".
            mate_type (str): Mate type, e.g. ``coincident``. Defaults to
                "coincident".
            alignment (str): ``aligned``, ``anti_aligned`` or ``closest``.
                Defaults to "aligned".
            distance (float): Distance in millimetres, for a distance mate.
                Defaults to 0.0.
            angle (float): Angle in degrees, for an angle mate. Defaults to 0.0.
            face_a (list[float] | None): A point on a face of the first
                component, in its part coordinates (mm), used instead of
                ``entity_a``.
            face_b (list[float] | None): The same for the second component.

        Returns:
            AdapterResult[dict[str, Any]]: Mate details, or error.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="add_mate is not implemented by this adapter",
        )

    # Drawing Operations
    async def create_drawing_view(
        self, payload: Any = None
    ) -> AdapterResult[dict[str, Any]]:
        """Place a view of a model on the active drawing sheet.

        Args:
            payload (Any): Tool payload carrying the model path, orientation,
                position in millimetres and optional view scale.

        Returns:
            AdapterResult[dict[str, Any]]: The new view's details, or error.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="create_drawing_view is not implemented by this adapter",
        )

    async def add_drawing_view(
        self, payload: Any = None
    ) -> AdapterResult[dict[str, Any]]:
        """Add a view of a model to the active drawing sheet.

        Args:
            payload (Any): Tool payload carrying the model path, orientation,
                position in millimetres and optional view scale.

        Returns:
            AdapterResult[dict[str, Any]]: The new view's details, or error.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="add_drawing_view is not implemented by this adapter",
        )

    async def create_technical_drawing(
        self, payload: Any = None
    ) -> AdapterResult[dict[str, Any]]:
        """Lay out the standard views of a model on the active sheet.

        Args:
            payload (Any): Tool payload carrying the model path and the
                projection angle.

        Returns:
            AdapterResult[dict[str, Any]]: The view names created, or error.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="create_technical_drawing is not implemented by this adapter",
        )

    async def add_note(self, payload: Any = None) -> AdapterResult[dict[str, Any]]:
        """Place a text note on the active drawing sheet.

        Args:
            payload (Any): Tool payload carrying the note text, its position in
                millimetres and an optional font size in points.

        Returns:
            AdapterResult[dict[str, Any]]: The note's details, or error.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="add_note is not implemented by this adapter",
        )

    async def create_section_view(
        self,
        view: str,
        line_start: list[float],
        line_end: list[float],
        position: list[float],
        label: str | None = None,
    ) -> AdapterResult[dict[str, Any]]:
        """Add a section view cut along a line across a drawing view.

        Returns:
            AdapterResult[dict[str, Any]]: Not implemented by this adapter.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="create_section_view is not implemented by this adapter",
        )

    async def create_detail_view(
        self,
        view: str,
        center: list[float],
        radius: float,
        position: list[float],
        scale: str = "2:1",
        label: str | None = None,
    ) -> AdapterResult[dict[str, Any]]:
        """Add a detail view of a circle in a drawing view.

        Returns:
            AdapterResult[dict[str, Any]]: Not implemented by this adapter.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="create_detail_view is not implemented by this adapter",
        )

    async def add_dimension(
        self,
        dimension_type: str,
        entity1_point: list[float],
        position: list[float],
        entity2_point: list[float] | None = None,
    ) -> AdapterResult[dict[str, Any]]:
        """Add one dimension between drawing entities picked at sheet points.

        Returns:
            AdapterResult[dict[str, Any]]: Not implemented by this adapter.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="add_dimension is not implemented by this adapter",
        )

    async def auto_dimension_view(
        self,
        view: str,
        scheme: str = "baseline",
    ) -> AdapterResult[dict[str, Any]]:
        """Auto-dimension one drawing view.

        Returns:
            AdapterResult[dict[str, Any]]: Not implemented by this adapter.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="auto_dimension_view is not implemented by this adapter",
        )

    async def update_sheet_format(
        self,
        sheet_format: str,
        paper_size: str | None = None,
    ) -> AdapterResult[dict[str, Any]]:
        """Change the active sheet's format and paper size, keeping its views.

        Returns:
            AdapterResult[dict[str, Any]]: Not implemented by this adapter.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="update_sheet_format is not implemented by this adapter",
        )

    async def update_title_block(
        self,
        fields: dict[str, str],
    ) -> AdapterResult[dict[str, Any]]:
        """Write title-block fields on the active drawing.

        Returns:
            AdapterResult[dict[str, Any]]: Not implemented by this adapter.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="update_title_block is not implemented by this adapter",
        )

    async def drawing_report(
        self, part_property: str = "PartNo"
    ) -> AdapterResult[dict[str, Any]]:
        """Read what check_drawing judges on the active drawing.

        Returns:
            AdapterResult[dict[str, Any]]: Not implemented by this adapter.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="drawing_report is not implemented by this adapter",
        )

    async def read_drawing(self) -> AdapterResult[dict[str, Any]]:
        """Read the active sheet's dimensions, notes and tables, view by view.

        Returns:
            AdapterResult[dict[str, Any]]: Not implemented by this adapter.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="read_drawing is not implemented by this adapter",
        )

    async def list_drawing_views(self) -> AdapterResult[list[str]]:
        """List the views on the active drawing.

        Returns:
            AdapterResult[list[str]]: View names, or error.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="list_drawing_views is not implemented by this adapter",
        )

    async def auto_center_marks(
        self,
        view_name: str,
        mark_holes: bool = True,
        mark_fillets: bool = False,
        mark_slots: bool = True,
    ) -> AdapterResult[dict[str, Any]]:
        """Auto-insert centre marks on circular features in a drawing view.

        Args:
            view_name (str): Name of a view on the active drawing.
            mark_holes (bool): Mark holes / bores.
            mark_fillets (bool): Mark fillets.
            mark_slots (bool): Mark slots.

        Returns:
            AdapterResult[dict[str, Any]]: The view and before/after centre-mark
            counts, or error.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="auto_center_marks is not implemented by this adapter",
        )

    async def save_body_as_part(
        self, body_name: str, file_path: str
    ) -> AdapterResult[dict[str, Any]]:
        """Extract one solid body from the active multibody part to a new file.

        Args:
            body_name (str): Name of a solid body in the active part.
            file_path (str): Absolute path for the new ``.sldprt``.

        Returns:
            AdapterResult[dict[str, Any]]: The body, the written path, and the
            solid-body names found, or error.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="save_body_as_part is not implemented by this adapter",
        )

    async def check_interference(
        self, params: Any = None
    ) -> AdapterResult[dict[str, Any]]:
        """Check the active assembly for interfering components.

        Args:
            params (Any): Optional settings; ``coincident``, ``components``.

        Returns:
            AdapterResult[dict[str, Any]]: Interference details, or error.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="check_interference is not implemented by this adapter",
        )

    # Feature Editing
    async def delete_feature(self, name: str) -> AdapterResult[dict[str, Any]]:
        """Delete a named feature or sketch from the active model.

        Args:
            name (str): Feature or sketch name.

        Returns:
            AdapterResult[dict[str, Any]]: What was deleted, or error.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="delete_feature is not implemented by this adapter",
        )

    async def suppress_feature(
        self, name: str, suppress: bool = True, configurations: str | list[str] = "this"
    ) -> AdapterResult[dict[str, Any]]:
        """Suppress or unsuppress a named feature.

        Args:
            name (str): Feature name.
            suppress (bool): True to suppress, False to unsuppress.
            configurations (str | list[str]): "this", "all" or names.

        Returns:
            AdapterResult[dict[str, Any]]: The resulting state, or error.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="suppress_feature is not implemented by this adapter",
        )

    async def rename_feature(
        self, old_name: str, new_name: str
    ) -> AdapterResult[dict[str, Any]]:
        """Rename an existing feature on the feature tree.

        Args:
            old_name (str): Current feature name.
            new_name (str): New feature name.

        Returns:
            AdapterResult[dict[str, Any]]: The old and new names, or error.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="rename_feature is not implemented by this adapter",
        )

    async def undo(self, count: int = 1) -> AdapterResult[dict[str, Any]]:
        """Undo the last operations in the active model.

        Args:
            count (int): Number of steps to undo.

        Returns:
            AdapterResult[dict[str, Any]]: Whether the tree changed, or error.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="undo is not implemented by this adapter",
        )

    async def set_units(self, unit_system: str) -> AdapterResult[dict[str, Any]]:
        """Set the active document's linear unit system.

        Args:
            unit_system (str): One of ``mm``, ``cm``, ``m``, ``in``, ``ft``.

        Returns:
            AdapterResult[dict[str, Any]]: What was applied, or error.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="set_units is not implemented by this adapter",
        )

    async def list_open_documents(self) -> AdapterResult[list[dict[str, Any]]]:
        """Enumerate every document currently open in SolidWorks.

        Returns:
            AdapterResult[list[dict[str, Any]]]: One entry per open document
            (``title``, ``path``, ``type``, ``is_active``, ``is_working``), or
            error.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="list_open_documents is not implemented by this adapter",
        )

    async def activate_document(
        self, title_or_path: str
    ) -> AdapterResult[dict[str, Any]]:
        """Make an already-open document the active one.

        Args:
            title_or_path (str): Title, full path, or file name of an open
                document.

        Returns:
            AdapterResult[dict[str, Any]]: What was activated, or error.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="activate_document is not implemented by this adapter",
        )

    @abstractmethod
    async def exit_sketch(self) -> AdapterResult[None]:
        """Exit sketch editing mode.

        Returns:
            AdapterResult[None]: The result produced by the operation.
        """
        pass

    # Analysis Operations
    @abstractmethod
    async def get_mass_properties(self) -> AdapterResult[MassProperties]:
        """Get mass properties of the current model.

        Returns:
            AdapterResult[MassProperties]: The result produced by the operation.
        """
        pass

    # Export Operations
    @abstractmethod
    async def export_image(self, payload: dict) -> AdapterResult[dict]:
        """Export a viewport screenshot (PNG/JPG) of the current model.

        Payload keys: file_path (str): Absolute output path. width (int): Image width in pixels.
        height (int): Image height in pixels. view_orientation (str): One of "isometric",
        "front", "top", "right", "back", "bottom", "current".

        Args:
            payload (dict): The payload value.

        Returns:
            AdapterResult[dict]: The result produced by the operation.
        """
        pass

    @abstractmethod
    async def export_file(
        self, file_path: str, format_type: str
    ) -> AdapterResult[None]:
        """Export the current model to a file.

        Args:
            file_path (str): Path to the target file.
            format_type (str): The format type value.

        Returns:
            AdapterResult[None]: The result produced by the operation.
        """
        pass

    # Dimension Operations
    @abstractmethod
    async def get_dimension(self, name: str) -> AdapterResult[dict[str, Any]]:
        """Get the value of a dimension.

        Args:
            name (str): The name value.

        Returns:
            AdapterResult[dict[str, Any]]: ``value`` and ``units`` (mm, deg or None).
        """
        pass

    @abstractmethod
    async def set_dimension(
        self, name: str, value: float, configurations: str | list[str] = "this"
    ) -> AdapterResult[dict[str, Any]]:
        """Set the value of a dimension.

        Args:
            name (str): The name value.
            value (float): The value value.
            configurations (str | list[str]): "this", "all" or names.

        Returns:
            AdapterResult[dict[str, Any]]: ``configurations``, the names set in.
        """
        pass

    # Utility Methods
    def update_metrics(self, operation_time: float, success: bool) -> None:
        """Update adapter metrics.

        Args:
            operation_time (float): The operation time value.
            success (bool): The success value.

        Returns:
            None: None.
        """
        self._metrics["operations_count"] += 1
        if not success:
            self._metrics["errors_count"] += 1

        # Update average response time
        current_avg = self._metrics["average_response_time"]
        count = self._metrics["operations_count"]
        self._metrics["average_response_time"] = (
            current_avg * (count - 1) + operation_time
        ) / count

    def get_metrics(self) -> dict[str, Any]:
        """Get adapter metrics.

        Returns:
            dict[str, Any]: A dictionary containing the resulting values.
        """
        return self._metrics.copy()

    # --- Engineering-data and drawing-documentation methods ---

    async def list_model_dimensions(
        self,
        feature_name: str | None = None,
    ) -> AdapterResult[list[dict[str, Any]]]:
        """List every dimension in the active part or assembly.

        Returns:
            AdapterResult[list[dict[str, Any]]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="list_model_dimensions is not implemented by this adapter",
        )

    async def measure_entities(
        self,
        entities: list[str],
    ) -> AdapterResult[dict[str, Any]]:
        """Measure one or two selected entities.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="measure_entities is not implemented by this adapter",
        )

    async def get_material(
        self,
        configuration: str | None = None,
        material: str | None = None,
        database: str | None = None,
    ) -> AdapterResult[dict[str, Any]]:
        """Read the active part's material and its properties, or a library material's.

        Args:
            configuration: Configuration name; the active one when omitted.
            material: A library material to read instead of the part's.
            database: The library to look in first for ``material``.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="get_material is not implemented by this adapter",
        )

    async def set_material(
        self,
        material_name: str,
        database: str | None = None,
        configuration: str | None = None,
    ) -> AdapterResult[dict[str, Any]]:
        """Assign a material to the active part.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="set_material is not implemented by this adapter",
        )

    async def list_available_materials(
        self,
        search: str | None = None,
    ) -> AdapterResult[list[dict[str, str]]]:
        """List materials from the configured material libraries.

        Returns:
            AdapterResult[list[dict[str, str]]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="list_available_materials is not implemented by this adapter",
        )

    async def get_custom_properties(
        self,
        configuration: str | None = None,
    ) -> AdapterResult[dict[str, Any]]:
        """Read the custom properties of the active document.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="get_custom_properties is not implemented by this adapter",
        )

    async def set_custom_property(
        self,
        name: str,
        value: str,
        configuration: str | None = None,
    ) -> AdapterResult[dict[str, Any]]:
        """Create or overwrite one custom property.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="set_custom_property is not implemented by this adapter",
        )

    async def export_flat_pattern(
        self,
        file_path: str,
    ) -> AdapterResult[dict[str, Any]]:
        """Export the active sheet-metal part's flat pattern.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="export_flat_pattern is not implemented by this adapter",
        )

    async def insert_model_dimensions(
        self,
        view_name: str | None = None,
        include_hole_wizard: bool = True,
    ) -> AdapterResult[dict[str, Any]]:
        """Bring model dimensions into drawing views.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="insert_model_dimensions is not implemented by this adapter",
        )

    async def arrange_dimensions(
        self,
        view_name: str | None = None,
    ) -> AdapterResult[dict[str, Any]]:
        """Move drawing dimensions so none overlaps, then verify.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="arrange_dimensions is not implemented by this adapter",
        )

    async def insert_bom_table(
        self,
        view_name: str,
        template_path: str | None = None,
        bom_type: str = "top_level_only",
        x_mm: float | None = None,
        y_mm: float | None = None,
    ) -> AdapterResult[dict[str, Any]]:
        """Insert a BOM table anchored to an assembly drawing view.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="insert_bom_table is not implemented by this adapter",
        )

    async def set_sheet_scale(
        self,
        numerator: float,
        denominator: float,
    ) -> AdapterResult[dict[str, Any]]:
        """Set the active drawing sheet's scale.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="set_sheet_scale is not implemented by this adapter",
        )

    async def add_gtol(
        self,
        characteristic: str,
        tolerance: float,
        x_mm: float,
        y_mm: float,
        diameter_zone: bool = False,
        material_condition: str = "none",
        datums: list[str] | None = None,
        attach_at_mm: tuple[float, float] | None = None,
        dimension: tuple[str, str] | None = None,
    ) -> AdapterResult[dict[str, Any]]:
        """Add a GD&T feature control frame to the active drawing.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="add_gtol is not implemented by this adapter",
        )

    async def add_datum_tag(
        self,
        label: str,
        attach_at_mm: tuple[float, float],
        x_mm: float,
        y_mm: float,
    ) -> AdapterResult[dict[str, Any]]:
        """Add a datum feature symbol on a drawing edge.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="add_datum_tag is not implemented by this adapter",
        )

    async def create_standard_drawing(
        self,
        model_path: str,
        output_dir: str | None = None,
        title: str | None = None,
        subtitle: str | None = None,
        drawing_number: str | None = None,
        author: str = "",
        revision: str = "A",
        company: str = "",
        drawn_date: str | None = None,
        notes: list[str] | None = None,
        include_isometric: bool = True,
        write_model_properties: bool = True,
        title_block_text_height_mm: float | None = None,
        include_bom: bool = False,
    ) -> AdapterResult[dict[str, Any]]:
        """Create a complete standard A3 drawing.

        Returns:
            AdapterResult[dict[str, Any]]: Error unless the adapter implements it.
        """
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error="create_standard_drawing is not implemented by this adapter",
        )
