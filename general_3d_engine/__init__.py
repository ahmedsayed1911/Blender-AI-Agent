"""General compositional 3D generation.

Prompt -> object family -> bounded composition patterns -> semantic object ->
placed components -> the existing controlled geometry pipeline. Pure Python,
no bpy, no executable geometry descriptions.
"""

from .architecture_validation import (
    ArchitectureFeatureReport, evaluate_architecture_features,
)
from .builder import build_from_requests, build_object
from .camera import select_camera_framing
from .grammar import (
    CONCEPT_PATTERNS, PATTERNS, PatternRequest, expand_pattern,
)
from .layout import (
    compile_to_component_nodes, ground_offset, measure_bounds,
    place_components,
)
from .materials import (
    MATERIAL_LIBRARY, material_object_name, material_parameters,
    resolve_material_role,
)
from .models import (
    AttachmentKind, CameraFraming, GeometryHint, ObjectFamily,
    ObjectSpecification, SemanticComponent, SemanticRelation,
    StructuralQualityReport, StructureValidationResult, SymmetryGroup,
    SymmetryKind,
)
from .planner import (
    PLANNER_INSTRUCTIONS, STRUCTURE_SCHEMA, build_planner_prompt,
    parse_structure_plan,
)
from .recipes import (
    DEFAULT_FAMILY, RECIPES, ObjectRecipe, classify_family, get_recipe,
    match_family,
)
from .resolver import StructureResolution, resolve_structure
from .validation import (
    build_structural_quality_report, validate_object_specification,
)

__all__ = [
    "ArchitectureFeatureReport",
    "evaluate_architecture_features",
    "AttachmentKind", "CONCEPT_PATTERNS", "CameraFraming", "DEFAULT_FAMILY",
    "GeometryHint", "match_family",
    "MATERIAL_LIBRARY", "ObjectFamily", "ObjectRecipe", "ObjectSpecification",
    "PATTERNS", "PLANNER_INSTRUCTIONS", "PatternRequest", "RECIPES",
    "STRUCTURE_SCHEMA", "SemanticComponent", "SemanticRelation",
    "StructuralQualityReport", "StructureResolution",
    "StructureValidationResult", "SymmetryGroup", "SymmetryKind",
    "build_from_requests", "build_object", "build_planner_prompt",
    "build_structural_quality_report",
    "classify_family", "compile_to_component_nodes", "expand_pattern",
    "get_recipe", "ground_offset", "material_object_name",
    "material_parameters", "measure_bounds", "parse_structure_plan",
    "place_components", "resolve_material_role", "resolve_structure",
    "select_camera_framing", "validate_object_specification",
]
