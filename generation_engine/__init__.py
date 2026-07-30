"""Safe universal 3D generation foundation."""

from .blueprint import (
    deterministic_object_name, revision_token, with_generated_names,
)
from .component_graph import validate_component_graph
from .compiler import compile_blueprint
from .generators import (
    HardSurfaceProductGenerator, InteriorEnvironmentGenerator,
    StylizedCreatureGenerator,
)
from .intent import (
    classify_request, parse_generation_intent, resolve_generation_target,
)
from .models import *
from .registry import GeneratorRegistry
from .scoring import build_generation_quality_report
from .silhouette import measure_silhouette
from .symmetry import apply_controlled_asymmetry
from .validation import validate_blueprint


def build_default_generator_registry() -> GeneratorRegistry:
    from general_3d_engine.generator import GeneralObjectGenerator

    registry = GeneratorRegistry()
    registry.register(InteriorEnvironmentGenerator())
    registry.register(HardSurfaceProductGenerator())
    registry.register(StylizedCreatureGenerator())
    registry.register(GeneralObjectGenerator())
    return registry


__all__ = [
    "GeneratorRegistry", "HardSurfaceProductGenerator",
    "InteriorEnvironmentGenerator",
    "StylizedCreatureGenerator", "build_default_generator_registry",
    "build_generation_quality_report", "classify_request",
    "compile_blueprint", "parse_generation_intent",
    "validate_blueprint", "validate_component_graph", "measure_silhouette",
    "apply_controlled_asymmetry", "with_generated_names",
    "deterministic_object_name", "revision_token",
    "resolve_generation_target",
]
