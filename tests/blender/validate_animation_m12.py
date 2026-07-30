"""Factory-startup real MP4 validation for controlled animation presets."""
from pathlib import Path
import sys, traceback
import bpy
PROJECT=Path(__file__).resolve().parents[2]
if str(PROJECT) not in sys.path: sys.path.insert(0,str(PROJECT))
from blender_addon.tools import _build_default_registry
from core.serialization import to_json_compatible
from animation_engine import build_animation_specification
from generation_engine import build_default_generator_registry,parse_generation_intent
from generation_engine.compiler import compile_blueprint

PROMPTS={
"lamp":"Create a modern adjustable desk lamp",
"creature":"Create a stylized dark fantasy quadruped creature"}

def main():
    subject=sys.argv[-1] if sys.argv[-1] in PROMPTS else "lamp"
    initial={obj.name for obj in bpy.context.scene.objects}
    registry=_build_default_registry()
    blueprint=build_default_generator_registry().build_blueprint(
        parse_generation_intent(PROMPTS[subject]))
    plan=compile_blueprint(blueprint,render_preview=False,
        job_id=f"job-{subject}",revision_id=f"rev-{subject}",
        refinement_level="presentation")
    for step in plan.steps: registry.call(step.tool_name,**step.arguments)
    registry.call("configure_render",engine="BLENDER_EEVEE_NEXT",
        resolution_x=128,resolution_y=128,resolution_percentage=100,
        samples=8,transparent_background=False,file_format="PNG")
    names=[node.generated_object_names[0] for node in blueprint.component_graph.nodes]
    common=dict(plan_id=blueprint.blueprint_id,job_id=f"job-{subject}",
        revision_id=f"rev-{subject}",frame_start=1,frame_end=25,fps=12)
    if subject=="lamp":
        created=registry.call("create_turntable_animation",**common,
            object_names=names,pivot=[0,0,0],clockwise=False,
            angle_degrees=360,interpolation="linear")
    else:
        spec=build_animation_specification(blueprint,preset="creature_idle",
            plan_id=blueprint.blueprint_id,job_id=f"job-{subject}",
            revision_id=f"rev-{subject}",duration_seconds=4,fps=12)
        created=registry.call("create_creature_idle_animation",**common,
            torso_names=list(spec.idle.torso_names),
            head_names=list(spec.idle.head_names),
            tail_names=list(spec.idle.tail_names),vertical_amplitude=.035,
            head_degrees=3,tail_degrees=7,jaw_degrees=2,
            interpolation="ease_in_out")
    created=to_json_compatible(created)
    for action_name in created["action_names"]:
        action=bpy.data.actions[action_name]
        assert action["baa_owned"] is True
        assert action["baa_revision_id"]==f"rev-{subject}"
    bpy.context.scene.frame_set(1)
    first={name:tuple(bpy.data.objects[name].matrix_world) for name in created["target_names"]}
    bpy.context.scene.frame_set(25)
    final={name:tuple(bpy.data.objects[name].matrix_world) for name in created["target_names"]}
    assert first==final
    result=to_json_compatible(registry.call("render_video",
        output_name=f"m12-{subject}",container="MP4",width=128,height=128,
        quality="draft",overwrite=True))
    assert result["success"] and Path(result["output_path"]).is_file()
    assert result["file_size"]>1024 and result["mime_type"]=="video/mp4"
    assert initial<={obj.name for obj in bpy.context.scene.objects}
    print("M12_SUBJECT=",subject)
    print("M12_PRESET=",created["preset"])
    print("M12_ACTIONS=",len(created["action_names"]))
    print("M12_KEYFRAMES=",created["keyframe_count"])
    print("M12_LOOP_COMPATIBLE=",created["loop_compatible"])
    print("M12_VIDEO=",result["output_path"])
    print("M12_THUMBNAIL=",result["thumbnail_path"])
    print("M12_FRAMES=",result["frame_count"])
    print("M12_FPS=",result["fps"])
    print("M12_BYTES=",result["file_size"])
    print("M12_SHA256=",result["sha256"])
    print("M12_FACTORY_PRESERVED=",sorted(initial))
    print("M12_VALIDATION=PASS")

if __name__=="__main__":
    try: main()
    except Exception:
        traceback.print_exc();sys.exit(1)
