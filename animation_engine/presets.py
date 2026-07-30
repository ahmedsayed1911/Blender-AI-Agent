from .models import AnimationPreset, AnimationPresetName


_COMMON = ("preset-based object animation", "no rigging or skinning")
PRESETS = {
    # Turntable and orbit are geometry-agnostic, so general objects qualify.
    AnimationPresetName.TURNTABLE_360: AnimationPreset(
        AnimationPresetName.TURNTABLE_360, "1.0",
        ("hard_surface_product", "stylized_creature", "general_object"),
        ("owned_mesh",), ("create_turntable_animation", "render_video"),
        4, 8, 24, 120, "fixed camera", "static", _COMMON),
    AnimationPresetName.CAMERA_ORBIT: AnimationPreset(
        AnimationPresetName.CAMERA_ORBIT, "1.0",
        ("hard_surface_product", "stylized_creature", "general_object"),
        ("owned_camera", "owned_mesh"),
        ("create_camera_orbit_animation", "render_video"),
        4, 8, 24, 120, "bounded orbit", "static", _COMMON),
    AnimationPresetName.PRODUCT_REVEAL: AnimationPreset(
        AnimationPresetName.PRODUCT_REVEAL, "1.0",
        ("hard_surface_product", "general_object"),
        ("owned_camera", "owned_mesh"),
        ("create_product_reveal_animation", "render_video"),
        4, 8, 24, 144, "bounded hero orbit", "static", _COMMON),
    AnimationPresetName.CREATURE_IDLE: AnimationPreset(
        AnimationPresetName.CREATURE_IDLE, "1.0",
        ("stylized_creature",), ("owned_mesh",),
        ("create_creature_idle_animation", "render_video"),
        3, 6, 24, 96, "fixed camera", "static",
        _COMMON + ("object-level idle only",)),
}


def get_preset(name):
    try:
        return PRESETS[AnimationPresetName(name)]
    except (KeyError, ValueError) as exc:
        raise ValueError(f"Unsupported animation preset: {name}") from exc


def list_presets():
    return tuple(PRESETS.values())
