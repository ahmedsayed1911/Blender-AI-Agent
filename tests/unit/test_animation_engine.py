import pytest
from animation_engine import (
    build_animation_specification, compile_animation_plan, get_preset,
    list_presets, validate_animation_specification,
)
from animation_engine.models import AnimationPresetName
from core.tools.animation import build_animation_tools
from generation_engine import build_default_generator_registry, parse_generation_intent

LAMP="Create a modern adjustable desk lamp"
CREATURE="Create a stylized dark fantasy quadruped creature"
DRAGON="Create a dark fantasy dragon with wings, horns, and a long tail"
SPIDER="Create a giant spider with mandibles and many legs"

def blueprint(prompt):
    return build_default_generator_registry().build_blueprint(
        parse_generation_intent(prompt))

def test_preset_registry_and_unsupported_rejection():
    assert {item.name for item in list_presets()}==set(AnimationPresetName)
    with pytest.raises(ValueError,match="Unsupported"):
        get_preset("raw_keyframes")

@pytest.mark.parametrize("prompt,preset",[
    (LAMP,"turntable_360"),(LAMP,"camera_orbit"),
    (LAMP,"product_reveal"),(CREATURE,"creature_idle")])
def test_specs_compile_to_allowlisted_tools(prompt,preset):
    spec=build_animation_specification(
        blueprint(prompt),preset=preset,plan_id="plan",job_id="job",
        revision_id="revision",duration_seconds=4,fps=24,resolution=(512,512))
    plan=compile_animation_plan(spec)
    assert validate_animation_specification(spec).valid
    assert len(plan.operations)==2
    assert plan.operations[-1].tool_name=="render_video"
    assert not any(key in str(plan).lower() for key in ("data_path","driver","expression","python"))

def test_domain_and_timing_limits():
    with pytest.raises(ValueError,match="does not support"):
        build_animation_specification(
            blueprint(LAMP),preset="creature_idle",plan_id="plan",job_id="job",
            revision_id="revision",duration_seconds=4,fps=24)
    with pytest.raises(ValueError,match="duration"):
        build_animation_specification(
            blueprint(LAMP),preset="turntable_360",plan_id="plan",job_id="job",
            revision_id="revision",duration_seconds=2,fps=24)

def test_tools_are_strict_confirmed_and_reject_bad_frames_paths():
    tools={tool.metadata.name:tool for tool in build_animation_tools()}
    assert all(tool.metadata.requires_confirmation and tool.metadata.mutates_scene
               and not tool.metadata.safe_to_parallelize
               and tool.metadata.input_schema["additionalProperties"] is False
               for tool in tools.values())
    with pytest.raises(ValueError,match="frame_end"):
        tools["create_turntable_animation"].execute(
            plan_id="plan",job_id="job",revision_id="revision",
            object_names=["Subject"],pivot=[0,0,0],clockwise=False,
            angle_degrees=360,frame_start=10,frame_end=2,fps=24,
            interpolation="linear")
    with pytest.raises(ValueError,match="unsafe"):
        tools["render_video"].execute(
            output_name="../escape",container="MP4",width=512,height=512,
            quality="medium",overwrite=True)

@pytest.mark.parametrize("prompt",[DRAGON,SPIDER,CREATURE])
def test_idle_targets_are_discovered_from_anatomy_tags(prompt):
    """Idle targets come from anatomy tags, not hardcoded component ids, so
    every archetype yields non-empty, non-overlapping motion groups."""
    plan_blueprint=blueprint(prompt)
    spec=build_animation_specification(
        plan_blueprint,preset="creature_idle",plan_id="plan",job_id="job",
        revision_id="revision",duration_seconds=4,fps=24)
    torso=set(spec.idle.torso_names)
    head=set(spec.idle.head_names)
    tail=set(spec.idle.tail_names)
    assert torso and head and tail
    assert not (torso&head) and not (torso&tail) and not (head&tail)
    owned={node.generated_object_names[0]
           for node in plan_blueprint.component_graph.nodes}
    assert (torso|head|tail)<=owned
    assert validate_animation_specification(spec).valid

def test_idle_motion_is_bounded_and_targets_do_not_overlap():
    tool={item.metadata.name:item for item in build_animation_tools()}[
        "create_creature_idle_animation"]
    common=dict(plan_id="plan",job_id="job",revision_id="revision",
        torso_names=["Torso"],head_names=["Head"],tail_names=["Tail"],
        vertical_amplitude=.03,head_degrees=3,tail_degrees=7,jaw_degrees=2,
        frame_start=1,frame_end=97,fps=24,interpolation="ease_in_out")
    with pytest.raises(RuntimeError,match="no Blender adapter"):
        tool.execute(**common)
    common["tail_names"]=["Head"]
    with pytest.raises(ValueError,match="overlap"):
        tool.execute(**common)
