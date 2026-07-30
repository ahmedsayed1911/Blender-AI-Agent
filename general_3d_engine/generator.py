"""Generator plugin exposing general composition to the existing registry."""

from __future__ import annotations

from dataclasses import dataclass

from generation_engine.models import (
    GenerationBlueprint, GenerationDomain, GenerationIntent,
    GenerationValidationResult,
)
from generation_engine.validation import validate_blueprint

from .adapter import blueprint_from_specification, supported_animation_presets
from .models import ObjectFamily
from .resolver import resolve_structure


@dataclass(frozen=True, slots=True)
class GeneralObjectGenerator:
    """One plugin for every object family.

    There is deliberately no per-noun generator: the family only selects
    declarative composition data, and a single code path builds them all.
    """

    domain = GenerationDomain.GENERAL_OBJECT
    name = "general-composition"
    version = "1.0"
    supported_categories = tuple(item.value for item in ObjectFamily)
    supported_styles = ("general", "game_stylized", "realistic_blockout")
    supported_features = (
        "composition_grammar", "bilateral_symmetry", "radial_symmetry",
        "stacked_sections", "segmented_chains", "semantic_materials",
        "deterministic_camera",
    )
    limitations = (
        "procedural composition; not sculpted or production topology",
        "no rigging, UV unwrapping, or texture generation",
        "structural correctness only; artistic quality is not measured",
    )
    required_tools = (
        "create_profiled_segment", "create_polyline_tube",
        "create_lathed_profile", "create_material", "assign_material",
        "create_light", "set_camera", "frame_camera_on_objects",
        "isolate_revision_render", "configure_render", "render_preview",
    )
    maximum_complexity = 56

    def build_blueprint(self, intent: GenerationIntent) -> GenerationBlueprint:
        payload = None
        extras = getattr(intent, "structure_payload", None)
        if isinstance(extras, (str, dict)):
            payload = extras
        resolution = resolve_structure(intent.raw_request, payload)
        return blueprint_from_specification(
            resolution.specification, style=intent.style,
            detail_level=intent.detail_level,
        )

    def validate_blueprint(self, blueprint) -> GenerationValidationResult:
        return validate_blueprint(blueprint)

    def compile_plan(self, blueprint, **kwargs):
        from generation_engine.compiler import compile_blueprint

        return compile_blueprint(blueprint, **kwargs)

    def animation_presets(self, family: ObjectFamily) -> tuple[str, ...]:
        return supported_animation_presets(family)
