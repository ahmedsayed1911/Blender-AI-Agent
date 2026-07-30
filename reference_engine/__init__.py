"""Reference-clip analysis and reusable motion style derivation.

A supplied reference video is measured (frame statistics only -- no pose
tracking, no motion capture) and reduced to a MotionStyleSpecification that
any subject in the system can apply. The reference informs timing, phase
proportions, chain delay and energy; it never supplies geometry or poses.
"""

from .analysis import analyze_video, derive_style
from .models import (
    NEUTRAL_STYLE, MotionPhaseKind, MotionPhaseWindow,
    MotionStyleSpecification, ReferenceMotionAnalysis, SampledFrame,
    ShotBoundary, StyleLevel,
)

__all__ = [
    "NEUTRAL_STYLE", "MotionPhaseKind", "MotionPhaseWindow",
    "MotionStyleSpecification", "ReferenceMotionAnalysis", "SampledFrame",
    "ShotBoundary", "StyleLevel", "analyze_video", "derive_style",
]
