from .models import AnimationSpecification, AnimationValidationResult
from .presets import get_preset


def validate_animation_specification(
    spec: AnimationSpecification, *, min_fps=12, max_fps=60,
    max_frames=240, max_duration=10, max_targets=80,
):
    errors = []
    preset = get_preset(spec.intent.preset)
    if spec.intent.domain not in preset.supported_domains:
        errors.append("preset does not support generation domain")
    if not min_fps <= spec.intent.fps <= max_fps:
        errors.append("FPS is outside safe limits")
    if not preset.minimum_duration <= spec.intent.duration_seconds \
            <= min(preset.maximum_duration, max_duration):
        errors.append("duration is outside preset limits")
    frames = round(spec.intent.duration_seconds*spec.intent.fps)
    if frames > max_frames:
        errors.append("frame count exceeds safe limit")
    if not spec.targets or len(spec.targets) > max_targets:
        errors.append("animated target count is outside safe limits")
    if any(value < 64 or value > 2048 for value in spec.intent.resolution):
        errors.append("resolution is outside safe limits")
    return AnimationValidationResult(not errors, tuple(errors))
