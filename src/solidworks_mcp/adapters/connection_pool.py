"""Connection pool adapter for managing multiple SolidWorks connections.

Provides connection pooling capabilities to allow parallel SolidWorks operations when
multiple instances are available.
"""

import asyncio
import time
from collections.abc import Awaitable, Callable, Sequence
from datetime import datetime
from typing import Any, TypeVar, cast

from loguru import logger

from .base import (
    AdapterHealth,
    AdapterResult,
    AdapterResultStatus,
    AddSheetParameters,
    AppearanceParameters,
    AppearanceTarget,
    BoundingBoxParameters,
    CombineBodiesParameters,
    CoordinateSystemParameters,
    CutLoftParameters,
    CutRevolveParameters,
    DeleteBodiesParameters,
    DeleteFacesParameters,
    DomeParameters,
    EquationCurveParameters,
    ExtrusionParameters,
    FeatureFolderParameters,
    HelixParameters,
    ListEdgesParameters,
    ListFacesParameters,
    LoftParameters,
    MassProperties,
    ModelSectionParameters,
    ModelViewParameters,
    MotionMotorParameters,
    MotionRunParameters,
    MotionStudyParameters,
    MoveCopyBodyParameters,
    MoveFeatureParameters,
    ParabolaParameters,
    PointMarksParameters,
    RayParameters,
    RevolveParameters,
    RollbackParameters,
    ScaleBodyParameters,
    SectionPropertiesParameters,
    SelectionParameters,
    SolidWorksAdapter,
    SolidWorksFeature,
    SolidWorksModel,
    SplitBodyParameters,
    SweepParameters,
    ThreadParameters,
)
from .entity_ids import Pick
from .study_layers import PoolStudiesMixin

T = TypeVar("T")


class ConnectionPoolAdapter(PoolStudiesMixin, SolidWorksAdapter):
    """Connection pool wrapper for SolidWorks adapters.

    Args:
        adapter_factory (Callable[[], SolidWorksAdapter] | None): Factory callable used to
                                                                  create adapter instances.
                                                                  Defaults to None.
        pool_size (int): Number of adapters to maintain in the pool. Defaults to 3.
        max_retries (int): Maximum number of retry attempts. Defaults to 3.
        create_connection (Callable[[], SolidWorksAdapter] | None): Factory callable used to
                                                                    create a connection.
                                                                    Defaults to None.
        max_size (int | None): Maximum number of items allowed in the pool. Defaults to
                               None.
        timeout (float | None): Maximum time to wait in seconds. Defaults to None.
        config (dict[str, object] | None): Configuration values for the operation. Defaults
                                           to None.

    Attributes:
        _lock (Any): The lock value.
        adapter_factory (Any): The adapter factory value.
        max_retries (Any): The max retries value.
        pool_initialized (Any): The pool initialized value.
        pool_size (Any): The pool size value.
        timeout (Any): The timeout value.
    """

    def __init__(
        self,
        adapter_factory: Callable[[], SolidWorksAdapter] | None = None,
        pool_size: int = 3,
        max_retries: int = 3,
        create_connection: Callable[[], SolidWorksAdapter] | None = None,
        max_size: int | None = None,
        timeout: float | None = None,
        config: dict[str, object] | None = None,
    ) -> None:
        """Initialize the connection pool adapter.

        Args:
            adapter_factory (Callable[[], SolidWorksAdapter] | None): Factory callable used to
                                                                      create adapter instances.
                                                                      Defaults to None.
            pool_size (int): Number of adapters to maintain in the pool. Defaults to 3.
            max_retries (int): Maximum number of retry attempts. Defaults to 3.
            create_connection (Callable[[], SolidWorksAdapter] | None): Factory callable used to
                                                                        create a connection.
                                                                        Defaults to None.
            max_size (int | None): Maximum number of items allowed in the pool. Defaults to
                                   None.
            timeout (float | None): Maximum time to wait in seconds. Defaults to None.
            config (dict[str, object] | None): Configuration values for the operation. Defaults
                                               to None.

        Returns:
            None: None.
        """
        if adapter_factory is None and create_connection is not None:
            adapter_factory = create_connection
        if max_size is not None:
            pool_size = max_size
        if adapter_factory is None:
            from .mock_adapter import MockSolidWorksAdapter

            def adapter_factory() -> MockSolidWorksAdapter:
                """Provide adapter factory support for the connection pool adapter.

                Returns:
                    MockSolidWorksAdapter: The result produced by the operation.
                """

                return MockSolidWorksAdapter(config or {})

        super().__init__(config)
        self.adapter_factory = adapter_factory
        self.pool_size = pool_size
        self.max_retries = max_retries

        self.pool: list[SolidWorksAdapter] = []
        self.available_adapters: asyncio.Queue[SolidWorksAdapter] = asyncio.Queue()
        self.pool_initialized = False
        self._lock = asyncio.Lock()
        self.timeout = timeout if timeout is not None else 30.0

    async def _attempt_async(
        self, operation: Callable[[], Awaitable[T]], default: T | None = None
    ) -> T | None:
        """Run an async operation and return default on failure.

        Args:
            operation (Callable[[], Awaitable[T]]): Callable object executed by the helper.
            default (T | None): Fallback value returned when the operation fails. Defaults to
                                None.

        Returns:
            T | None: The result produced by the operation.
        """
        try:
            return await operation()
        except Exception:
            return default

    async def _attempt_async_with_error(
        self, operation: Callable[[], Awaitable[T]]
    ) -> tuple[T | None, Exception | None]:
        """Run an async operation and return (result, error).

        Args:
            operation (Callable[[], Awaitable[T]]): Callable object executed by the helper.

        Returns:
            tuple[T | None, Exception | None]: A tuple containing the resulting values.
        """
        try:
            return await operation(), None
        except Exception as exc:
            return None, exc

    def _attempt_sync(
        self, operation: Callable[[], T], default: T | None = None
    ) -> T | None:
        """Run a sync operation and return default on failure.

        Args:
            operation (Callable[[], T]): Callable object executed by the helper.
            default (T | None): Fallback value returned when the operation fails. Defaults to
                                None.

        Returns:
            T | None: The result produced by the operation.
        """
        try:
            return operation()
        except Exception:
            return default

    async def _invoke_with_optional_args(
        self,
        adapter: SolidWorksAdapter,
        method_name: str,
        *args: object,
    ) -> object:
        """Invoke adapter method with args, retrying without args on signature mismatch.

        Args:
            adapter (SolidWorksAdapter): Adapter instance used for the operation.
            method_name (str): Name of the method to invoke.
            *args (object): Additional positional arguments forwarded to the call.

        Returns:
            object: The result produced by the operation.
        """
        method = getattr(adapter, method_name)
        try:
            return await method(*args)
        except TypeError:
            return await method()

    async def _replace_failed_adapter(self) -> Exception | None:
        """Create, connect, and return a replacement adapter.

        Returns None on success, or the captured exception on failure.

        Returns:
            Exception | None: The result produced by the operation.
        """
        try:
            new_adapter = self.adapter_factory()
            await new_adapter.connect()
            await self._return_adapter(new_adapter)
            return None
        except Exception as exc:
            return exc

    @property
    def size(self) -> int:
        """Provide size support for the connection pool adapter.

        Returns:
            int: The computed numeric result.
        """
        return len(self.pool)

    @property
    def active_connections(self) -> int:
        """Provide active connections support for the connection pool adapter.

        Returns:
            int: The computed numeric result.
        """
        return max(0, len(self.pool) - self.available_adapters.qsize())

    async def acquire(self) -> SolidWorksAdapter:
        """Provide acquire support for the connection pool adapter.

        Returns:
            SolidWorksAdapter: The result produced by the operation.
        """
        return await self._get_adapter(timeout=self.timeout)

    async def release(self, adapter: SolidWorksAdapter) -> None:
        """Provide release support for the connection pool adapter.

        Args:
            adapter (SolidWorksAdapter): Adapter instance used for the operation.

        Returns:
            None: None.
        """
        await self._return_adapter(adapter)

    async def cleanup(self) -> None:
        """Provide cleanup support for the connection pool adapter.

        Returns:
            None: None.
        """
        await self.disconnect()

    async def _initialize_pool(self) -> None:
        """Initialize the connection pool.

        Returns:
            None: None.
        """
        if self.pool_initialized:
            return

        async with self._lock:
            if self.pool_initialized:
                return  # type: ignore[unreachable]  # double-check locking pattern

            logger.info(f"Initializing connection pool with {self.pool_size} adapters")

            for i in range(self.pool_size):
                try:
                    adapter = self.adapter_factory()
                    await adapter.connect()
                    self.pool.append(adapter)
                    await self.available_adapters.put(adapter)
                    logger.debug(f"Initialized adapter {i + 1}/{self.pool_size}")
                except Exception as e:
                    logger.warning(f"Failed to initialize adapter {i + 1}: {e}")

            self.pool_initialized = True
            logger.info(f"Connection pool initialized with {len(self.pool)} adapters")

    async def _get_adapter(self, timeout: float = 30.0) -> SolidWorksAdapter:
        """Get an available adapter from the pool.

        Args:
            timeout (float): Maximum time to wait in seconds. Defaults to 30.0.

        Returns:
            SolidWorksAdapter: The result produced by the operation.

        Raises:
            Exception: If the operation cannot be completed.
        """
        await self._initialize_pool()

        try:
            adapter = await asyncio.wait_for(
                self.available_adapters.get(), timeout=timeout
            )
            return adapter
        except TimeoutError as err:
            raise Exception(f"No adapter available within {timeout} seconds") from err

    async def _return_adapter(self, adapter: SolidWorksAdapter) -> None:
        """Return an adapter to the pool.

        Args:
            adapter (SolidWorksAdapter): Adapter instance used for the operation.

        Returns:
            None: None.
        """
        await self.available_adapters.put(adapter)

    async def _execute_with_pool(
        self,
        operation_name: str,
        operation: Callable[[SolidWorksAdapter], Awaitable[AdapterResult[T]]],
    ) -> AdapterResult[T]:
        """Build internal execute with pool.

        Args:
            operation_name (str): The operation name value.
            operation (Callable[[SolidWorksAdapter], Awaitable[AdapterResult[T]]]): Callable
                                                                                    object
                                                                                    executed by
                                                                                    the helper.

        Returns:
            AdapterResult[T]: The result produced by the operation.
        """
        retries = 0
        last_error = None

        while retries <= self.max_retries:
            adapter = None
            try:
                adapter = await self._get_adapter()
                result = await operation(adapter)

                # Return adapter to pool
                await self._return_adapter(adapter)

                return result

            except Exception as e:
                last_error = e
                retries += 1

                logger.warning(
                    f"Operation {operation_name} failed (attempt {retries}): {e}"
                )

                if adapter:
                    # Don't return failed adapter to pool, create a new one
                    from .base import SolidWorksAdapter

                    typed_adapter: SolidWorksAdapter = adapter
                    await self._attempt_async(lambda a=typed_adapter: a.disconnect())  # type: ignore[misc]

                    replacement_error = await self._attempt_async(
                        self._replace_failed_adapter
                    )
                    if replacement_error is not None:
                        logger.error(
                            f"Failed to create replacement adapter: {replacement_error}"
                        )

                if retries <= self.max_retries:
                    await asyncio.sleep(1.0 * retries)  # Exponential backoff

        # All retries exhausted
        return AdapterResult(
            status=AdapterResultStatus.ERROR,
            error=f"Operation {operation_name} failed after {self.max_retries} retries: {last_error}",
        )

    async def reset_circuit_breakers(
        self, operation: str | None = None
    ) -> AdapterResult[dict[str, list[str]]]:
        """Reset the circuit breakers of the pooled adapters.

        Every slot may hold the same breaker-wrapped adapter, so each one is
        reset once.

        Args:
            operation: The operation to reset; ``None`` resets every one.

        Returns:
            AdapterResult[dict[str, list[str]]]: ``reset``, the operations that were open.
        """
        was_open: set[str] = set()
        unique = {id(adapter): adapter for adapter in self.pool}
        for adapter in unique.values():
            reset = getattr(adapter, "reset_circuit_breakers", None)
            if reset is not None:
                result = await reset(operation)
                was_open.update((result.data or {}).get("reset", []))
        return AdapterResult(
            status=AdapterResultStatus.SUCCESS, data={"reset": sorted(was_open)}
        )

    # Adapter interface implementation

    async def connect(self) -> None:
        """Initialize the connection pool.

        Returns:
            None: None.
        """
        await self._initialize_pool()

    async def disconnect(self) -> None:
        """Disconnect all adapters in the pool.

        Returns:
            None: None.
        """
        for adapter in self.pool:
            from .base import SolidWorksAdapter

            typed_adapter: SolidWorksAdapter = adapter
            _, error = await self._attempt_async_with_error(
                lambda a=typed_adapter: a.disconnect()  # type: ignore[misc]
            )
            if error is not None:
                logger.warning(f"Error disconnecting adapter: {error}")

        self.pool.clear()

        # Clear the queue
        while not self.available_adapters.empty():
            try:
                self.available_adapters.get_nowait()
            except asyncio.QueueEmpty:
                break

        self.pool_initialized = False

    def is_connected(self) -> bool:
        """Check if pool is initialized.

        Returns:
            bool: True if connected, otherwise False.
        """
        return self.pool_initialized and len(self.pool) > 0

    async def health_check(self) -> AdapterHealth:
        """Get health status of the connection pool.

        Returns:
            AdapterHealth: The result produced by the operation.
        """
        healthy_count = 0
        total_response_time = 0

        if not self.pool_initialized:
            return AdapterHealth(
                healthy=False,
                last_check=datetime.now(),
                error_count=0,
                success_count=0,
                average_response_time=0,
                connection_status="pool_not_initialized",
                metrics={
                    "pool_size": 0,
                    "available_adapters": 0,
                    "healthy_adapters": 0,
                },
            )

        # Check health of all adapters
        for adapter in self.pool:
            from .base import SolidWorksAdapter

            typed_adapter: SolidWorksAdapter = adapter
            health = await self._attempt_async(lambda a=typed_adapter: a.health_check())  # type: ignore[misc]
            if not health:
                continue
            if health.healthy:
                healthy_count += 1
            total_response_time += health.average_response_time

        avg_response_time = total_response_time / len(self.pool) if self.pool else 0

        return AdapterHealth(
            healthy=healthy_count > 0,
            last_check=datetime.now(),
            error_count=len(self.pool) - healthy_count,
            success_count=healthy_count,
            average_response_time=avg_response_time,
            connection_status="pooled",
            metrics={
                "pool_size": len(self.pool),
                "available_adapters": self.available_adapters.qsize(),
                "healthy_adapters": healthy_count,
            },
        )

    # Model operations

    async def open_model(self, file_path: str) -> AdapterResult[SolidWorksModel]:
        """Open model using pool.

        Args:
            file_path (str): Path to the target file.

        Returns:
            AdapterResult[SolidWorksModel]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "open_model", lambda adapter: adapter.open_model(file_path)
        )

    async def close_model(self, save: bool = False) -> AdapterResult[None]:
        """Close model using pool.

        Args:
            save (bool): The save value. Defaults to False.

        Returns:
            AdapterResult[None]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "close_model", lambda adapter: adapter.close_model(save)
        )

    async def save_file(self, file_path: str | None = None) -> AdapterResult[None]:
        """Save model using pool.

        Args:
            file_path (str | None): Path to the target file. Defaults to None.

        Returns:
            AdapterResult[None]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "save_file", lambda adapter: adapter.save_file(file_path)
        )

    # Added in 2.2.0 (#276).
    async def save_copy(self, file_path: str) -> AdapterResult[dict[str, Any]]:
        """Write a copy and keep the original open, using pool."""
        return await self._execute_with_pool(
            "save_copy", lambda adapter: adapter.save_copy(file_path)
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
        """A sheet-metal base flange from a sketch. Using the pool."""
        return await self._execute_with_pool(
            "create_base_flange",
            lambda adapter: adapter.create_base_flange(
                thickness, bend_radius, k_factor, depth, sketch, reverse
            ),
        )

    async def add_edge_flange(
        self,
        edge_point: Pick,
        length: float,
        angle: float = 90.0,
        bend_radius: float | None = None,
        flip: bool = False,
    ) -> AdapterResult[dict[str, Any]]:
        """A flange off the sheet edge nearest a point. Using the pool."""
        return await self._execute_with_pool(
            "add_edge_flange",
            lambda adapter: adapter.add_edge_flange(
                edge_point, length, angle, bend_radius, flip
            ),
        )

    async def create_sketched_bend(
        self,
        angle: float = 90.0,
        bend_radius: float | None = None,
        sketch: str | None = None,
        reverse: bool = False,
    ) -> AdapterResult[dict[str, Any]]:
        """Bend the sheet along a sketched line. Using the pool."""
        return await self._execute_with_pool(
            "create_sketched_bend",
            lambda adapter: adapter.create_sketched_bend(
                angle, bend_radius, sketch, reverse
            ),
        )

    async def set_flat_pattern(self, flat: bool) -> AdapterResult[dict[str, Any]]:
        """Flatten the sheet-metal part, or fold it back. Using the pool."""
        return await self._execute_with_pool(
            "set_flat_pattern",
            lambda adapter: adapter.set_flat_pattern(flat),
        )

    async def get_template_folders(self) -> AdapterResult[dict[str, Any]]:
        """Read the template folders using pool.

        Returns:
            AdapterResult[dict[str, Any]]: The folders and the template extension.
        """
        return await self._execute_with_pool(
            "get_template_folders", lambda adapter: adapter.get_template_folders()
        )

    async def save_as_template(self, file_path: str) -> AdapterResult[dict[str, Any]]:
        """Save the active document as a template using pool.

        Args:
            file_path: The template's full path.

        Returns:
            AdapterResult[dict[str, Any]]: The template written.
        """
        return await self._execute_with_pool(
            "save_as_template", lambda adapter: adapter.save_as_template(file_path)
        )

    async def create_part(
        self,
        name: str | None = None,
        units: str | None = None,
        template: str | None = None,
    ) -> AdapterResult[SolidWorksModel]:
        """Create part using pool.

        Args:
            name (str | None): The name value. Defaults to None.
            units (str | None): The units value. Defaults to None.
            template (str | None): Template file path. Defaults to None.

        Returns:
            AdapterResult[SolidWorksModel]: The result produced by the operation.
        """

        async def _op(adapter: SolidWorksAdapter) -> AdapterResult[SolidWorksModel]:
            """Build internal op.

            Args:
                adapter (SolidWorksAdapter): Adapter instance used for the operation.

            Returns:
                AdapterResult[SolidWorksModel]: The result produced by the operation.
            """
            if template is not None:
                # No zero-arg retry: dropping the template would silently
                # build the document from a different one.
                return await adapter.create_part(name, units, template)
            if name is None and units is None:
                return await adapter.create_part()
            result = await self._invoke_with_optional_args(
                adapter, "create_part", name, units
            )
            return cast(AdapterResult[SolidWorksModel], result)

        return await self._execute_with_pool("create_part", _op)

    async def create_assembly(
        self, name: str | None = None, template: str | None = None
    ) -> AdapterResult[SolidWorksModel]:
        """Create assembly using pool.

        Args:
            name (str | None): The name value. Defaults to None.
            template (str | None): Template file path. Defaults to None.

        Returns:
            AdapterResult[SolidWorksModel]: The result produced by the operation.
        """

        async def _op(adapter: SolidWorksAdapter) -> AdapterResult[SolidWorksModel]:
            """Build internal op.

            Args:
                adapter (SolidWorksAdapter): Adapter instance used for the operation.

            Returns:
                AdapterResult[SolidWorksModel]: The result produced by the operation.
            """
            if template is not None:
                return await adapter.create_assembly(name, template)
            if name is None:
                return await adapter.create_assembly()
            result = await self._invoke_with_optional_args(
                adapter, "create_assembly", name
            )
            return cast(AdapterResult[SolidWorksModel], result)

        return await self._execute_with_pool("create_assembly", _op)

    async def create_drawing(
        self, name: str | None = None, template: str | None = None
    ) -> AdapterResult[SolidWorksModel]:
        """Create drawing using pool.

        Args:
            name (str | None): The name value. Defaults to None.
            template (str | None): Template file path. Defaults to None.

        Returns:
            AdapterResult[SolidWorksModel]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "create_drawing", lambda adapter: adapter.create_drawing(name, template)
        )

    # Feature operations

    async def create_extrusion(
        self, params: ExtrusionParameters
    ) -> AdapterResult[SolidWorksFeature]:
        """Create extrusion using pool.

        Args:
            params (ExtrusionParameters): The params value.

        Returns:
            AdapterResult[SolidWorksFeature]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "create_extrusion", lambda adapter: adapter.create_extrusion(params)
        )

    async def create_cut_extrude(
        self, params: ExtrusionParameters
    ) -> AdapterResult[SolidWorksFeature]:
        """Create cut-extrude using pool."""
        return await self._execute_with_pool(
            "create_cut_extrude", lambda adapter: adapter.create_cut_extrude(params)
        )

    async def add_fillet(
        self, radius: float, edge_names: list[str]
    ) -> AdapterResult[SolidWorksFeature]:
        """Add fillet using pool."""
        return await self._execute_with_pool(
            "add_fillet", lambda adapter: adapter.add_fillet(radius, edge_names)
        )

    async def add_chamfer(
        self,
        distance: float,
        edge_names: list[str],
        angle: float = 45.0,
        flip: bool = False,
    ) -> AdapterResult[SolidWorksFeature]:
        """Add chamfer using pool."""
        return await self._execute_with_pool(
            "add_chamfer",
            lambda adapter: adapter.add_chamfer(distance, edge_names, angle, flip),
        )

    async def get_selected_entities(self) -> AdapterResult[list[dict[str, Any]]]:
        """Report the current UI selection using pool."""
        return await self._execute_with_pool(
            "get_selected_entities", lambda adapter: adapter.get_selected_entities()
        )

    async def select_feature(
        self, feature_name: str, append: bool = False
    ) -> AdapterResult[dict[str, Any]]:
        """Select a named feature using pool."""
        return await self._execute_with_pool(
            "select_feature",
            lambda adapter: adapter.select_feature(feature_name, append),
        )

    async def select_face_edges(
        self,
        point: list[float] | None = None,
        side: str | None = None,
        plane: str | None = None,
        edge_type: str = "all",
        append: bool = False,
    ) -> AdapterResult[dict[str, Any]]:
        """Multi-select a face's edges using pool."""
        return await self._execute_with_pool(
            "select_face_edges",
            lambda adapter: adapter.select_face_edges(
                point, side, plane, edge_type, append
            ),
        )

    async def rebuild_model(
        self, top_level_only: bool = False
    ) -> AdapterResult[dict[str, Any]]:
        """Force a rebuild using pool."""
        return await self._execute_with_pool(
            "rebuild_model", lambda adapter: adapter.rebuild_model(top_level_only)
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
        """Create reference plane using pool."""
        return await self._execute_with_pool(
            "create_reference_plane",
            lambda adapter: adapter.create_reference_plane(
                reference, offset, angle, flip, axis, face_point
            ),
        )

    async def create_axis(self, reference: str) -> AdapterResult[dict[str, Any]]:
        """Create reference axis using pool."""
        return await self._execute_with_pool(
            "create_axis", lambda adapter: adapter.create_axis(reference)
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
        """Create a reference point using pool."""
        return await self._execute_with_pool(
            "create_reference_point",
            lambda adapter: adapter.create_reference_point(
                mode, x, y, z, distance, percent
            ),
        )

    async def mirror_feature(
        self,
        features: list[str],
        mirror_plane: str,
        merge: bool = True,
        mirror_bodies: bool = True,
    ) -> AdapterResult[dict[str, Any]]:
        """Mirror solid bodies or features using pool."""
        return await self._execute_with_pool(
            "mirror_feature",
            lambda adapter: adapter.mirror_feature(
                features, mirror_plane, merge, mirror_bodies
            ),
        )

    async def pattern_circular(
        self,
        features: list[str],
        axis: str,
        count: int,
        angle: float = 360.0,
        equal_spacing: bool = True,
    ) -> AdapterResult[dict[str, Any]]:
        """Pattern features around an axis using pool."""
        return await self._execute_with_pool(
            "pattern_circular",
            lambda adapter: adapter.pattern_circular(
                features, axis, count, angle, equal_spacing
            ),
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
        """Repeat features along one or two directions using pool."""
        return await self._execute_with_pool(
            "pattern_linear",
            lambda adapter: adapter.pattern_linear(
                features,
                direction,
                count,
                spacing,
                direction2,
                count2,
                spacing2,
                reverse,
                reverse2,
            ),
        )

    async def create_shell(
        self,
        thickness: float,
        faces: list[list[float]],
        outward: bool = False,
    ) -> AdapterResult[dict[str, Any]]:
        """Hollow the body to a wall thickness using pool."""
        return await self._execute_with_pool(
            "create_shell",
            lambda adapter: adapter.create_shell(thickness, faces, outward),
        )

    async def add_draft(
        self,
        angle: float,
        faces: list[list[float]],
        neutral_face: list[float],
        reverse: bool = False,
    ) -> AdapterResult[dict[str, Any]]:
        """Draft faces against a neutral face using pool."""
        return await self._execute_with_pool(
            "add_draft",
            lambda adapter: adapter.add_draft(angle, faces, neutral_face, reverse),
        )

    async def create_rib(
        self,
        sketch: str,
        thickness: float,
        both_sides: bool = True,
        flip_material: bool = False,
        normal_to_sketch: bool = False,
    ) -> AdapterResult[dict[str, Any]]:
        """Add a rib from an open sketch using pool."""
        return await self._execute_with_pool(
            "create_rib",
            lambda adapter: adapter.create_rib(
                sketch, thickness, both_sides, flip_material, normal_to_sketch
            ),
        )

    async def list_hole_sizes(
        self,
        standard: str,
        hole_type: str,
        fastener: str | None = None,
        size: str | None = None,
    ) -> AdapterResult[dict[str, Any]]:
        """List the Hole Wizard hole types and sizes using pool."""
        return await self._execute_with_pool(
            "list_hole_sizes",
            lambda adapter: adapter.list_hole_sizes(
                standard, hole_type, fastener, size
            ),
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
        """Add a Hole Wizard hole at a point on a flat face using pool."""
        return await self._execute_with_pool(
            "create_hole",
            lambda adapter: adapter.create_hole(
                face_point,
                hole_type,
                standard,
                size,
                end_condition,
                depth,
                positions,
                fastener,
                face_id,
            ),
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
        """Add a cosmetic thread on a circular edge using pool."""
        return await self._execute_with_pool(
            "add_cosmetic_thread",
            lambda adapter: adapter.add_cosmetic_thread(
                edge_point, size, diameter, end_type, depth, standard
            ),
        )

    async def sketch_convert_entities(
        self,
        edge_points: Sequence[Pick] | None = None,
        face_point: Pick | None = None,
        construction: bool = False,
    ) -> AdapterResult[dict[str, Any]]:
        """Copy model edges or a face outline into the open sketch using pool."""
        return await self._execute_with_pool(
            "sketch_convert_entities",
            lambda adapter: adapter.sketch_convert_entities(
                edge_points, face_point, construction
            ),
        )

    async def create_configuration(
        self,
        name: str,
        parent: str | None = None,
        description: str = "",
        activate: bool = False,
    ) -> AdapterResult[dict[str, Any]]:
        """Add a configuration to the active model using pool."""
        return await self._execute_with_pool(
            "create_configuration",
            lambda adapter: adapter.create_configuration(
                name, parent, description, activate
            ),
        )

    async def activate_configuration(
        self,
        name: str,
    ) -> AdapterResult[dict[str, Any]]:
        """Make a configuration active using pool."""
        return await self._execute_with_pool(
            "activate_configuration",
            lambda adapter: adapter.activate_configuration(name),
        )

    async def delete_configuration(
        self,
        name: str,
    ) -> AdapterResult[dict[str, Any]]:
        """Delete a configuration using pool."""
        return await self._execute_with_pool(
            "delete_configuration",
            lambda adapter: adapter.delete_configuration(name),
        )

    async def list_equations(self) -> AdapterResult[list[dict[str, Any]]]:
        """List the active model's equations using pool."""
        return await self._execute_with_pool(
            "list_equations", lambda adapter: adapter.list_equations()
        )

    async def set_equation(
        self,
        name: str,
        expression: str,
        configurations: str | list[str] = "all",
    ) -> AdapterResult[dict[str, Any]]:
        """Add or change an equation using pool."""
        return await self._execute_with_pool(
            "set_equation",
            lambda adapter: adapter.set_equation(name, expression, configurations),
        )

    async def delete_equation(self, name: str) -> AdapterResult[dict[str, Any]]:
        """Delete an equation using pool."""
        return await self._execute_with_pool(
            "delete_equation", lambda adapter: adapter.delete_equation(name)
        )

    async def active_configuration(
        self,
    ) -> AdapterResult[str]:
        """Read the active configuration's name using pool."""
        return await self._execute_with_pool(
            "active_configuration",
            lambda adapter: adapter.active_configuration(),
        )

    async def create_revolve(
        self, params: RevolveParameters
    ) -> AdapterResult[SolidWorksFeature]:
        """Create revolve using pool.

        Args:
            params (RevolveParameters): The params value.

        Returns:
            AdapterResult[SolidWorksFeature]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "create_revolve", lambda adapter: adapter.create_revolve(params)
        )

    async def create_sweep(
        self, params: SweepParameters
    ) -> AdapterResult[SolidWorksFeature]:
        """Create sweep using pool.

        Args:
            params (SweepParameters): The params value.

        Returns:
            AdapterResult[SolidWorksFeature]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "create_sweep", lambda adapter: adapter.create_sweep(params)
        )

    async def create_cut_sweep(
        self, params: SweepParameters
    ) -> AdapterResult[SolidWorksFeature]:
        """A sweep that removes material. Using the pool."""
        return await self._execute_with_pool(
            "create_cut_sweep", lambda adapter: adapter.create_cut_sweep(params)
        )

    async def create_helix(
        self, params: HelixParameters
    ) -> AdapterResult[dict[str, Any]]:
        """A helix or a flat spiral. Using the pool."""
        return await self._execute_with_pool(
            "create_helix", lambda adapter: adapter.create_helix(params)
        )

    async def list_bodies(self) -> AdapterResult[dict[str, Any]]:
        """The active part's solid bodies. Using the pool."""
        return await self._execute_with_pool(
            "list_bodies", lambda adapter: adapter.list_bodies()
        )

    async def combine_bodies(
        self, params: CombineBodiesParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Combine bodies. Using the pool."""
        return await self._execute_with_pool(
            "combine_bodies", lambda adapter: adapter.combine_bodies(params)
        )

    async def split_body(
        self, params: SplitBodyParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Split bodies. Using the pool."""
        return await self._execute_with_pool(
            "split_body", lambda adapter: adapter.split_body(params)
        )

    async def move_copy_body(
        self, params: MoveCopyBodyParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Move or copy bodies. Using the pool."""
        return await self._execute_with_pool(
            "move_copy_body", lambda adapter: adapter.move_copy_body(params)
        )

    async def delete_bodies(
        self, params: DeleteBodiesParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Delete or keep bodies. Using the pool."""
        return await self._execute_with_pool(
            "delete_bodies", lambda adapter: adapter.delete_bodies(params)
        )

    async def scale_body(
        self, params: ScaleBodyParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Scale bodies. Using the pool."""
        return await self._execute_with_pool(
            "scale_body", lambda adapter: adapter.scale_body(params)
        )

    async def list_faces(
        self, params: ListFacesParameters
    ) -> AdapterResult[dict[str, Any]]:
        """List the part's faces, each with an id and its geometry. Using the pool."""
        return await self._execute_with_pool(
            "list_faces", lambda adapter: adapter.list_faces(params)
        )

    async def list_edges(
        self, params: ListEdgesParameters
    ) -> AdapterResult[dict[str, Any]]:
        """List the part's edges, or one face's, each with an id. Using the pool."""
        return await self._execute_with_pool(
            "list_edges", lambda adapter: adapter.list_edges(params)
        )

    async def list_sketch_entities(
        self, sketch_name: str | None = None
    ) -> AdapterResult[dict[str, Any]]:
        """List the open sketch's entities and relations, or a named sketch's. Using the pool."""
        return await self._execute_with_pool(
            "list_sketch_entities",
            lambda adapter: adapter.list_sketch_entities(sketch_name),
        )

    async def sketch_fully_define(
        self, relations: bool = True, dimensions: bool = True
    ) -> AdapterResult[dict[str, Any]]:
        """Add what the open sketch lacks to be fully defined. Using the pool."""
        return await self._execute_with_pool(
            "sketch_fully_define",
            lambda adapter: adapter.sketch_fully_define(relations, dimensions),
        )

    async def add_parabola(
        self, params: ParabolaParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Draw a parabola in the open sketch. Using the pool."""
        return await self._execute_with_pool(
            "add_parabola", lambda adapter: adapter.add_parabola(params)
        )

    async def add_equation_curve(
        self, params: EquationCurveParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Draw a curve in the open sketch from its equation. Using the pool."""
        return await self._execute_with_pool(
            "add_equation_curve", lambda adapter: adapter.add_equation_curve(params)
        )

    async def create_cut_revolve(
        self, params: CutRevolveParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Cut by turning a closed sketch about an axis. Using the pool."""
        return await self._execute_with_pool(
            "create_cut_revolve", lambda adapter: adapter.create_cut_revolve(params)
        )

    async def create_cut_loft(
        self, params: CutLoftParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Cut by lofting through closed sketches. Using the pool."""
        return await self._execute_with_pool(
            "create_cut_loft", lambda adapter: adapter.create_cut_loft(params)
        )

    async def add_dome(self, params: DomeParameters) -> AdapterResult[dict[str, Any]]:
        """Dome a face. Using the pool."""
        return await self._execute_with_pool(
            "add_dome", lambda adapter: adapter.add_dome(params)
        )

    async def delete_faces(
        self, params: DeleteFacesParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Delete faces and close the gap. Using the pool."""
        return await self._execute_with_pool(
            "delete_faces", lambda adapter: adapter.delete_faces(params)
        )

    async def get_model_view(self) -> AdapterResult[dict[str, Any]]:
        """How the model is shown now. Using the pool."""
        return await self._execute_with_pool(
            "get_model_view", lambda adapter: adapter.get_model_view()
        )

    async def set_model_view(
        self, params: ModelViewParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Turn, draw, zoom or save the view. Using the pool."""
        return await self._execute_with_pool(
            "set_model_view", lambda adapter: adapter.set_model_view(params)
        )

    async def set_display_state(
        self, name: str, create: bool = False
    ) -> AdapterResult[dict[str, Any]]:
        """Switch to a display state. Using the pool."""
        return await self._execute_with_pool(
            "set_display_state", lambda adapter: adapter.set_display_state(name, create)
        )

    async def set_model_section(
        self, params: ModelSectionParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Show the model cut open at a plane. Using the pool."""
        return await self._execute_with_pool(
            "set_model_section", lambda adapter: adapter.set_model_section(params)
        )

    async def create_motion_study(
        self, params: MotionStudyParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Add a Basic Motion study. Using the pool."""
        return await self._execute_with_pool(
            "create_motion_study", lambda adapter: adapter.create_motion_study(params)
        )

    async def add_motion_motor(
        self, params: MotionMotorParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Add a motor to a motion study. Using the pool."""
        return await self._execute_with_pool(
            "add_motion_motor", lambda adapter: adapter.add_motion_motor(params)
        )

    async def measure_motion(
        self, params: MotionRunParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Solve a motion study. Using the pool."""
        return await self._execute_with_pool(
            "measure_motion", lambda adapter: adapter.measure_motion(params)
        )

    async def move_feature(
        self, params: MoveFeatureParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Move a feature in the tree. Using the pool."""
        return await self._execute_with_pool(
            "move_feature", lambda adapter: adapter.move_feature(params)
        )

    async def set_rollback_bar(
        self, params: RollbackParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Move the rollback bar. Using the pool."""
        return await self._execute_with_pool(
            "set_rollback_bar", lambda adapter: adapter.set_rollback_bar(params)
        )

    async def create_feature_folder(
        self, params: FeatureFolderParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Put features into a folder. Using the pool."""
        return await self._execute_with_pool(
            "create_feature_folder",
            lambda adapter: adapter.create_feature_folder(params),
        )

    async def measure_design(
        self, direction: list[float] | None
    ) -> AdapterResult[dict[str, Any]]:
        """Measure the active part for the design rules. Using the pool."""
        return await self._execute_with_pool(
            "measure_design", lambda adapter: adapter.measure_design(direction)
        )

    async def list_ray_hits(
        self, params: RayParameters
    ) -> AdapterResult[dict[str, Any]]:
        """List where a ray meets the part, nearest first. Using the pool."""
        return await self._execute_with_pool(
            "list_ray_hits", lambda adapter: adapter.list_ray_hits(params)
        )

    async def set_selection(
        self, params: SelectionParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Select faces and edges by id, or clear the selection. Using the pool."""
        return await self._execute_with_pool(
            "set_selection", lambda adapter: adapter.set_selection(params)
        )

    async def set_point_marks(
        self, params: PointMarksParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Show coloured marks on the part, or clear them. Using the pool."""
        return await self._execute_with_pool(
            "set_point_marks", lambda adapter: adapter.set_point_marks(params)
        )

    async def set_appearance(
        self, params: AppearanceParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Colour a target, or remove its colour. Using the pool."""
        return await self._execute_with_pool(
            "set_appearance", lambda adapter: adapter.set_appearance(params)
        )

    async def get_appearance(
        self, params: AppearanceTarget
    ) -> AdapterResult[dict[str, Any]]:
        """Read a target's colour. Using the pool."""
        return await self._execute_with_pool(
            "get_appearance", lambda adapter: adapter.get_appearance(params)
        )

    async def create_coordinate_system(
        self, params: CoordinateSystemParameters
    ) -> AdapterResult[dict[str, Any]]:
        """A coordinate system at a point. Using the pool."""
        return await self._execute_with_pool(
            "create_coordinate_system",
            lambda adapter: adapter.create_coordinate_system(params),
        )

    async def create_center_of_mass_point(self) -> AdapterResult[dict[str, Any]]:
        """The Center of Mass point. Using the pool."""
        return await self._execute_with_pool(
            "create_center_of_mass_point",
            lambda adapter: adapter.create_center_of_mass_point(),
        )

    async def create_bounding_box(
        self, params: BoundingBoxParameters
    ) -> AdapterResult[dict[str, Any]]:
        """The Bounding Box feature. Using the pool."""
        return await self._execute_with_pool(
            "create_bounding_box", lambda adapter: adapter.create_bounding_box(params)
        )

    async def get_section_properties(
        self, params: SectionPropertiesParameters
    ) -> AdapterResult[dict[str, Any]]:
        """A face's section properties. Using the pool."""
        return await self._execute_with_pool(
            "get_section_properties",
            lambda adapter: adapter.get_section_properties(params),
        )

    async def list_thread_sizes(self, standard: str) -> AdapterResult[dict[str, Any]]:
        """The thread profiles' sizes. Using the pool."""
        return await self._execute_with_pool(
            "list_thread_sizes", lambda adapter: adapter.list_thread_sizes(standard)
        )

    async def create_thread(
        self, params: ThreadParameters
    ) -> AdapterResult[dict[str, Any]]:
        """A modelled thread. Using the pool."""
        return await self._execute_with_pool(
            "create_thread", lambda adapter: adapter.create_thread(params)
        )

    async def add_thread_size(
        self, standard: str, size: str
    ) -> AdapterResult[dict[str, Any]]:
        """Add a thread size. Using the pool."""
        return await self._execute_with_pool(
            "add_thread_size", lambda adapter: adapter.add_thread_size(standard, size)
        )

    async def list_sheets(self) -> AdapterResult[dict[str, Any]]:
        """The drawing's sheets. Using the pool."""
        return await self._execute_with_pool(
            "list_sheets", lambda adapter: adapter.list_sheets()
        )

    async def add_sheet(
        self, params: AddSheetParameters
    ) -> AdapterResult[dict[str, Any]]:
        """Add a sheet. Using the pool."""
        return await self._execute_with_pool(
            "add_sheet", lambda adapter: adapter.add_sheet(params)
        )

    async def activate_sheet(self, name: str) -> AdapterResult[dict[str, Any]]:
        """Activate a sheet. Using the pool."""
        return await self._execute_with_pool(
            "activate_sheet", lambda adapter: adapter.activate_sheet(name)
        )

    async def create_loft(
        self, params: LoftParameters
    ) -> AdapterResult[SolidWorksFeature]:
        """Create loft using pool.

        Args:
            params (LoftParameters): The params value.

        Returns:
            AdapterResult[SolidWorksFeature]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "create_loft", lambda adapter: adapter.create_loft(params)
        )

    # Sketch operations

    async def create_sketch(
        self,
        plane: str | None,
        face_point: tuple[float, float, float] | str | None = None,
    ) -> AdapterResult[str]:
        """Create sketch using pool.

        Args:
            plane (str | None): The plane's name; None with ``face_point``.
            face_point (tuple[float, float, float] | None): A point in mm on a
                flat face, in place of ``plane``.

        Returns:
            AdapterResult[str]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "create_sketch", lambda adapter: adapter.create_sketch(plane, face_point)
        )

    async def add_line(
        self, x1: float, y1: float, x2: float, y2: float
    ) -> AdapterResult[str]:
        """Add line using pool.

        Args:
            x1 (float): The x1 value.
            y1 (float): The y1 value.
            x2 (float): The x2 value.
            y2 (float): The y2 value.

        Returns:
            AdapterResult[str]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "add_line", lambda adapter: adapter.add_line(x1, y1, x2, y2)
        )

    async def add_centerline(
        self, x1: float, y1: float, x2: float, y2: float
    ) -> AdapterResult[str]:
        """Add centerline using pool.

        Args:
            x1 (float): The x1 value.
            y1 (float): The y1 value.
            x2 (float): The x2 value.
            y2 (float): The y2 value.

        Returns:
            AdapterResult[str]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "add_centerline",
            lambda adapter: adapter.add_centerline(x1, y1, x2, y2),
        )

    async def add_circle(
        self, center_x: float, center_y: float, radius: float
    ) -> AdapterResult[str]:
        """Add circle using pool.

        Args:
            center_x (float): The center x value.
            center_y (float): The center y value.
            radius (float): The radius value.

        Returns:
            AdapterResult[str]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "add_circle", lambda adapter: adapter.add_circle(center_x, center_y, radius)
        )

    async def add_rectangle(
        self, x1: float, y1: float, x2: float, y2: float, from_center: bool = False
    ) -> AdapterResult[str]:
        """Add rectangle using pool.

        Args:
            x1 (float): The x1 value.
            y1 (float): The y1 value.
            x2 (float): The x2 value.
            y2 (float): The y2 value.
            from_center (bool): ``x1``/``y1`` is the centre, ``x2``/``y2`` a corner.

        Returns:
            AdapterResult[str]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "add_rectangle",
            lambda adapter: adapter.add_rectangle(x1, y1, x2, y2, from_center),
        )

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
        """Add arc using pool.

        Args:
            center_x (float): Arc center X coordinate.
            center_y (float): Arc center Y coordinate.
            start_x (float): Arc start X coordinate.
            start_y (float): Arc start Y coordinate.
            end_x (float): Arc end X coordinate.
            end_y (float): Arc end Y coordinate.
            kind (str): ``center``, ``three_point`` or ``tangent``.
            through (tuple[float, float] | None): A point on a three-point arc.

        Returns:
            AdapterResult[str]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "add_arc",
            lambda adapter: adapter.add_arc(
                center_x,
                center_y,
                start_x,
                start_y,
                end_x,
                end_y,
                kind,
                through,
            ),
        )

    async def add_spline(self, points: list[dict[str, float]]) -> AdapterResult[str]:
        """Add spline using pool.

        Args:
            points (list[dict[str, float]]): The points value.

        Returns:
            AdapterResult[str]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "add_spline", lambda adapter: adapter.add_spline(points)
        )

    async def add_polygon(
        self,
        center_x: float,
        center_y: float,
        radius: float,
        sides: int,
        angle: float = 0.0,
    ) -> AdapterResult[str]:
        """Add polygon using pool.

        Args:
            center_x (float): The center x value.
            center_y (float): The center y value.
            radius (float): The radius value.
            sides (int): The sides value.
            angle (float): Degrees the first vertex is turned from +x.

        Returns:
            AdapterResult[str]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "add_polygon",
            lambda adapter: adapter.add_polygon(
                center_x, center_y, radius, sides, angle
            ),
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
        """Add ellipse using pool.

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
        return await self._execute_with_pool(
            "add_ellipse",
            lambda adapter: adapter.add_ellipse(
                center_x, center_y, major_axis, minor_axis, angle, arc
            ),
        )

    async def add_sketch_text(
        self,
        text: str,
        x: float = 0.0,
        y: float = 0.0,
        height: float = 3.5,
        center_at: list[float] | None = None,
    ) -> AdapterResult[dict[str, Any]]:
        """Add sketch text using pool.

        Args:
            text (str): The text; ``$PRP:"name"`` shows a custom property.
            x (float): Start x in mm (sketch coordinates).
            y (float): Start y in mm (the baseline).
            height (float): Letter height in mm.
            center_at (list[float] | None): A model point [x, y, z] in mm for
                the text's middle.

        Returns:
            AdapterResult[dict[str, Any]]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "add_sketch_text",
            lambda adapter: adapter.add_sketch_text(text, x, y, height, center_at),
        )

    async def set_sketch_text(
        self, sketch_name: str, text: str
    ) -> AdapterResult[dict[str, Any]]:
        """Rewrite sketch text using pool.

        Args:
            sketch_name (str): The sketch.
            text (str): The new text.

        Returns:
            AdapterResult[dict[str, Any]]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "set_sketch_text",
            lambda adapter: adapter.set_sketch_text(sketch_name, text),
        )

    async def add_sketch_fillet(
        self, corners: list[list[float]], radius: float
    ) -> AdapterResult[dict[str, Any]]:
        """Round sketch corners using pool."""
        return await self._execute_with_pool(
            "add_sketch_fillet",
            lambda adapter: adapter.add_sketch_fillet(corners, radius),
        )

    async def add_sketch_chamfer(
        self,
        corners: list[list[float]],
        distance: float,
        distance2: float | None = None,
        angle: float | None = None,
    ) -> AdapterResult[dict[str, Any]]:
        """Bevel sketch corners using pool."""
        return await self._execute_with_pool(
            "add_sketch_chamfer",
            lambda adapter: adapter.add_sketch_chamfer(
                corners, distance, distance2, angle
            ),
        )

    async def add_slot(
        self,
        kind: str,
        width: float,
        start: list[float],
        end: list[float],
        center: list[float] | None = None,
    ) -> AdapterResult[str]:
        """Draw a slot using pool."""
        return await self._execute_with_pool(
            "add_slot",
            lambda adapter: adapter.add_slot(kind, width, start, end, center),
        )

    async def sketch_trim(self, point: list[float]) -> AdapterResult[dict[str, Any]]:
        """Trim a sketch entity using pool."""
        return await self._execute_with_pool(
            "sketch_trim", lambda adapter: adapter.sketch_trim(point)
        )

    async def sketch_extend(self, point: list[float]) -> AdapterResult[dict[str, Any]]:
        """Extend a sketch entity using pool."""
        return await self._execute_with_pool(
            "sketch_extend", lambda adapter: adapter.sketch_extend(point)
        )

    async def set_construction_geometry(
        self, entities: list[str], construction: bool = True
    ) -> AdapterResult[dict[str, Any]]:
        """Set construction geometry using pool."""
        return await self._execute_with_pool(
            "set_construction_geometry",
            lambda adapter: adapter.set_construction_geometry(entities, construction),
        )

    async def create_exploded_view(
        self, steps: list[dict[str, Any]] | None = None
    ) -> AdapterResult[dict[str, Any]]:
        """Explode the active assembly, automatically or step by step, and show it, using pool."""
        return await self._execute_with_pool(
            "create_exploded_view", lambda adapter: adapter.create_exploded_view(steps)
        )

    async def set_exploded_view(self, exploded: bool) -> AdapterResult[dict[str, Any]]:
        """Show the assembly's exploded view, or collapse it, using pool."""
        return await self._execute_with_pool(
            "set_exploded_view", lambda adapter: adapter.set_exploded_view(exploded)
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
        """Repeat components along or around a reference axis, using pool."""
        return await self._execute_with_pool(
            "pattern_components",
            lambda adapter: adapter.pattern_components(
                components, axis, count, kind, spacing, angle
            ),
        )

    async def mirror_components(
        self, components: list[str], plane: str
    ) -> AdapterResult[dict[str, Any]]:
        """Mirror components about a plane, as instances of the same parts, using pool."""
        return await self._execute_with_pool(
            "mirror_components",
            lambda adapter: adapter.mirror_components(components, plane),
        )

    async def replace_component(
        self, component: str, file_path: str, all_instances: bool = False
    ) -> AdapterResult[dict[str, Any]]:
        """Swap a component for another part or assembly file, using pool."""
        return await self._execute_with_pool(
            "replace_component",
            lambda adapter: adapter.replace_component(
                component, file_path, all_instances
            ),
        )

    # Forwarded since 2.2.0 (#267: it raised AttributeError before reaching
    # SolidWorks).
    async def pack_and_go_assembly(
        self, source_path: str, target_dir: str
    ) -> AdapterResult[dict[str, Any]]:
        """Copy an assembly and its files into one folder, using pool."""
        return await self._execute_with_pool(
            "pack_and_go_assembly",
            lambda adapter: adapter.pack_and_go_assembly(source_path, target_dir),
        )

    async def set_component_appearance(
        self,
        component: str,
        visible: bool | None = None,
        transparent: bool | None = None,
    ) -> AdapterResult[dict[str, Any]]:
        """Hide or show a component, and make it transparent or opaque, using pool."""
        return await self._execute_with_pool(
            "set_component_appearance",
            lambda adapter: adapter.set_component_appearance(
                component, visible, transparent
            ),
        )

    async def add_balloons(
        self, view_name: str, layout: str = "square"
    ) -> AdapterResult[dict[str, Any]]:
        """Number a drawing view's parts with balloons, one per part, using pool."""
        return await self._execute_with_pool(
            "add_balloons", lambda adapter: adapter.add_balloons(view_name, layout)
        )

    async def sketch_linear_pattern(
        self,
        entities: list[str],
        direction_x: float,
        direction_y: float,
        spacing: float,
        count: int,
    ) -> AdapterResult[str]:
        """Sketch linear pattern using pool.

        Args:
            entities (list[str]): The entities value.
            direction_x (float): The direction x value.
            direction_y (float): The direction y value.
            spacing (float): The spacing value.
            count (int): The count value.

        Returns:
            AdapterResult[str]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "sketch_linear_pattern",
            lambda adapter: adapter.sketch_linear_pattern(
                entities, direction_x, direction_y, spacing, count
            ),
        )

    async def sketch_circular_pattern(
        self,
        entities: list[str],
        angle: float,
        count: int,
    ) -> AdapterResult[str]:
        """Sketch circular pattern using pool.

        Args:
            entities (list[str]): The entities value.
            angle (float): The angle value.
            count (int): The count value.

        Returns:
            AdapterResult[str]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "sketch_circular_pattern",
            lambda adapter: adapter.sketch_circular_pattern(entities, angle, count),
        )

    async def sketch_mirror(
        self, entities: list[str], mirror_line: str
    ) -> AdapterResult[str]:
        """Sketch mirror using pool.

        Args:
            entities (list[str]): The entities value.
            mirror_line (str): The mirror line value.

        Returns:
            AdapterResult[str]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "sketch_mirror",
            lambda adapter: adapter.sketch_mirror(entities, mirror_line),
        )

    async def sketch_offset(
        self,
        entities: list[str],
        offset_distance: float,
        reverse_direction: bool,
    ) -> AdapterResult[str]:
        """Sketch offset using pool.

        Args:
            entities (list[str]): The entities value.
            offset_distance (float): The offset distance value.
            reverse_direction (bool): The reverse direction value.

        Returns:
            AdapterResult[str]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "sketch_offset",
            lambda adapter: adapter.sketch_offset(
                entities, offset_distance, reverse_direction
            ),
        )

    async def add_sketch_constraint(
        self,
        entity1: str,
        entity2: str | None,
        relation_type: str,
        entity3: str | None = None,
    ) -> AdapterResult[str]:
        """Add sketch constraint using pool."""
        return await self._execute_with_pool(
            "add_sketch_constraint",
            lambda adapter: adapter.add_sketch_constraint(
                entity1,
                entity2,
                relation_type,
                entity3,
            ),
        )

    async def add_sketch_dimension(
        self,
        entity1: str,
        entity2: str | None,
        dimension_type: str,
        value: float | str,
    ) -> AdapterResult[str]:
        """Add sketch dimension using pool."""
        return await self._execute_with_pool(
            "add_sketch_dimension",
            lambda adapter: adapter.add_sketch_dimension(
                entity1,
                entity2,
                dimension_type,
                value,
            ),
        )

    async def check_sketch_fully_defined(
        self, sketch_name: str | None = None
    ) -> AdapterResult[dict[str, Any]]:
        """Check sketch definition status using pool."""
        return await self._execute_with_pool(
            "check_sketch_fully_defined",
            lambda adapter: adapter.check_sketch_fully_defined(sketch_name),
        )

    async def exit_sketch(self) -> AdapterResult[None]:
        """Exit sketch using pool.

        Returns:
            AdapterResult[None]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "exit_sketch", lambda adapter: adapter.exit_sketch()
        )

    # Analysis operations

    async def get_mass_properties(self) -> AdapterResult[MassProperties]:
        """Get mass properties using pool.

        Returns:
            AdapterResult[MassProperties]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "get_mass_properties", lambda adapter: adapter.get_mass_properties()
        )

    async def get_model_info(self) -> AdapterResult[dict[str, object]]:
        """Get active model metadata using pool.

        Returns:
            AdapterResult[dict[str, object]]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "get_model_info", lambda adapter: adapter.get_model_info()
        )

    async def list_features(
        self, include_suppressed: bool = False, max_assembly_depth: int = 2
    ) -> AdapterResult[list[dict[str, object]]]:
        """List model features using pool.

        Args:
            include_suppressed (bool): The include suppressed value. Defaults to False.
            max_assembly_depth (int): Sub-assembly recursion depth. Defaults to 2.

        Returns:
            AdapterResult[list[dict[str, object]]]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "list_features",
            lambda adapter: adapter.list_features(
                include_suppressed, max_assembly_depth
            ),
        )

    async def list_configurations(self) -> AdapterResult[list[str]]:
        """List model configurations using pool.

        Returns:
            AdapterResult[list[str]]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "list_configurations", lambda adapter: adapter.list_configurations()
        )

    async def execute_macro(
        self, params: dict[str, Any]
    ) -> AdapterResult[dict[str, Any]]:
        """Provide execute macro support for the connection pool adapter.

        Args:
            params (dict[str, Any]): The params value.

        Returns:
            AdapterResult[dict[str, Any]]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "execute_macro",
            lambda adapter: adapter.execute_macro(params),  # type: ignore[attr-defined]
        )

    # Export operations

    async def export_image(self, payload: dict) -> AdapterResult[dict]:
        """Export viewport image using pool.

        Args:
            payload (dict): The payload value.

        Returns:
            AdapterResult[dict]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "export_image", lambda adapter: adapter.export_image(payload)
        )

    async def export_file(
        self, file_path: str, format_type: str
    ) -> AdapterResult[None]:
        """Export file using pool.

        Args:
            file_path (str): Path to the target file.
            format_type (str): The format type value.

        Returns:
            AdapterResult[None]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "export_file", lambda adapter: adapter.export_file(file_path, format_type)
        )

    # Dimension operations

    async def get_dimension(self, name: str) -> AdapterResult[dict[str, Any]]:
        """Get dimension using pool.

        Args:
            name (str): The name value.

        Returns:
            AdapterResult[dict[str, Any]]: ``value`` and ``units`` (mm, deg or None).
        """
        return await self._execute_with_pool(
            "get_dimension", lambda adapter: adapter.get_dimension(name)
        )

    async def set_dimension(
        self, name: str, value: float, configurations: str | list[str] = "this"
    ) -> AdapterResult[dict[str, Any]]:
        """Set dimension using pool.

        Args:
            name (str): The name value.
            value (float): The value value.
            configurations (str | list[str]): "this", "all" or names.

        Returns:
            AdapterResult[dict[str, Any]]: ``configurations``, the names set in.
        """
        return await self._execute_with_pool(
            "set_dimension",
            lambda adapter: adapter.set_dimension(name, value, configurations),
        )

    async def set_units(self, unit_system: str) -> AdapterResult[dict[str, Any]]:
        """Set document units using pool.

        Args:
            unit_system (str): One of ``mm``, ``cm``, ``m``, ``in``, ``ft``.

        Returns:
            AdapterResult[dict[str, Any]]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "set_units", lambda adapter: adapter.set_units(unit_system)
        )

    async def list_open_documents(self) -> AdapterResult[list[dict[str, Any]]]:
        """List open documents using pool.

        Returns:
            AdapterResult[list[dict[str, Any]]]: The result produced by the
            operation.
        """
        return await self._execute_with_pool(
            "list_open_documents", lambda adapter: adapter.list_open_documents()
        )

    async def activate_document(
        self, title_or_path: str
    ) -> AdapterResult[dict[str, Any]]:
        """Activate an open document using pool.

        Args:
            title_or_path (str): Title, full path, or file name of an open
                document.

        Returns:
            AdapterResult[dict[str, Any]]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "activate_document",
            lambda adapter: adapter.activate_document(title_or_path),
        )

    # Assembly operations

    async def insert_component(
        self, file_path: str, x: float = 0.0, y: float = 0.0, z: float = 0.0
    ) -> AdapterResult[dict[str, Any]]:
        """Insert component using pool.

        Args:
            file_path (str): Path to the target file.
            x (float): X position in millimetres. Defaults to 0.0.
            y (float): Y position in millimetres. Defaults to 0.0.
            z (float): Z position in millimetres. Defaults to 0.0.

        Returns:
            AdapterResult[dict[str, Any]]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "insert_component",
            lambda adapter: adapter.insert_component(file_path, x, y, z),
        )

    async def list_components(self) -> AdapterResult[list[str]]:
        """List components using pool.

        Returns:
            AdapterResult[list[str]]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "list_components", lambda adapter: adapter.list_components()
        )

    async def get_model_geometry_summary(self) -> AdapterResult[dict[str, Any]]:
        """Summarise the active document using pool.

        Returns:
            AdapterResult[dict[str, Any]]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "get_model_geometry_summary",
            lambda adapter: adapter.get_model_geometry_summary(),
        )

    async def get_application_info(self) -> AdapterResult[dict[str, Any]]:
        """Describe the connected SolidWorks using pool.

        Returns:
            AdapterResult[dict[str, Any]]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "get_application_info",
            lambda adapter: adapter.get_application_info(),
        )

    async def create_drawing_view(
        self, payload: Any = None
    ) -> AdapterResult[dict[str, Any]]:
        """Create a drawing view using pool.

        Args:
            payload (Any): Tool payload for the drawing view.

        Returns:
            AdapterResult[dict[str, Any]]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "create_drawing_view", lambda adapter: adapter.create_drawing_view(payload)
        )

    async def add_drawing_view(
        self, payload: Any = None
    ) -> AdapterResult[dict[str, Any]]:
        """Add a drawing view using pool.

        Args:
            payload (Any): Tool payload for the drawing view.

        Returns:
            AdapterResult[dict[str, Any]]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "add_drawing_view", lambda adapter: adapter.add_drawing_view(payload)
        )

    async def create_technical_drawing(
        self, payload: Any = None
    ) -> AdapterResult[dict[str, Any]]:
        """Create standard views using pool.

        Args:
            payload (Any): Tool payload for the technical drawing.

        Returns:
            AdapterResult[dict[str, Any]]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "create_technical_drawing",
            lambda adapter: adapter.create_technical_drawing(payload),
        )

    async def add_note(self, payload: Any = None) -> AdapterResult[dict[str, Any]]:
        """Add a drawing note using pool.

        Args:
            payload (Any): Tool payload for the note.

        Returns:
            AdapterResult[dict[str, Any]]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "add_note", lambda adapter: adapter.add_note(payload)
        )

    async def create_section_view(
        self,
        view: str,
        line_start: list[float],
        line_end: list[float],
        position: list[float],
        label: str | None = None,
    ) -> AdapterResult[dict[str, Any]]:
        """Add a section view cut along a line across a drawing view using pool."""
        return await self._execute_with_pool(
            "create_section_view",
            lambda adapter: adapter.create_section_view(
                view, line_start, line_end, position, label
            ),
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
        """Add a detail view of a circle in a drawing view using pool."""
        return await self._execute_with_pool(
            "create_detail_view",
            lambda adapter: adapter.create_detail_view(
                view, center, radius, position, scale, label
            ),
        )

    async def add_dimension(
        self,
        dimension_type: str,
        entity1_point: list[float],
        position: list[float],
        entity2_point: list[float] | None = None,
    ) -> AdapterResult[dict[str, Any]]:
        """Add one dimension between drawing entities picked at sheet points using pool."""
        return await self._execute_with_pool(
            "add_dimension",
            lambda adapter: adapter.add_dimension(
                dimension_type, entity1_point, position, entity2_point
            ),
        )

    async def auto_dimension_view(
        self,
        view: str,
        scheme: str = "baseline",
    ) -> AdapterResult[dict[str, Any]]:
        """Auto-dimension one drawing view using pool."""
        return await self._execute_with_pool(
            "auto_dimension_view",
            lambda adapter: adapter.auto_dimension_view(view, scheme),
        )

    async def update_sheet_format(
        self,
        sheet_format: str,
        paper_size: str | None = None,
    ) -> AdapterResult[dict[str, Any]]:
        """Change the active sheet's format and paper size, keeping its views using pool."""
        return await self._execute_with_pool(
            "update_sheet_format",
            lambda adapter: adapter.update_sheet_format(sheet_format, paper_size),
        )

    async def update_title_block(
        self,
        fields: dict[str, str],
    ) -> AdapterResult[dict[str, Any]]:
        """Write title-block fields on the active drawing using pool."""
        return await self._execute_with_pool(
            "update_title_block", lambda adapter: adapter.update_title_block(fields)
        )

    async def drawing_report(
        self, part_property: str = "PartNo"
    ) -> AdapterResult[dict[str, Any]]:
        """Read what check_drawing judges on the active drawing using pool."""
        return await self._execute_with_pool(
            "drawing_report",
            lambda adapter: adapter.drawing_report(part_property),
        )

    async def read_drawing(self) -> AdapterResult[dict[str, Any]]:
        """Read the active sheet's content using pool."""
        return await self._execute_with_pool(
            "read_drawing", lambda adapter: adapter.read_drawing()
        )

    async def list_drawing_views(self) -> AdapterResult[list[str]]:
        """List drawing views using pool.

        Returns:
            AdapterResult[list[str]]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "list_drawing_views", lambda adapter: adapter.list_drawing_views()
        )

    async def auto_center_marks(
        self,
        view_name: str,
        mark_holes: bool = True,
        mark_fillets: bool = False,
        mark_slots: bool = True,
    ) -> AdapterResult[dict[str, Any]]:
        """Auto-insert drawing centre marks using pool."""
        return await self._execute_with_pool(
            "auto_center_marks",
            lambda adapter: adapter.auto_center_marks(
                view_name, mark_holes, mark_fillets, mark_slots
            ),
        )

    async def save_body_as_part(
        self, body_name: str, file_path: str
    ) -> AdapterResult[dict[str, Any]]:
        """Save a body to a new part using pool."""
        return await self._execute_with_pool(
            "save_body_as_part",
            lambda adapter: adapter.save_body_as_part(body_name, file_path),
        )

    async def check_interference(
        self, params: Any = None
    ) -> AdapterResult[dict[str, Any]]:
        """Check interference using pool.

        Args:
            params (Any): Optional interference-detection settings.

        Returns:
            AdapterResult[dict[str, Any]]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "check_interference", lambda adapter: adapter.check_interference(params)
        )

    async def delete_feature(self, name: str) -> AdapterResult[dict[str, Any]]:
        """Delete a feature using pool.

        Args:
            name (str): Feature or sketch name.

        Returns:
            AdapterResult[dict[str, Any]]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "delete_feature", lambda adapter: adapter.delete_feature(name)
        )

    async def suppress_feature(
        self, name: str, suppress: bool = True, configurations: str | list[str] = "this"
    ) -> AdapterResult[dict[str, Any]]:
        """Suppress or unsuppress a feature using pool.

        Args:
            name (str): Feature name.
            suppress (bool): True to suppress, False to unsuppress.
            configurations (str | list[str]): "this", "all" or names.

        Returns:
            AdapterResult[dict[str, Any]]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "suppress_feature",
            lambda adapter: adapter.suppress_feature(name, suppress, configurations),
        )

    async def rename_feature(
        self, old_name: str, new_name: str
    ) -> AdapterResult[dict[str, Any]]:
        """Rename a feature using pool.

        Args:
            old_name (str): Current feature name.
            new_name (str): New feature name.

        Returns:
            AdapterResult[dict[str, Any]]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "rename_feature",
            lambda adapter: adapter.rename_feature(old_name, new_name),
        )

    async def undo(self, count: int = 1) -> AdapterResult[dict[str, Any]]:
        """Undo using pool.

        Args:
            count (int): Number of steps to undo.

        Returns:
            AdapterResult[dict[str, Any]]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "undo", lambda adapter: adapter.undo(count)
        )

    async def set_component_state(
        self,
        component: str,
        fixed: bool | None = None,
        flexible: bool | None = None,
    ) -> AdapterResult[dict[str, Any]]:
        """Set a component's state using pool."""
        return await self._execute_with_pool(
            "set_component_state",
            lambda adapter: adapter.set_component_state(component, fixed, flexible),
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
        """Add mate using pool.

        Args:
            component_a (str): First component instance name.
            component_b (str): Second component instance name.
            entity_a (str): Named feature on the first component. Defaults to
                "Front Plane".
            entity_b (str): Named feature on the second component. Defaults to
                "Front Plane".
            mate_type (str): Mate type. Defaults to "coincident".
            alignment (str): Mate alignment. Defaults to "aligned".
            distance (float): Distance in millimetres. Defaults to 0.0.
            angle (float): Angle in degrees. Defaults to 0.0.
            face_a (list[float] | None): A point on a face of the first
                component, in its part coordinates (mm), instead of entity_a.
            face_b (list[float] | None): The same for the second component.

        Returns:
            AdapterResult[dict[str, Any]]: The result produced by the operation.
        """
        return await self._execute_with_pool(
            "add_mate",
            lambda adapter: adapter.add_mate(
                component_a,
                component_b,
                entity_a,
                entity_b,
                mate_type,
                alignment,
                distance,
                angle,
                face_a,
                face_b,
            ),
        )

    # --- Engineering-data and drawing-documentation methods ---

    async def list_model_dimensions(
        self,
        feature_name: str | None = None,
    ) -> AdapterResult[list[dict[str, Any]]]:
        """List every dimension in the active part or assembly using pool."""
        return await self._execute_with_pool(
            "list_model_dimensions",
            lambda adapter: adapter.list_model_dimensions(feature_name),
        )

    async def measure_entities(
        self,
        entities: list[str],
    ) -> AdapterResult[dict[str, Any]]:
        """Measure one or two selected entities using pool."""
        return await self._execute_with_pool(
            "measure_entities",
            lambda adapter: adapter.measure_entities(entities),
        )

    async def get_material(
        self,
        configuration: str | None = None,
        material: str | None = None,
        database: str | None = None,
    ) -> AdapterResult[dict[str, Any]]:
        """Read a part's or a library material using pool."""
        return await self._execute_with_pool(
            "get_material",
            lambda adapter: adapter.get_material(configuration, material, database),
        )

    async def set_material(
        self,
        material_name: str,
        database: str | None = None,
        configuration: str | None = None,
    ) -> AdapterResult[dict[str, Any]]:
        """Assign a material to the active part using pool."""
        return await self._execute_with_pool(
            "set_material",
            lambda adapter: adapter.set_material(
                material_name, database, configuration
            ),
        )

    async def list_available_materials(
        self,
        search: str | None = None,
    ) -> AdapterResult[list[dict[str, str]]]:
        """List materials from the configured material libraries using pool."""
        return await self._execute_with_pool(
            "list_available_materials",
            lambda adapter: adapter.list_available_materials(search),
        )

    async def get_custom_properties(
        self,
        configuration: str | None = None,
    ) -> AdapterResult[dict[str, Any]]:
        """Read the custom properties of the active document using pool."""
        return await self._execute_with_pool(
            "get_custom_properties",
            lambda adapter: adapter.get_custom_properties(configuration),
        )

    async def set_custom_property(
        self,
        name: str,
        value: str,
        configuration: str | None = None,
    ) -> AdapterResult[dict[str, Any]]:
        """Create or overwrite one custom property using pool."""
        return await self._execute_with_pool(
            "set_custom_property",
            lambda adapter: adapter.set_custom_property(name, value, configuration),
        )

    async def export_flat_pattern(
        self,
        file_path: str,
    ) -> AdapterResult[dict[str, Any]]:
        """Export the active sheet-metal part's flat pattern using pool."""
        return await self._execute_with_pool(
            "export_flat_pattern",
            lambda adapter: adapter.export_flat_pattern(file_path),
        )

    async def insert_model_dimensions(
        self,
        view_name: str | None = None,
        include_hole_wizard: bool = True,
    ) -> AdapterResult[dict[str, Any]]:
        """Bring model dimensions into drawing views using pool."""
        return await self._execute_with_pool(
            "insert_model_dimensions",
            lambda adapter: adapter.insert_model_dimensions(
                view_name, include_hole_wizard
            ),
        )

    async def arrange_dimensions(
        self,
        view_name: str | None = None,
    ) -> AdapterResult[dict[str, Any]]:
        """Move drawing dimensions so none overlaps, then verify using pool."""
        return await self._execute_with_pool(
            "arrange_dimensions",
            lambda adapter: adapter.arrange_dimensions(view_name),
        )

    async def insert_bom_table(
        self,
        view_name: str,
        template_path: str | None = None,
        bom_type: str = "top_level_only",
        x_mm: float | None = None,
        y_mm: float | None = None,
    ) -> AdapterResult[dict[str, Any]]:
        """Insert a BOM table anchored to an assembly drawing view using pool."""
        return await self._execute_with_pool(
            "insert_bom_table",
            lambda adapter: adapter.insert_bom_table(
                view_name, template_path, bom_type, x_mm, y_mm
            ),
        )

    async def set_sheet_scale(
        self,
        numerator: float,
        denominator: float,
    ) -> AdapterResult[dict[str, Any]]:
        """Set the active drawing sheet's scale using pool."""
        return await self._execute_with_pool(
            "set_sheet_scale",
            lambda adapter: adapter.set_sheet_scale(numerator, denominator),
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
        """Add a GD&T feature control frame using pool."""
        return await self._execute_with_pool(
            "add_gtol",
            lambda adapter: adapter.add_gtol(
                characteristic,
                tolerance,
                x_mm,
                y_mm,
                diameter_zone,
                material_condition,
                datums,
                attach_at_mm,
                dimension,
            ),
        )

    async def add_datum_tag(
        self,
        label: str,
        attach_at_mm: tuple[float, float],
        x_mm: float,
        y_mm: float,
    ) -> AdapterResult[dict[str, Any]]:
        """Add a datum feature symbol using pool."""
        return await self._execute_with_pool(
            "add_datum_tag",
            lambda adapter: adapter.add_datum_tag(label, attach_at_mm, x_mm, y_mm),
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
        """Create a complete standard A3 drawing using pool."""
        return await self._execute_with_pool(
            "create_standard_drawing",
            lambda adapter: adapter.create_standard_drawing(
                model_path,
                output_dir,
                title,
                subtitle,
                drawing_number,
                author,
                revision,
                company,
                drawn_date,
                notes,
                include_isometric,
                write_model_properties,
                title_block_text_height_mm,
                include_bom,
            ),
        )


class ConnectionPool:
    """Legacy alias class expected by tests.

    Args:
        create_connection (Callable[[], object | Awaitable[object]]): Factory callable used
                                                                      to create a
                                                                      connection.
        max_size (int): Maximum number of items allowed in the pool. Defaults to 3.
        timeout (float): Maximum time to wait in seconds. Defaults to 30.0.

    Attributes:
        _create_connection (Any): The create connection value.
        _max_size (Any): The max size value.
        _timeout (Any): The timeout value.
    """

    def __init__(
        self,
        create_connection: Callable[[], object | Awaitable[object]],
        max_size: int = 3,
        timeout: float = 30.0,
    ) -> None:
        """Initialize the connection pool.

        Args:
            create_connection (Callable[[], object | Awaitable[object]]): Factory callable used
                                                                          to create a
                                                                          connection.
            max_size (int): Maximum number of items allowed in the pool. Defaults to 3.
            timeout (float): Maximum time to wait in seconds. Defaults to 30.0.

        Returns:
            None: None.
        """
        self._create_connection = create_connection
        self._max_size = max_size
        self._timeout = timeout
        self._available: list[object] = []
        self._in_use: set[int] = set()
        self._all_connections: list[object] = []

    @property
    def size(self) -> int:
        """Provide size support for the connection pool.

        Returns:
            int: The computed numeric result.
        """
        return len(self._all_connections)

    @property
    def active_connections(self) -> int:
        """Provide active connections support for the connection pool.

        Returns:
            int: The computed numeric result.
        """
        return len(self._in_use)

    async def _new_connection(self) -> object:
        """Build internal new connection.

        Returns:
            object: The result produced by the operation.
        """
        conn = self._create_connection()
        if asyncio.iscoroutine(conn):
            conn = await conn
        self._all_connections.append(conn)
        return conn

    async def acquire(self) -> object:
        """Provide acquire support for the connection pool.

        Returns:
            object: The result produced by the operation.

        Raises:
            TimeoutError: No connection available within timeout.
        """
        if self._available:
            conn = self._available.pop()
            self._in_use.add(id(conn))
            return conn

        if len(self._all_connections) < self._max_size:
            conn = await self._new_connection()
            self._in_use.add(id(conn))
            return conn

        end_time = time.time() + self._timeout
        while time.time() < end_time:
            if self._available:
                conn = self._available.pop()
                self._in_use.add(id(conn))
                return conn
            await asyncio.sleep(0.01)

        raise TimeoutError("No connection available within timeout")

    async def release(self, conn: object) -> None:
        """Provide release support for the connection pool.

        Args:
            conn (object): The conn value.

        Returns:
            None: None.
        """
        conn_id = id(conn)
        if conn_id in self._in_use:
            self._in_use.remove(conn_id)
            self._available.append(conn)

    async def cleanup(self) -> None:
        """Provide cleanup support for the connection pool.

        Returns:
            None: None.
        """
        for conn in self._all_connections:
            close = getattr(conn, "close", None)
            if close is None:
                continue
            result = close()
            if asyncio.iscoroutine(result):
                await result

        self._available.clear()
        self._in_use.clear()
        self._all_connections.clear()
