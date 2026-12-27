"""Grouped SolidWorks mixins for the PyWin32 adapter."""

from .appearance import SolidWorksAppearanceMixin
from .assembly import SolidWorksAssemblyMixin
from .bodies import SolidWorksBodiesMixin
from .configurations import SolidWorksConfigurationsMixin
from .design_measure import SolidWorksDesignMeasureMixin
from .documentation import SolidWorksDocumentationMixin
from .drawing_pack import SolidWorksDrawingPackMixin
from .drawing_review import SolidWorksDrawingReviewMixin
from .drawing_sheets import SolidWorksDrawingSheetsMixin
from .drawing_standard import SolidWorksDrawingStandardMixin
from .entity_refs import SolidWorksEntityIdsMixin
from .equations import SolidWorksEquationsMixin
from .features import SolidWorksFeaturesMixin
from .io import SolidWorksIOMixin
from .model_views import SolidWorksModelViewsMixin
from .motion import SolidWorksMotionMixin
from .part_features import SolidWorksPartFeaturesMixin
from .point_marks import SolidWorksPointMarksMixin
from .reference_extras import SolidWorksReferenceExtrasMixin
from .selection import SolidWorksSelectionMixin
from .sheet_metal import SolidWorksSheetMetalMixin
from .sketch import SolidWorksSketchMixin
from .sketch_curves import SolidWorksSketchCurvesMixin
from .sketch_inspection import SolidWorksSketchInspectionMixin
from .solid_edits import SolidWorksSolidEditsMixin
from .swept import SolidWorksSweptMixin
from .templates import SolidWorksTemplatesMixin
from .threads import SolidWorksThreadsMixin
from .topology import SolidWorksTopologyMixin
from .tree_edits import SolidWorksTreeEditsMixin

__all__ = [
    "SolidWorksAppearanceMixin",
    "SolidWorksEntityIdsMixin",
    "SolidWorksTopologyMixin",
    "SolidWorksDesignMeasureMixin",
    "SolidWorksAssemblyMixin",
    "SolidWorksBodiesMixin",
    "SolidWorksConfigurationsMixin",
    "SolidWorksDocumentationMixin",
    "SolidWorksDrawingPackMixin",
    "SolidWorksDrawingSheetsMixin",
    "SolidWorksDrawingStandardMixin",
    "SolidWorksEquationsMixin",
    "SolidWorksFeaturesMixin",
    "SolidWorksIOMixin",
    "SolidWorksPartFeaturesMixin",
    "SolidWorksPointMarksMixin",
    "SolidWorksReferenceExtrasMixin",
    "SolidWorksSelectionMixin",
    "SolidWorksSheetMetalMixin",
    "SolidWorksSketchCurvesMixin",
    "SolidWorksSketchInspectionMixin",
    "SolidWorksSketchMixin",
    "SolidWorksSolidEditsMixin",
    "SolidWorksTreeEditsMixin",
    "SolidWorksDrawingReviewMixin",
    "SolidWorksModelViewsMixin",
    "SolidWorksMotionMixin",
    "SolidWorksSweptMixin",
    "SolidWorksTemplatesMixin",
    "SolidWorksThreadsMixin",
]
