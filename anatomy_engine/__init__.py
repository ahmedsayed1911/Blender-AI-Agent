"""Semantic creature anatomy: prompt archetype -> ComponentNode graph.

Pure Python, no bpy. Sits between GenerationIntent and ComponentGraph:
classify_archetype -> build_anatomy_graph -> compile_anatomy_to_components.
"""

from .archetypes import ARCHETYPE_TEMPLATES, ArchetypeTemplate, classify_archetype
from .builder import build_anatomy_graph
from .layout import compile_anatomy_to_components
from .models import (
    AnatomyArchetype, AnatomyEdge, AnatomyGraph, AnatomyNode,
    AnatomySpecification, AnatomyValidationResult, AppendageSpecification,
    NodeKind, SegmentChain, SurfaceFeature, SymmetryGroup,
)
from .validation import validate_anatomy_specification

__all__ = [
    "ARCHETYPE_TEMPLATES", "ArchetypeTemplate", "classify_archetype",
    "build_anatomy_graph", "compile_anatomy_to_components",
    "AnatomyArchetype", "AnatomyEdge", "AnatomyGraph", "AnatomyNode",
    "AnatomySpecification", "AnatomyValidationResult",
    "AppendageSpecification", "NodeKind", "SegmentChain", "SurfaceFeature",
    "SymmetryGroup", "validate_anatomy_specification",
]
