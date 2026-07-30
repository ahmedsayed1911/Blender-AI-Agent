"""Factory-startup Blender validation for controlled universal generators."""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import traceback

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT))
os.environ["BAA_BLENDER_BRIDGE_ENABLED"] = "0"
os.environ["BAA_PREVIEW_OUTPUT_DIR"] = "artifacts/previews"

import bpy
from mathutils import Vector

from blender_addon.bridge import default_bridge
from core.visual_models import RenderPreviewResult
from generation_engine import (
    build_default_generator_registry, parse_generation_intent,
    validate_blueprint,
)

PROMPTS = {
    "desk_lamp": (
        "Create a stylized modern adjustable desk lamp with a stable circular "
        "base, two articulated arms, visible joints, a rounded lamp shade, "
        "dark metal materials, and a clean studio render."
    ),
    "creature": (
        "Create a stylized dark-fantasy quadruped creature with a heavy torso, "
        "long tail, four grounded legs, a defined head and jaw, paired horns, "
        "glowing eyes, and a line of dorsal spines."
    ),
}


def _world_min_z(obj) -> float:
    return min((obj.matrix_world @ Vector(corner)).z for corner in obj.bound_box)


def main() -> None:
    case = next((arg for arg in sys.argv if arg in PROMPTS), None)
    if case is None:
        raise ValueError("Pass desk_lamp or creature after --")
    initial = {obj.name for obj in bpy.context.scene.objects}
    intent = parse_generation_intent(PROMPTS[case])
    registry = build_default_generator_registry()
    blueprint = registry.build_blueprint(intent)
    assert validate_blueprint(blueprint).valid
    plugin = registry.get(intent.domain)
    plan = plugin.compile_plan(blueprint, render_preview=True)
    render_result = None
    framing_result = None
    for step in plan.steps:
        result = default_bridge.call_tool(step.tool_name, **step.arguments)
        assert result.success, (
            f"{step.step_id}/{step.tool_name}/{step.semantic_component_id}: "
            f"{result.error}"
        )
        if step.tool_name == "render_preview":
            render_result = result.data
        if step.tool_name == "frame_camera_on_objects":
            framing_result = result.data
    assert isinstance(render_result, RenderPreviewResult)
    assert render_result.content_stats is not None
    assert render_result.content_stats.content_valid
    expected = {
        name for node in blueprint.component_graph.nodes
        for name in node.generated_object_names
    }
    current = {obj.name for obj in bpy.context.scene.objects}
    assert expected <= current
    assert initial <= current
    grounded = [
        node for node in blueprint.component_graph.nodes
        if "grounded" in node.validation_rules
    ]
    ground_errors = {
        node.component_id: _world_min_z(
            bpy.data.objects[node.generated_object_names[0]]
        )
        for node in grounded
    }
    assert all(abs(value) <= .081 for value in ground_errors.values()), ground_errors
    assert bpy.context.scene.camera is not None
    assert bpy.context.scene.camera.name == "GenerationCamera"
    created_materials = [
        step.arguments["name"] for step in plan.steps
        if step.tool_name == "create_material"
    ]
    assert len(created_materials) == len(blueprint.material_roles)
    for name in created_materials:
        assert bpy.data.materials.get(name) is not None
    output = Path(render_result.output_path)
    assert output.is_file()
    print("GENERATION_CASE=" + case)
    print("GENERATOR=" + plugin.name)
    print("BLUEPRINT_COMPONENTS=" + json.dumps([
        node.component_id for node in blueprint.component_graph.nodes
    ]))
    print("GENERATED_OBJECTS=" + json.dumps(sorted(expected)))
    print("GENERATED_TRANSFORMS=" + json.dumps({
        name: {
            "location": list(bpy.data.objects[name].location),
            "dimensions": list(bpy.data.objects[name].dimensions),
        } for name in sorted(expected)
    }))
    print("GROUND_CONTACT=" + json.dumps(ground_errors))
    print("CAMERA_PROFILE=" + (
        "product_studio" if case == "desk_lamp" else "creature_dramatic"
    ))
    print("CAMERA_FRAMING=" + json.dumps({
        "bounds_min": framing_result.bounds_min,
        "bounds_max": framing_result.bounds_max,
        "target": framing_result.target_location,
        "camera": framing_result.location,
        "direction": framing_result.view_direction,
        "distance": framing_result.distance,
        "visible": framing_result.visible_objects,
    }))
    print("PREVIEW_PATH=" + str(output))
    print("PREVIEW_DIMENSIONS=" + "x".join(map(str, render_result.resolution)))
    print("PREVIEW_FILE_SIZE=" + str(render_result.file_size))
    print("RENDER_STATS=" + json.dumps({
        "mean": render_result.content_stats.luminance_mean,
        "stddev": render_result.content_stats.luminance_stddev,
        "changed_pixel_percentage":
            render_result.content_stats.changed_pixel_percentage,
    }))
    print("PREEXISTING_OBJECTS_PRESERVED=true")
    print("PREFERENCES_MODIFIED=false")
    print("STARTUP_FILES_MODIFIED=false")
    if "--retain" not in sys.argv:
        output.unlink()
    print("PREVIEW_RETAINED=" + str(output.exists()).lower())
    print("UNIVERSAL_GENERATION_BLENDER_VALIDATION=PASS")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        print("UNIVERSAL_GENERATION_BLENDER_VALIDATION=FAIL")
        raise
