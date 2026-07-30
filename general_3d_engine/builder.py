"""Assemble semantic objects from bounded pattern requests.

One code path builds every object. It walks a recipe's pattern list, expands
each through the grammar, and validates the result. It contains no knowledge
of any specific object kind.
"""

from __future__ import annotations

from dataclasses import replace

from .grammar import PatternRequest, SYMMETRY_BY_PATTERN, expand_pattern
from .limits import MAX_PATTERN_REQUESTS
from .models import (
    ObjectFamily, ObjectSpecification, SemanticRelation, SymmetryGroup,
    SymmetryKind,
)
from .recipes import ObjectRecipe, classify_family, get_recipe
from .validation import validate_object_specification


def build_from_requests(
    object_id: str, family: ObjectFamily, description: str,
    overall_dimensions, root: PatternRequest,
    parts: tuple[PatternRequest, ...], *, assumptions: tuple[str, ...] = (),
) -> ObjectSpecification:
    """Expand a bounded list of pattern requests into a validated object."""
    requests = (root, *parts)
    if len(requests) > MAX_PATTERN_REQUESTS:
        raise ValueError(
            f"pattern request count exceeds {MAX_PATTERN_REQUESTS}"
        )
    components = []
    symmetry_groups: dict[str, tuple[SymmetryKind, list[str]]] = {}
    patterns_used: list[str] = []

    for request in requests:
        produced = expand_pattern(request)
        patterns_used.append(request.pattern)
        kind = SYMMETRY_BY_PATTERN.get(request.pattern)
        for component in produced:
            components.append(component)
            if component.symmetry_group and kind is not None:
                entry = symmetry_groups.setdefault(
                    component.symmetry_group, (kind, [])
                )
                entry[1].append(component.component_id)

    relations = tuple(
        SemanticRelation(
            f"rel_{component.parent_id}_{component.component_id}",
            component.parent_id, component.component_id, component.attachment,
        )
        for component in components if component.parent_id is not None
    )
    # A lone part is not a symmetry group: a radial pattern with count=1
    # emits one component, which carries no mirror relationship.
    groups = tuple(
        SymmetryGroup(group_id, kind, tuple(members))
        for group_id, (kind, members) in symmetry_groups.items()
        if len(members) >= 2
    )
    solo = {
        member for _, (_, members) in symmetry_groups.items()
        if len(members) < 2 for member in members
    }
    if solo:
        components = [
            replace(component, symmetry_group=None)
            if component.component_id in solo else component
            for component in components
        ]
    specification = ObjectSpecification(
        object_id=object_id, family=family, description=description,
        components=tuple(components), relations=relations,
        symmetry_groups=groups, overall_dimensions=tuple(overall_dimensions),
        patterns_used=tuple(dict.fromkeys(patterns_used)),
        assumptions=assumptions,
    )
    result = validate_object_specification(specification)
    if not result.valid:
        raise ValueError("; ".join(result.errors))
    return specification


def build_object(
    prompt: str, *, family: ObjectFamily | None = None,
    recipe: ObjectRecipe | None = None,
) -> ObjectSpecification:
    """Build a semantic object for a prompt using the shared composition path."""
    resolved_family = family or classify_family(prompt)
    resolved_recipe = recipe or get_recipe(resolved_family)
    object_id = f"{resolved_family.value.replace('_', '-')}-object"
    return build_from_requests(
        object_id, resolved_family, prompt.strip()[:200],
        resolved_recipe.overall_dimensions, resolved_recipe.root,
        resolved_recipe.parts,
        assumptions=(
            "Structure composed from bounded reusable patterns.",
            "Procedural composition; not sculpted or production topology.",
        ),
    )
