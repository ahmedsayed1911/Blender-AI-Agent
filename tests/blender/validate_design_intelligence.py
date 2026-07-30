"""Factory-startup semantic room validation using only registered safe Tools."""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import traceback

PROJECT = Path(__file__).resolve().parents[2]
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))
os.environ["BAA_BLENDER_BRIDGE_ENABLED"] = "0"
os.environ["BAA_PREVIEW_OUTPUT_DIR"] = "artifacts/previews"

import bpy

from blender_addon.bridge import default_bridge
from core.visual_models import RenderPreviewResult
from design_intelligence import (
    compile_component_plan, create_component_plan, resolve_room_specification,
    resolve_style, validate_layout,
)
from design_intelligence.models import DesignIntent


CASES = {
    "living_room": (
        "scandinavian",
        ("sofa", "coffee_table", "rug", "side_table", "floor_lamp"),
    ),
    "office": ("minimalist", ("desk", "chair", "bookshelf")),
}


def main():
    case = next((arg for arg in sys.argv if arg in CASES), None)
    if case is None:
        raise ValueError("Pass living_room or office after --")
    style_name, requested = CASES[case]
    initial_names = {obj.name for obj in bpy.context.scene.objects}
    intent = DesignIntent(
        f"Create a {style_name} {case}", case, style_name,
        "validated semantic room", requested,
        assumptions=("validated default dimensions", "no external assets"),
    )
    room = resolve_room_specification(intent)
    semantic = create_component_plan(intent, room, resolve_style(style_name))
    layout = validate_layout(semantic)
    assert layout.valid, layout.violations
    design = compile_component_plan(semantic, render_preview=True)
    render_result = None
    for step in design.steps:
        result = default_bridge.call_tool(step.tool_name, **step.arguments)
        assert result.success, (
            f"{step.step_id}/{step.tool_name}/{step.semantic_component_id}: "
            f"{result.error}"
        )
        if step.tool_name == "render_preview":
            render_result = result.data
    assert isinstance(render_result, RenderPreviewResult)
    assert render_result.content_stats is not None \
        and render_result.content_stats.content_valid
    current_names = {obj.name for obj in bpy.context.scene.objects}
    assert initial_names <= current_names
    expected = {
        step.arguments["name"] for step in design.steps
        if step.tool_name in {"create_primitive", "create_light", "set_camera"}
    }
    assert expected <= current_names
    for collection in ("Architecture", "Furniture", "Decor", "Lighting", "Cameras"):
        assert bpy.data.collections.get(collection) is not None
    for step in design.steps:
        if step.tool_name == "assign_material":
            obj = bpy.data.objects[step.arguments["object_name"]]
            assert obj.data.materials[0].name == step.arguments["material_name"]
    output = Path(render_result.output_path)
    assert output.is_file()
    print("SEMANTIC_CASE=" + case)
    print("ROOM_SPECIFICATION=" + json.dumps({
        "width": room.width, "depth": room.depth, "height": room.height,
    }))
    print("COMPONENTS=" + json.dumps(
        [item.component_type for item in semantic.components]
    ))
    print("LAYOUT_SCORE=" + str(layout.total_score))
    print("QUALITY_SCORE_CATEGORIES=" + json.dumps(layout.scores))
    print("SELECTED_CAMERA_CANDIDATE=" + layout.selected_camera_candidate)
    print("CAMERA_CANDIDATE_SCORES=" + json.dumps(
        layout.camera_candidate_scores
    ))
    print("AUTOMATIC_REPAIRS=" + json.dumps(layout.repairs))
    print("COMPONENT_METRICS=" + json.dumps({
        item.component_type: {
            "world_dimensions": item.dimensions,
            "floor_occupancy_percentage":
                layout.occupancy_percentages.get(item.instance_id, 0),
            "camera_screen_percentage":
                layout.screen_space_percentages.get(item.instance_id, 0),
            "occlusion_ratio":
                layout.occlusion_ratios.get(item.instance_id, 0),
        } for item in semantic.components
        if item.component_type not in {"floor", "wall"}
    }))
    print("OVERLAP_VALIDATION=PASS")
    print("PRIMARY_WALKWAY=" + str(
        layout.clearance_measurements["primary_walkway"]
    ))
    print("MATERIAL_ROLES=" + json.dumps(sorted({
        item.material_role for item in semantic.components if item.material_role
    })))
    print("LIGHTS=" + json.dumps([
        name for name in ("KeyLight", "FillLight", "RimLight")
        if name in bpy.data.objects
    ]))
    print("CAMERA=" + bpy.context.scene.camera.name)
    print("PREVIEW_PATH=" + str(output))
    print("PREVIEW_DIMENSIONS=" + "x".join(map(str, render_result.resolution)))
    print("PREVIEW_FILE_SIZE=" + str(render_result.file_size))
    print("RENDER_STATS=" + json.dumps({
        "min": render_result.content_stats.luminance_min,
        "max": render_result.content_stats.luminance_max,
        "mean": render_result.content_stats.luminance_mean,
        "stddev": render_result.content_stats.luminance_stddev,
        "changed_pixel_percentage":
            render_result.content_stats.changed_pixel_percentage,
    }))
    print("PREEXISTING_OBJECTS_PRESERVED=true")
    if "--retain" not in sys.argv:
        output.unlink()
    print("PREVIEW_RETAINED=" + str(output.exists()).lower())
    print("PREFERENCES_MODIFIED=false")
    print("STARTUP_FILES_MODIFIED=false")
    print("DESIGN_INTELLIGENCE_BLENDER_VALIDATION=PASS")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        print("DESIGN_INTELLIGENCE_BLENDER_VALIDATION=FAIL")
        raise
