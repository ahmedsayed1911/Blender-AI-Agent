"""Declarative per-archetype anatomy templates.

Each template is a bounded set of counts and scale knobs -- never
coordinates. Structural diversity between creature kinds comes from these
numbers plus the shared placement engine in :mod:`anatomy_engine.layout`,
not from per-creature hardcoded geometry.
"""

from __future__ import annotations

from dataclasses import dataclass

from .models import AnatomyArchetype

_TERMINALS = {"paw", "claw", "hand", "foot"}
_SYMMETRIES = {"bilateral_pairs", "radial", "none"}


@dataclass(frozen=True, slots=True)
class ArchetypeTemplate:
    body_cores: int
    neck_segments: int
    has_jaw: bool
    mandibles: int
    horns: int
    ears: int
    eyes: int
    dorsal_spines: int
    limb_count: int
    limb_chain_depth: int
    limb_symmetry: str
    limb_terminal: str
    arm_count: int
    wings: bool
    wing_fingers: int
    tail_segments: int
    torso_length: float
    torso_width: float
    torso_height: float
    stance_height: float
    limb_length: float

    def __post_init__(self) -> None:
        if self.body_cores not in (1, 2, 3):
            raise ValueError("body_cores must be 1, 2, or 3")
        if not 0 <= self.neck_segments <= 4:
            raise ValueError("neck_segments out of range")
        if self.limb_count not in (0, 2, 4, 6, 8):
            raise ValueError("limb_count must be 0, 2, 4, 6, or 8")
        if self.arm_count not in (0, 2):
            raise ValueError("arm_count must be 0 or 2")
        if self.limb_symmetry not in _SYMMETRIES:
            raise ValueError("unsupported limb symmetry")
        if self.limb_terminal not in _TERMINALS:
            raise ValueError("unsupported limb terminal kind")
        if not 0 <= self.tail_segments <= 6:
            raise ValueError("tail_segments out of range")
        if not 0 <= self.wing_fingers <= 4:
            raise ValueError("wing_fingers out of range")
        if any(value <= 0 for value in (
            self.torso_length, self.torso_width, self.torso_height,
            self.stance_height,
        )):
            raise ValueError("torso and stance dimensions must be positive")
        if self.limb_count > 0 and self.limb_length <= 0:
            raise ValueError("limb_length must be positive when limbs exist")


ARCHETYPE_TEMPLATES: dict[AnatomyArchetype, ArchetypeTemplate] = {
    AnatomyArchetype.QUADRUPED_BEAST: ArchetypeTemplate(
        body_cores=3, neck_segments=1, has_jaw=True, mandibles=0, horns=2,
        ears=0, eyes=2, dorsal_spines=4, limb_count=4, limb_chain_depth=2,
        limb_symmetry="bilateral_pairs", limb_terminal="paw", arm_count=0,
        wings=False, wing_fingers=0, tail_segments=1,
        torso_length=2.25, torso_width=.95, torso_height=.95,
        stance_height=1.18, limb_length=1.58,
    ),
    AnatomyArchetype.DRAGON: ArchetypeTemplate(
        body_cores=3, neck_segments=3, has_jaw=True, mandibles=0, horns=2,
        ears=0, eyes=2, dorsal_spines=5, limb_count=4, limb_chain_depth=2,
        limb_symmetry="bilateral_pairs", limb_terminal="claw", arm_count=0,
        wings=True, wing_fingers=3, tail_segments=5,
        torso_length=2.6, torso_width=1.05, torso_height=1.05,
        stance_height=1.3, limb_length=1.7,
    ),
    AnatomyArchetype.SPIDER: ArchetypeTemplate(
        body_cores=2, neck_segments=0, has_jaw=False, mandibles=2, horns=0,
        ears=0, eyes=4, dorsal_spines=0, limb_count=8, limb_chain_depth=2,
        limb_symmetry="radial", limb_terminal="claw", arm_count=0,
        wings=False, wing_fingers=0, tail_segments=0,
        torso_length=1.1, torso_width=.75, torso_height=.55,
        stance_height=.55, limb_length=1.0,
    ),
    AnatomyArchetype.SERPENT: ArchetypeTemplate(
        body_cores=1, neck_segments=0, has_jaw=True, mandibles=0, horns=0,
        ears=0, eyes=2, dorsal_spines=0, limb_count=0, limb_chain_depth=0,
        limb_symmetry="none", limb_terminal="paw", arm_count=0,
        wings=False, wing_fingers=0, tail_segments=6,
        torso_length=1.6, torso_width=.55, torso_height=.5,
        stance_height=.45, limb_length=0.01,
    ),
    AnatomyArchetype.BIPED_MONSTER: ArchetypeTemplate(
        body_cores=3, neck_segments=1, has_jaw=True, mandibles=0, horns=0,
        ears=2, eyes=2, dorsal_spines=0, limb_count=2, limb_chain_depth=2,
        limb_symmetry="bilateral_pairs", limb_terminal="foot", arm_count=2,
        wings=False, wing_fingers=0, tail_segments=0,
        torso_length=1.1, torso_width=.85, torso_height=1.3,
        stance_height=1.75, limb_length=1.6,
    ),
}

_KEYWORDS: tuple[tuple[tuple[str, ...], AnatomyArchetype], ...] = (
    (("dragon", "wyvern"), AnatomyArchetype.DRAGON),
    (("spider", "arachnid"), AnatomyArchetype.SPIDER),
    (("serpent", "snake"), AnatomyArchetype.SERPENT),
    (("biped", "humanoid", "golem", "ogre"), AnatomyArchetype.BIPED_MONSTER),
)


def classify_archetype(raw_request: str) -> AnatomyArchetype:
    """Deterministic keyword classification; unmatched text falls back to
    the generalized quadruped_beast archetype (matches prior behavior)."""
    lowered = raw_request.lower()
    for keywords, archetype in _KEYWORDS:
        if any(keyword in lowered for keyword in keywords):
            return archetype
    return AnatomyArchetype.QUADRUPED_BEAST
