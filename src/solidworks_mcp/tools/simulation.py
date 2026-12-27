"""Stress, thermal and fatigue studies with SolidWorks Simulation: experimental.

The tools, what they check and the SolidWorks calls behind them are adapted
from Anoymoboy's SolidworksMCP-python (MIT), with the author's leave and with
thanks: https://github.com/Anoymoboy/SolidworksMCP-python,
``tools/simulation.py`` @ 1671cee5. ``adapters/solidworks/simulation*.py``
credits each function to its commit.

Their numbers are notional at best: nobody here has run them, as the licence we
test with refuses Simulation. ``support_levels.py`` puts that warning on every
tool and result.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastmcp import FastMCP
from pydantic import BaseModel, Field

from ..adapters.base import SolidWorksAdapter
from .document_target import DocumentInput
from .input_compat import CompatInput
from .tool_boundary import (
    normalize_input,
    require_capability,
    require_success,
    with_tool_boundary,
)

Point = Annotated[list[float], Field(min_length=3, max_length=3)]


class ComponentPoint(BaseModel):
    """A point on an assembly's component.

    Attributes:
        component (str): The component.
        point_mm (list[float]): The point.
    """

    component: str = Field(description="Component, as list_components names it")
    point_mm: Point = Field(
        description="[x, y, z] in mm, in the part's own coordinates"
    )


#: A face or body: an id, a point on it, or a point on a component.
Place = str | Point | ComponentPoint
_FACES = (
    "Faces: ids from list_faces or [x, y, z] points on them in mm; in an assembly, "
    "component points"
)


class _NoInput(BaseModel):
    """What a tool without inputs passes on: nothing."""


class StudyInput(CompatInput, DocumentInput):
    """Input schema naming a study.

    Attributes:
        study (str | None): The study.
    """

    study: str | None = Field(
        default=None, description="Study name; omit for the active one"
    )


class CreateStudyInput(CompatInput, DocumentInput):
    """Input schema for a new study.

    Attributes:
        name (str): Its name.
        study_type (Literal): What it works out.
        adaptive (Literal): Whether the mesh refines itself.
        modes (int | None): How many modes to find.
    """

    name: str = Field(min_length=1, description="The new study's name")
    study_type: Literal["static", "frequency", "buckling", "thermal", "fatigue"] = (
        Field(
            default="static",
            description="static: stress and movement. fatigue needs Simulation Standard; "
            "frequency, buckling and thermal need Simulation Professional",
        )
    )
    adaptive: Literal["none", "h"] = Field(
        default="none", description="h refines a static study's mesh as it solves"
    )
    modes: int | None = Field(
        default=None,
        ge=1,
        le=50,
        description="frequency (default 5) and buckling (default 1): modes to find",
    )


class SetStudyMaterialInput(StudyInput):
    """Input schema for a study's material.

    Attributes:
        material_name (str): The material.
        database (str | None): Its library.
        component (str | None): One component of an assembly.
    """

    material_name: str = Field(
        min_length=1, description="Exact name, from list_available_materials"
    )
    database: str | None = Field(
        default=None, description="Material library; omit to search them all"
    )
    component: str | None = Field(
        default=None, description="Assembly: only this component; omit for all"
    )


class SetStudyBeamsInput(StudyInput):
    """Input schema for beams and trusses.

    Attributes:
        bodies (Literal | list): The bodies.
        element (Literal): How they are treated.
        torsional_constant_mm4 (float | None): For beams and trusses.
        shear_factor_y (float | None): For beams and trusses.
        shear_factor_z (float | None): For beams and trusses.
    """

    bodies: Literal["all"] | list[str | Point] = Field(
        default="all",
        description="all structural members, or body names and [x, y, z] points in mm",
    )
    element: Literal["beam", "truss", "solid"] = Field(
        default="beam", description="truss carries pull and push only"
    )
    torsional_constant_mm4: float | None = Field(
        default=None, gt=0, description="mm^4; omit for the profile's own"
    )
    shear_factor_y: float | None = Field(
        default=None, gt=0, description="In the section's y; omit for its own"
    )
    shear_factor_z: float | None = Field(
        default=None, gt=0, description="In the section's z; omit for its own"
    )


class AddFixtureInput(StudyInput):
    """Input schema for a fixture.

    Attributes:
        faces (list): The faces held.
        fixture_type (Literal): How.
    """

    faces: list[Place] = Field(min_length=1, description=_FACES)
    fixture_type: Literal["fixed", "immovable", "roller", "hinge", "symmetry"] = Field(
        default="fixed",
        description="immovable may rotate (shells); roller and symmetry need flat faces, "
        "hinge cylindrical ones",
    )


class AddLoadInput(StudyInput):
    """Input schema for a force, pressure or torque.

    Attributes:
        faces (list | None): The faces loaded.
        load_type (Literal): The load.
        value (float): Its size.
        direction (str): Where it points.
        reverse (bool): Turn it round.
        beams (Literal | list | None): Beams instead of faces.
        per_length (bool): Beams: N/m.
        axis (str | None): A torque's axis.
    """

    faces: list[Place] | None = Field(
        default=None, description=_FACES + ". Give faces or beams"
    )
    load_type: Literal["force", "pressure", "torque"] = Field(
        description="force: the total over all the faces"
    )
    value: float = Field(gt=0, description="N, MPa or N.m")
    direction: str = Field(
        default="normal",
        description="normal pushes into the faces; a force may follow a plane's normal, "
        "e.g. 'Top Plane'",
    )
    reverse: bool = Field(default=False, description="The other way")
    beams: Literal["all"] | list[str | Point] | None = Field(
        default=None,
        description="Beams a force is spread along: all, names or points in mm; needs a "
        "plane as direction",
    )
    per_length: bool = Field(default=False, description="Beams: value is N/m")
    axis: str | None = Field(
        default=None,
        description="torque: a reference axis; omit for the faces' own. Assemblies need it",
    )


class AddRemoteLoadInput(StudyInput):
    """Input schema for a force away from the part.

    Attributes:
        faces (list): The faces that carry it.
        force_n (list[float]): The force.
        location_mm (list[float]): Where it acts.
        connection (Literal): How it reaches the faces.
    """

    faces: list[Place] = Field(min_length=1, description=_FACES)
    force_n: Point = Field(description="[x, y, z] in N, model axes")
    location_mm: Point = Field(description="[x, y, z] in mm where it acts")
    connection: Literal["rigid", "distributed"] = Field(
        description="rigid keeps the faces' shape; distributed lets them bend"
    )


class AddGravityInput(StudyInput):
    """Input schema for gravity.

    Attributes:
        direction (str): A plane.
        reverse (bool): Turn it round.
        acceleration_m_s2 (float | None): Its size.
    """

    direction: str = Field(
        default="Top Plane", description="Plane whose normal it pulls against (down)"
    )
    reverse: bool = Field(default=False, description="Along the normal instead")
    acceleration_m_s2: float | None = Field(
        default=None, gt=0, description="m/s^2; default 9.81"
    )


class AddContactSetInput(StudyInput):
    """Input schema for touching components.

    Attributes:
        faces_a (list): Faces of one component.
        faces_b (list): Faces of the other.
        contact_type (Literal): How they meet.
    """

    faces_a: list[ComponentPoint] = Field(
        min_length=1, description="Points on one component's faces"
    )
    faces_b: list[ComponentPoint] = Field(
        min_length=1, description="Points on the faces they touch, of another component"
    )
    contact_type: Literal["no_penetration", "bonded", "free"] = Field(
        default="no_penetration",
        description="no_penetration may part and slide; free passes through",
    )


class AddBoltConnectorInput(StudyInput):
    """Input schema for a bolt and nut.

    Attributes:
        head_edge (ComponentPoint): The head's hole rim.
        nut_edge (ComponentPoint): The nut's hole rim.
        shank_diameter_mm (float): The shank.
        head_diameter_mm (float | None): The head.
        preload_n (float): The tension.
        material (str): The bolt's.
    """

    head_edge: ComponentPoint = Field(
        description="Point on the rim of the hole under the head"
    )
    nut_edge: ComponentPoint = Field(
        description="Point on the rim under the nut, on another component"
    )
    shank_diameter_mm: float = Field(gt=0, description="Shank diameter, mm")
    head_diameter_mm: float | None = Field(
        default=None,
        gt=0,
        description="Head and nut diameter, mm; omit for SolidWorks's",
    )
    preload_n: float = Field(
        default=1.0, gt=0, description="Tension in N, not a tightening torque"
    )
    material: str = Field(
        default="Alloy Steel", min_length=1, description="From the SolidWorks library"
    )


class AddPinConnectorInput(StudyInput):
    """Input schema for a pin.

    Attributes:
        faces_a (list): One component's hole wall.
        faces_b (list): The other's.
        keyed (bool): Whether it stops turning.
    """

    faces_a: list[ComponentPoint] = Field(
        min_length=1, description="Points on one component's hole wall"
    )
    faces_b: list[ComponentPoint] = Field(
        min_length=1, description="Points on the hole in line with it, of another"
    )
    keyed: bool = Field(default=False, description="Stop the parts turning about it")


class AddMeshControlInput(StudyInput):
    """Input schema for a finer mesh.

    Attributes:
        faces (list | None): Where.
        edges (list | None): Where.
        element_size_mm (float): The size there.
        ratio (float | None): How fast it grows.
    """

    faces: list[Place] | None = Field(
        default=None, description=_FACES + ". Give faces or edges"
    )
    edges: list[Point | ComponentPoint] | None = Field(
        default=None,
        description="Points on edges, mm; in an assembly, component points",
    )
    element_size_mm: float = Field(
        gt=0, description="mm, below the study's own element size"
    )
    ratio: float | None = Field(
        default=None, ge=1.1, le=3, description="How fast elements grow (default 1.5)"
    )


class CreateStudyMeshInput(StudyInput):
    """Input schema for a mesh.

    Attributes:
        quality (Literal): Its elements.
        element_size_mm (float | None): Their size.
        mesher (Literal | None): The mesher.
    """

    quality: Literal["high", "draft"] = Field(
        default="high", description="draft is quicker and less accurate"
    )
    element_size_mm: float | None = Field(
        default=None, gt=0, description="mm; omit for SolidWorks's own"
    )
    mesher: Literal["standard", "curvature", "blended_curvature"] | None = Field(
        default=None, description="Omit to keep the study's; adaptive h needs standard"
    )


class GetStudyResultsInput(StudyInput):
    """Input schema for reading results.

    Attributes:
        reactions (bool): Whether to add up the reactions.
    """

    reactions: bool = Field(
        default=True, description="Add up the reaction force; slow on a fine mesh"
    )


class MeasureStudyPointsInput(StudyInput):
    """Input schema for results at points.

    Attributes:
        points (list): Where to read.
    """

    points: list[Point | ComponentPoint] = Field(
        min_length=1,
        max_length=50,
        description="Points on the model, [x, y, z] in mm; in an assembly, component points",
    )


class DeleteStudyItemInput(StudyInput):
    """Input schema for removing an item.

    Attributes:
        name (str): The item.
    """

    name: str = Field(min_length=1, description="Its name, from list_study_setup")


class AddThermalLoadInput(StudyInput):
    """Input schema for heat.

    Attributes:
        faces (list): The faces.
        load_type (Literal): The kind.
        value (float): Its size.
        ambient_c (float | None): Convection's surroundings.
    """

    faces: list[Place] = Field(min_length=1, description=_FACES)
    load_type: Literal["temperature", "heat_power", "heat_flux", "convection"] = Field(
        description="What happens at the faces; others are insulated"
    )
    value: float = Field(
        description="degC, W, W/m^2, or W/m^2.K for convection's coefficient"
    )
    ambient_c: float | None = Field(
        default=None, description="convection: the surroundings, degC"
    )


class SetThermalTransientInput(StudyInput):
    """Input schema for heat over time.

    Attributes:
        total_time_s (float): How long.
        time_step_s (float): The step.
        initial_temperature_c (float): The start.
    """

    total_time_s: float = Field(gt=0, description="How long, s")
    time_step_s: float = Field(gt=0, description="Step, s; at most 1000 of them")
    initial_temperature_c: float = Field(
        ge=-273.15, description="The whole part's at the start, degC"
    )


class AddFatigueEventInput(StudyInput):
    """Input schema for repeated loading.

    Attributes:
        static_study (str): The stresses repeated.
        cycles (int): How often.
        loading (Literal): Between what.
        loading_ratio (float | None): For ``ratio``.
        scale (float): Multiplies the stresses.
        strength_reduction_factor (float | None): For the whole study.
    """

    static_study: str = Field(min_length=1, description="A solved static study")
    cycles: int = Field(ge=1, description="How many times its load repeats")
    loading: Literal["fully_reversed", "zero_based", "ratio"] = Field(
        default="fully_reversed",
        description="Load to minus load, zero to load, or loading_ratio times it to it",
    )
    loading_ratio: float | None = Field(
        default=None, ge=-1, lt=1, description="ratio: least over greatest stress"
    )
    scale: float = Field(
        default=1.0, gt=0, description="Multiplies the static study's stresses"
    )
    strength_reduction_factor: float | None = Field(
        default=None,
        gt=0,
        le=1,
        description="Lowers the material's strength for finish and notches",
    )


class CreateSolidCopyInput(CompatInput, DocumentInput):
    """Input schema for a plain solid copy.

    Attributes:
        output_path (str | None): Where to save it.
    """

    output_path: str | None = Field(
        default=None,
        description="Full .sldprt path; default '<part>_solid.sldprt' beside the part",
    )


async def call_study_operation(
    adapter: SolidWorksAdapter,
    operation: str,
    input_data: BaseModel,
    done: str,
) -> dict[str, Any]:
    """Run an operation whose arguments are the input's fields.

    Args:
        adapter: The SolidWorks adapter.
        operation: The adapter's method, named as the tool.
        input_data: The checked input.
        done: What to say when it worked.

    Returns:
        dict[str, Any]: The reply, what SolidWorks gave under ``data``.
    """
    require_capability(
        adapter, operation, f"Active adapter doesn't support {operation}"
    )
    values = input_data.model_dump(exclude=set(DocumentInput.model_fields))
    result = await getattr(adapter, operation)(**values)
    require_success(result, context=f"{operation} failed")
    return {
        "status": "success",
        "message": done,
        "data": result.data,
        "execution_time": result.execution_time,
    }


async def register_simulation_tools(
    mcp: FastMCP, adapter: SolidWorksAdapter, config: dict[str, Any]
) -> int:
    """Register the stress study tools.

    Args:
        mcp (FastMCP): The server.
        adapter (SolidWorksAdapter): The SolidWorks adapter.
        config (dict[str, Any]): Server configuration.

    Returns:
        int: How many tools were registered.
    """
    mcp = with_tool_boundary(mcp)

    @mcp.tool()
    async def create_study(input_data: CreateStudyInput) -> dict[str, Any]:
        """Start a SolidWorks Simulation study on the open part or assembly.

        Then `set_study_material`, `add_fixture`, `add_load`, `run_study` and
        `get_study_results`. A thermal study takes `add_thermal_load`, a fatigue study
        `add_fatigue_event`. Sheet metal is meshed as a shell; for a solid mesh start
        from `create_solid_copy`. Needs: an open part or assembly and a licence with
        Simulation. Changes: adds a study and makes it active. Returns: `data` with
        `name`, `study_type`, `material`, `body_treatment` and any `modes`.

        Args:
            input_data: `name`; optional `study_type`, `adaptive` and `modes`.

        Returns:
            dict[str, Any]: The study.
        """
        data = normalize_input(input_data, CreateStudyInput)
        done = f"Study '{data.name}' made ({data.study_type})"
        return await call_study_operation(adapter, "create_study", data, done)

    @mcp.tool()
    async def list_studies() -> dict[str, Any]:
        """List the open document's Simulation studies and how far each is set up.

        Needs: an open part or assembly. Read-only. Returns: `data` with `studies` (each
        with `name`, `study_type`, `active`, `material`, how many fixtures and loads it
        has, `meshed` and `has_results`), `active_study` and `simulation_loaded`, false
        when the add-in isn't loaded; this never loads it.
        """
        return await call_study_operation(
            adapter, "list_studies", _NoInput(), "Studies listed"
        )

    @mcp.tool()
    async def list_study_setup(input_data: StudyInput) -> dict[str, Any]:
        """List a study's fixtures, loads, contact sets, connectors and mesh controls.

        Use it to check a study before `run_study`, and for the names
        `delete_study_item` takes. Needs: a study. Read-only. Returns: `data` with
        `items` (`name`, `kind`, `type`, `entity_count`, `suppressed`) and `counts` for
        each kind.

        Args:
            input_data: Optional `study`.

        Returns:
            dict[str, Any]: The items.
        """
        data = normalize_input(input_data, StudyInput)
        return await call_study_operation(
            adapter, "list_study_setup", data, "Study items listed"
        )

    @mcp.tool()
    async def delete_study_item(input_data: DeleteStudyItemInput) -> dict[str, Any]:
        """Delete one fixture, load, contact set, connector or mesh control from a study.

        Results already solved stay, but no longer match: `run_study` again. Needs: a
        study. Changes: deletes the item; an unknown name deletes nothing. Returns:
        `data` with `removed`, the `counts` left and `results_stale`.

        Args:
            input_data: `name`; optional `study`.

        Returns:
            dict[str, Any]: What was deleted.
        """
        data = normalize_input(input_data, DeleteStudyItemInput)
        done = f"'{data.name}' deleted from the study"
        return await call_study_operation(adapter, "delete_study_item", data, done)

    @mcp.tool()
    async def set_study_material(input_data: SetStudyMaterialInput) -> dict[str, Any]:
        """Set the material of a study and of the part it studies.

        A study keeps the material the part had when it was made, so `set_material`
        doesn't reach it. Needs: a study. Changes: the study's and the part's material.
        Returns: `data` with `material`, `database`, `elastic_modulus_mpa`,
        `poisson_ratio` and `yield_strength_mpa`.

        Args:
            input_data: `material_name`; optional `database`, `component`, `study`.

        Returns:
            dict[str, Any]: The material.
        """
        data = normalize_input(input_data, SetStudyMaterialInput)
        done = f"Study material: {data.material_name}"
        return await call_study_operation(adapter, "set_study_material", data, done)

    @mcp.tool()
    async def set_study_beams(input_data: SetStudyBeamsInput) -> dict[str, Any]:
        """Treat a frame's bodies as beams, trusses or solids in a static study.

        Weldment members already start as beams. A beam's end can't be fixed or loaded:
        put a small separate block there and use its faces. Needs: an open part with a
        study. Changes: how the study treats the bodies, and its joints. Returns: `data`
        with `bodies` (`name`, `element` and section values), `changed`, `beam_count`,
        `body_treatment` and `joints_recalculated`.

        Args:
            input_data: Optional `bodies`, `element`, section values and `study`.

        Returns:
            dict[str, Any]: The study's bodies.
        """
        data = normalize_input(input_data, SetStudyBeamsInput)
        return await call_study_operation(
            adapter, "set_study_beams", data, f"Bodies treated as {data.element}"
        )

    @mcp.tool()
    async def add_fixture(input_data: AddFixtureInput) -> dict[str, Any]:
        """Hold faces still in a study.

        `fixed` stops every movement; the choice changes the answer, so match how the
        real part is held. Find the faces with `list_faces`. Needs: a study. Changes:
        adds a fixture. Returns: `data` with `name`, `fixture_type` and `faces`
        (`surface`, `area_mm2`): check they are the ones you meant.

        Args:
            input_data: `faces`; optional `fixture_type` and `study`.

        Returns:
            dict[str, Any]: The fixture.
        """
        data = normalize_input(input_data, AddFixtureInput)
        done = f"Fixture added ({data.fixture_type})"
        return await call_study_operation(adapter, "add_fixture", data, done)

    @mcp.tool()
    async def add_load(input_data: AddLoadInput) -> dict[str, Any]:
        """Add a force, pressure or torque to a study, on faces or along beams.

        A force is shared by all the faces and a pressure acts on each; both push in. A
        torque turns a shaft's cylindrical faces about their axis, right-handed about the
        reply's `axis_direction`. For a force acting away from the part, use
        `add_remote_load`; for weight, `add_gravity`. Needs: a study. Changes: adds a
        load; a torque may add a reference axis. Returns: `data` with `name`, `value`,
        `units`, `direction` and `faces`, `beams` or `axis`.

        Args:
            input_data: `load_type`, `value` and `faces` or `beams`; the rest is
                optional.

        Returns:
            dict[str, Any]: The load.
        """
        data = normalize_input(input_data, AddLoadInput)
        done = f"Load added ({data.load_type})"
        return await call_study_operation(adapter, "add_load", data, done)

    @mcp.tool()
    async def add_remote_load(input_data: AddRemoteLoadInput) -> dict[str, Any]:
        """Add a force that acts at a point away from the part, carried through faces.

        SolidWorks doesn't read it back: after `run_study`, `reaction_force_n` in
        `get_study_results` should balance it. Needs: a study. Changes: adds a load.
        Returns: `data` with `name`, `force_n`, `location_mm`, `connection` and `faces`.

        Args:
            input_data: `faces`, `force_n`, `location_mm`, `connection`; optional
                `study`.

        Returns:
            dict[str, Any]: The load.
        """
        data = normalize_input(input_data, AddRemoteLoadInput)
        return await call_study_operation(
            adapter, "add_remote_load", data, "Remote load added"
        )

    @mcp.tool()
    async def add_gravity(input_data: AddGravityInput) -> dict[str, Any]:
        """Add the model's own weight to a study, or change the gravity it has.

        The reactions of `get_study_results` should then add up to mass times gravity.
        Needs: a study with a material. Changes: the study's one gravity. Returns: `data`
        with `name`, `direction`, `acceleration_m_s2`, `vector_m_s2` (in the plane's
        axes) and `replaced`.

        Args:
            input_data: Optional `direction`, `reverse`, `acceleration_m_s2`, `study`.

        Returns:
            dict[str, Any]: The gravity.
        """
        data = normalize_input(input_data, AddGravityInput)
        return await call_study_operation(adapter, "add_gravity", data, "Gravity set")

    @mcp.tool()
    async def add_contact_set(input_data: AddContactSetInput) -> dict[str, Any]:
        """Say how two touching components meet in an assembly's study.

        Without one they are bonded, as if glued. Frequency and buckling studies take
        `bonded` only. Needs: an open assembly with a study. Changes: adds a contact set.
        Returns: `data` with `name`, `contact_type`, `faces_a`, `faces_b` and
        `contact_set_count`.

        Args:
            input_data: `faces_a` and `faces_b`; optional `contact_type` and `study`.

        Returns:
            dict[str, Any]: The contact set.
        """
        data = normalize_input(input_data, AddContactSetInput)
        done = f"Contact set added ({data.contact_type})"
        return await call_study_operation(adapter, "add_contact_set", data, done)

    @mcp.tool()
    async def add_bolt_connector(input_data: AddBoltConnectorInput) -> dict[str, Any]:
        """Join two components with a bolt and nut in a study, without modelling the bolt.

        First add an `add_contact_set` between the two, or SolidWorks stops the solve in
        a dialog. Needs: an open assembly with a study and holes in line. Changes: adds a
        bolt. Returns: `data` with `name`, `shank_diameter_mm`, `head_diameter_mm` and
        `preload_n`; its forces come in `connector_forces` of `get_study_results`.

        Args:
            input_data: `head_edge`, `nut_edge`, `shank_diameter_mm`; the rest is
                optional.

        Returns:
            dict[str, Any]: The bolt.
        """
        data = normalize_input(input_data, AddBoltConnectorInput)
        return await call_study_operation(
            adapter, "add_bolt_connector", data, "Bolt added"
        )

    @mcp.tool()
    async def add_pin_connector(input_data: AddPinConnectorInput) -> dict[str, Any]:
        """Join two components with a pin in a study, without modelling the pin.

        Touching parts stay bonded and carry the load themselves unless an
        `add_contact_set` says `free` or `no_penetration`. Needs: an open assembly with a
        study and holes of one size in line. Changes: adds a pin. Returns: `data` with
        `name`, `keyed`, `faces_a` and `faces_b`; its forces come in `connector_forces`
        of `get_study_results`.

        Args:
            input_data: `faces_a` and `faces_b`; optional `keyed` and `study`.

        Returns:
            dict[str, Any]: The pin.
        """
        data = normalize_input(input_data, AddPinConnectorInput)
        return await call_study_operation(
            adapter, "add_pin_connector", data, "Pin added"
        )

    @mcp.tool()
    async def add_mesh_control(input_data: AddMeshControlInput) -> dict[str, Any]:
        """Ask for a finer mesh at faces or edges, where stress peaks.

        Use it at holes, fillets and notches: the general mesh is too coarse for their
        peak. Then `create_study_mesh` again if the study is already meshed. Needs: a
        study. Changes: adds a mesh control. Returns: `data` with `name`,
        `element_size_mm`, `ratio` and `entity_count`.

        Args:
            input_data: `element_size_mm` and `faces` or `edges`; optional `ratio` and
                `study`.

        Returns:
            dict[str, Any]: The mesh control.
        """
        data = normalize_input(input_data, AddMeshControlInput)
        return await call_study_operation(
            adapter, "add_mesh_control", data, "Mesh control added"
        )

    @mcp.tool()
    async def create_study_mesh(input_data: CreateStudyMeshInput) -> dict[str, Any]:
        """Mesh a study at a size of your choice.

        Optional: `run_study` meshes a study that has none. Halve the size and solve
        again; a stress that still moves isn't settled. Needs: a study. Changes: replaces
        the study's mesh. Returns: `data` with `quality`, `mesher`, `element_size_mm`,
        `node_count` and `element_count`.

        Args:
            input_data: Optional `quality`, `element_size_mm`, `mesher` and `study`.

        Returns:
            dict[str, Any]: The mesh.
        """
        data = normalize_input(input_data, CreateStudyMeshInput)
        return await call_study_operation(
            adapter, "create_study_mesh", data, "Study meshed"
        )

    @mcp.tool()
    async def run_study(input_data: StudyInput) -> dict[str, Any]:
        """Solve a study, meshing it first when it has no mesh or the model changed.

        It refuses a study without a material, fixture or load and names what is missing.
        Then read `get_study_results`. Needs: a study set up. Changes: the study's mesh
        and results. Returns: `data` with `solve_seconds`, `meshed_with_defaults` and
        `remeshed_for_new_geometry`.

        Args:
            input_data: Optional `study`.

        Returns:
            dict[str, Any]: The solve.
        """
        data = normalize_input(input_data, StudyInput)
        return await call_study_operation(adapter, "run_study", data, "Study solved")

    @mcp.tool()
    async def get_study_results(input_data: GetStudyResultsInput) -> dict[str, Any]:
        """Read a solved study's largest values.

        Check them by hand before you rely on them: the reactions should balance the
        loads. Needs: a study solved with `run_study`. Read-only. Returns: `data` with
        `study_type` and, for static, `displacement_mm`, `von_mises_mpa`,
        `factor_of_safety` and `reaction_force_n`, plus `connector_forces`,
        `component_stress` or `beam_stress_mpa` where there are any; for frequency and
        buckling, `modes`; for thermal, `temperature_c` and `heat_flux_w_m2`; for fatigue,
        `life_cycles` and `damage_percent`.

        Args:
            input_data: Optional `study` and `reactions`.

        Returns:
            dict[str, Any]: The results.
        """
        data = normalize_input(input_data, GetStudyResultsInput)
        return await call_study_operation(
            adapter, "get_study_results", data, "Study results read"
        )

    @mcp.tool()
    async def measure_study_points(
        input_data: MeasureStudyPointsInput,
    ) -> dict[str, Any]:
        """Read the stress and movement at points of a solved static study.

        Values come from the nearest mesh node. Stay away from fixtures and sharp inside
        corners, where stress grows with the mesh. Needs: a solved static study.
        Read-only. Returns: `data` with `points`, each with `node_mm`, `distance_mm` to
        it, `displacement_mm` and `von_mises_mpa`.

        Args:
            input_data: `points`; optional `study`.

        Returns:
            dict[str, Any]: The values.
        """
        data = normalize_input(input_data, MeasureStudyPointsInput)
        return await call_study_operation(
            adapter, "measure_study_points", data, "Study points read"
        )

    @mcp.tool()
    async def add_thermal_load(input_data: AddThermalLoadInput) -> dict[str, Any]:
        """Hold faces at a temperature, heat them or cool them in a thermal study.

        A steady study needs a temperature or convection somewhere, for the heat to
        leave. Needs: a study of type `thermal` (Simulation Professional). Changes: adds
        a thermal load. Returns: `data` with `name`, `load_type`, `value`, `ambient_c`,
        `faces` and the study's `thermal_loads`.

        Args:
            input_data: `faces`, `load_type`, `value`; `ambient_c` for convection.

        Returns:
            dict[str, Any]: The thermal load.
        """
        data = normalize_input(input_data, AddThermalLoadInput)
        done = f"Thermal load added ({data.load_type})"
        return await call_study_operation(adapter, "add_thermal_load", data, done)

    @mcp.tool()
    async def set_thermal_transient(
        input_data: SetThermalTransientInput,
    ) -> dict[str, Any]:
        """Make a thermal study follow temperatures over time, not only where they settle.

        Take ten or more steps over the time the part needs to warm or cool; fewer lag.
        Needs: a study of type `thermal` (Simulation Professional). Changes: the study's
        times and starting temperature. Returns: `data` with `total_time_s`,
        `time_step_s`, `steps` and `initial_temperature_c`; `get_study_results` then has
        `history`.

        Args:
            input_data: `total_time_s`, `time_step_s`, `initial_temperature_c`; optional
                `study`.

        Returns:
            dict[str, Any]: The times.
        """
        data = normalize_input(input_data, SetThermalTransientInput)
        return await call_study_operation(
            adapter, "set_thermal_transient", data, "Thermal study set to run over time"
        )

    @mcp.tool()
    async def add_fatigue_event(input_data: AddFatigueEventInput) -> dict[str, Any]:
        """Repeat a solved static study's load many times in a fatigue study.

        Of SolidWorks's own materials only 7075-T6 (SN), Ductile Iron (SN) and Gray Cast
        Iron (SN) have the strength curve this needs: set one before the static study.
        Mean stress isn't corrected for. Needs: a study of type `fatigue` and a solved
        static study (Simulation Standard). Changes: adds an event. Returns: `data` with
        `event`, `cycles`, `loading` and `events`.

        Args:
            input_data: `static_study` and `cycles`; the rest is optional.

        Returns:
            dict[str, Any]: The event.
        """
        data = normalize_input(input_data, AddFatigueEventInput)
        done = f"Fatigue event added: {data.cycles} cycles of '{data.static_study}'"
        return await call_study_operation(adapter, "add_fatigue_event", data, done)

    @mcp.tool()
    async def create_solid_copy(input_data: CreateSolidCopyInput) -> dict[str, Any]:
        """Save the open part as a plain solid without its features, and open the copy.

        Use it before `create_study` when sheet metal should be meshed as a solid:
        Simulation always meshes it as a shell. It goes out to Parasolid and back, and
        keeps the material. Face ids don't carry over. Needs: an open part. Changes:
        writes the .sldprt and an .x_t beside it, replacing files of those names, and
        makes the copy active. Returns: `data` with `path`, `parasolid_path`, `material`
        and `volume_mm3` before and after.

        Args:
            input_data: Optional `output_path`.

        Returns:
            dict[str, Any]: The copy.
        """
        data = normalize_input(input_data, CreateSolidCopyInput)
        return await call_study_operation(
            adapter, "create_solid_copy", data, "Solid copy saved and opened"
        )

    return 22
