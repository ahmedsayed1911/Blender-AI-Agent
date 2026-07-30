"""Resolve a prompt into a validated semantic object.

Policy decides which source to trust:

* A prompt whose keywords identify a known family uses that family's
  deterministic recipe, so familiar objects are reproducible.
* Anything else uses the planner-proposed structure, which is what lets the
  system build objects nobody wrote a recipe for.
* A malformed, unsafe, or missing proposal always degrades to a deterministic
  recipe rather than failing the job.

The model never decides this; it only ever supplies a structure proposal that
must survive validation.
"""

from __future__ import annotations

from dataclasses import dataclass

from .builder import build_from_requests, build_object
from .models import ObjectSpecification
from .planner import parse_structure_plan
from .recipes import (
    DEFAULT_FAMILY, get_recipe, match_family, named_recipe,
)


@dataclass(frozen=True, slots=True)
class StructureResolution:
    specification: ObjectSpecification
    source: str
    family_matched: bool
    planner_rejected_reason: str | None = None


def _from_recipe(prompt: str, family, source, rejection=None):
    # A family may offer several data-driven layouts (a castle and a
    # watchtower are both architecture); the prompt picks which.
    recipe = named_recipe(prompt) or get_recipe(family)
    specification = build_object(prompt, family=family, recipe=recipe)
    return StructureResolution(
        specification, source, family is not DEFAULT_FAMILY, rejection
    )


def resolve_structure(
    prompt: str, planner_payload: str | dict | None = None, *,
    prefer_planner: bool = False,
) -> StructureResolution:
    """Build a semantic object from policy plus an optional planner proposal."""
    known_family = match_family(prompt)
    if known_family is not None and not prefer_planner:
        return _from_recipe(prompt, known_family, "deterministic_recipe")

    rejection: str | None = None
    if planner_payload is not None:
        try:
            family, root, parts = parse_structure_plan(planner_payload)
            specification = build_from_requests(
                f"{family.value.replace('_', '-')}-object", family,
                prompt.strip()[:200], (1.0, 1.0, 1.0), root, parts,
                assumptions=(
                    "Structure proposed by the planner and validated by policy.",
                    "Procedural composition; not sculpted or production topology.",
                ),
            )
            return StructureResolution(
                specification, "planner", known_family is not None
            )
        except (ValueError, TypeError, KeyError) as exc:
            rejection = str(exc)[:300]

    family = known_family or DEFAULT_FAMILY
    return _from_recipe(
        prompt, family,
        "deterministic_recipe" if rejection is None else "deterministic_fallback",
        rejection,
    )
