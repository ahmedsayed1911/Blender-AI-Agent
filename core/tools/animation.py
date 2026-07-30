"""Strict preset animation and controlled video-output Tools."""
from __future__ import annotations
import re
from typing import Any, Protocol
from core.animation_models import AnimationCreationResult, VideoRenderResult
from core.categories import ToolCategory
from core.design_models import finite, object_name, vector3
from core.models import ToolExample
from core.tools.base import PermissionLevel, Tool, ToolMetadata

NAME={"type":"string","minLength":1,"maxLength":63,
      "pattern":r"^[A-Za-z][A-Za-z0-9_ -]{0,62}$"}
NAMES={"type":"array","items":NAME,"minItems":1,"maxItems":80,"uniqueItems":True}
OWN={"plan_id":NAME,"job_id":NAME,"revision_id":NAME}
FRAME={"type":"integer","minimum":1,"maximum":241}
FPS={"type":"integer","minimum":12,"maximum":60}
V3={"type":"array","items":{"type":"number"},"minItems":3,"maxItems":3}
def schema(props,required): return {"type":"object","properties":props,
    "required":required,"additionalProperties":False}

ANIMATION_SCHEMAS={
"create_turntable_animation":schema({**OWN,"object_names":NAMES,"pivot":V3,
 "clockwise":{"type":"boolean"},"angle_degrees":{"type":"number","const":360},
 "frame_start":FRAME,"frame_end":FRAME,"fps":FPS,
 "interpolation":{"type":"string","enum":["linear","ease_in_out"]}},
 [*OWN,"object_names","pivot","clockwise","angle_degrees","frame_start",
  "frame_end","fps","interpolation"]),
"create_camera_orbit_animation":schema({**OWN,"camera_name":NAME,
 "object_names":NAMES,"azimuth_start":{"type":"number","minimum":-360,"maximum":360},
 "azimuth_end":{"type":"number","minimum":-360,"maximum":360},
 "elevation":{"type":"number","minimum":-20,"maximum":75},
 "radius":{"anyOf":[{"type":"number","minimum":.1,"maximum":100},{"type":"null"}]},
 "frame_start":FRAME,"frame_end":FRAME,"fps":FPS,
 "interpolation":{"type":"string","enum":["linear","ease_in_out"]}},
 [*OWN,"camera_name","object_names","azimuth_start","azimuth_end","elevation",
  "radius","frame_start","frame_end","fps","interpolation"]),
"create_product_reveal_animation":schema({**OWN,"camera_name":NAME,
 "object_names":NAMES,"azimuth_start":{"type":"number","minimum":-90,"maximum":0},
 "azimuth_end":{"type":"number","minimum":0,"maximum":90},
 "elevation":{"type":"number","minimum":0,"maximum":60},
 "radius":{"anyOf":[{"type":"number","minimum":.1,"maximum":100},{"type":"null"}]},
 "frame_start":FRAME,"frame_end":FRAME,"fps":FPS,
 "interpolation":{"type":"string","enum":["ease_in_out"]}},
 [*OWN,"camera_name","object_names","azimuth_start","azimuth_end","elevation",
  "radius","frame_start","frame_end","fps","interpolation"]),
"create_creature_idle_animation":schema({**OWN,
 "torso_names":NAMES,"head_names":NAMES,"tail_names":NAMES,
 "vertical_amplitude":{"type":"number","minimum":0,"maximum":.08},
 "head_degrees":{"type":"number","minimum":0,"maximum":5},
 "tail_degrees":{"type":"number","minimum":0,"maximum":10},
 "jaw_degrees":{"type":"number","minimum":0,"maximum":4},
 "frame_start":FRAME,"frame_end":FRAME,"fps":FPS,
 "interpolation":{"type":"string","enum":["ease_in_out"]}},
 [*OWN,"torso_names","head_names","tail_names","vertical_amplitude",
  "head_degrees","tail_degrees","jaw_degrees","frame_start","frame_end","fps",
  "interpolation"]),
# Baked semantic motion. The channel set is fixed in code -- location and
# rotation_euler only -- so no data path, F-curve, driver or constraint can be
# named by a caller. Values are explicit numbers produced by the validated
# motion engine; this Tool only writes them onto owned objects.
"apply_semantic_motion":schema({**OWN,
 "clip_id":NAME,
 "tracks":{"type":"array","minItems":1,"maxItems":64,"items":{
   "type":"object","additionalProperties":False,
   "required":["object_name","frames","locations","rotations_degrees"],
   "properties":{
     "object_name":NAME,
     "frames":{"type":"array","minItems":1,"maxItems":241,
               "items":{"type":"integer","minimum":1,"maximum":241}},
     "locations":{"type":"array","minItems":1,"maxItems":241,"items":V3},
     "rotations_degrees":{"type":"array","minItems":1,"maxItems":241,"items":V3},
   }}},
 "frame_start":FRAME,"frame_end":FRAME,"fps":FPS,
 "interpolation":{"type":"string","enum":["linear","ease_in_out"]}},
 [*OWN,"clip_id","tracks","frame_start","frame_end","fps","interpolation"]),
"render_video":schema({"output_name":{"type":"string","minLength":1,"maxLength":64,
 "pattern":r"^[A-Za-z][A-Za-z0-9_-]{0,63}$"},
 "container":{"type":"string","enum":["MP4"]},
 "width":{"type":"integer","minimum":64,"maximum":2048},
 "height":{"type":"integer","minimum":64,"maximum":2048},
 "quality":{"type":"string","enum":["draft","medium","high"]},
 "overwrite":{"type":"boolean"}},
 ["output_name","container","width","height","quality","overwrite"]),
}

class AnimationAdapter(Protocol):
    def create_turntable_animation(self,**kwargs)->AnimationCreationResult:...
    def create_camera_orbit_animation(self,**kwargs)->AnimationCreationResult:...
    def create_product_reveal_animation(self,**kwargs)->AnimationCreationResult:...
    def create_creature_idle_animation(self,**kwargs)->AnimationCreationResult:...
    def apply_semantic_motion(self,**kwargs)->AnimationCreationResult:...
    def render_video(self,**kwargs)->VideoRenderResult:...

def _validate(tool,args):
    s=ANIMATION_SCHEMAS[tool]
    missing=set(s["required"])-set(args); unknown=set(args)-set(s["properties"])
    if missing: raise ValueError(f"Missing required arguments: {sorted(missing)}")
    if unknown: raise ValueError(f"Unknown arguments: {sorted(unknown)}")
    if tool=="render_video":
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,63}",args["output_name"]):
            raise ValueError("unsafe video output name")
        if isinstance(args["width"],bool) or isinstance(args["height"],bool):
            raise ValueError("video dimensions must be integers")
        return
    for key in OWN: object_name(args[key],key)
    if tool=="apply_semantic_motion":
        object_name(args["clip_id"],"clip_id")
        tracks=args["tracks"]
        if not isinstance(tracks,list) or not 1<=len(tracks)<=64:
            raise ValueError("tracks requires 1..64 entries")
        seen=set()
        for track in tracks:
            name=track["object_name"]; object_name(name,"object_name")
            if name in seen: raise ValueError("duplicate motion track target")
            seen.add(name)
            frames=track["frames"]
            locations=track["locations"]; rotations=track["rotations_degrees"]
            if not len(frames)==len(locations)==len(rotations):
                raise ValueError("motion track lengths must match")
            if len(frames)!=len(set(frames)):
                raise ValueError("motion track frames must be unique")
            if list(frames)!=sorted(frames):
                raise ValueError("motion track frames must be ordered")
            for frame in frames:
                if isinstance(frame,bool) or not args["frame_start"]<=frame<=args["frame_end"]:
                    raise ValueError("motion frame outside the clip range")
            for value in locations:
                for axis in vector3(value,"location"):
                    if abs(axis)>1000: raise ValueError("motion location out of range")
            for value in rotations:
                for axis in vector3(value,"rotation_degrees"):
                    if abs(axis)>360: raise ValueError("motion rotation out of range")
        if args["frame_end"]<=args["frame_start"]:
            raise ValueError("frame_end must exceed frame_start")
        if args["frame_end"]-args["frame_start"]>240:
            raise ValueError("animation exceeds frame limit")
        if isinstance(args["fps"],bool) or not 12<=args["fps"]<=60:
            raise ValueError("FPS outside safe range")
        return
    groups=[key for key in args if key.endswith("_names") or key=="object_names"]
    combined=[]
    for key in groups:
        values=args[key]
        if not isinstance(values,list) or not values or len(values)>80:
            raise ValueError(f"{key} requires 1..80 targets")
        for value in values: object_name(value,key)
        combined.extend(values)
    if len(combined)!=len(set(combined)) and tool=="create_creature_idle_animation":
        raise ValueError("idle target groups must not overlap")
    if args["frame_end"]<=args["frame_start"]:
        raise ValueError("frame_end must exceed frame_start")
    if args["frame_end"]-args["frame_start"]>240:
        raise ValueError("animation exceeds frame limit")
    if isinstance(args["fps"],bool) or not 12<=args["fps"]<=60:
        raise ValueError("FPS outside safe range")
    if "pivot" in args: vector3(args["pivot"],"pivot")
    for key in ("angle_degrees","azimuth_start","azimuth_end","elevation",
                "vertical_amplitude","head_degrees","tail_degrees","jaw_degrees"):
        if key in args: finite(args[key],key)

class AnimationTool(Tool[Any]):
    tool_name=""
    def __init__(self,adapter=None):
        self.adapter=adapter
        output=self.tool_name=="render_video"
        self._metadata=ToolMetadata(
          name=self.tool_name,human_description=self.tool_name.replace("_"," ").title(),
          llm_description="Execute one fixed owned animation preset; accepts no data paths, F-curves, drivers, expressions, code, or arbitrary output paths.",
          category=ToolCategory.RENDERING,version="1.0.0",
          permission_level=PermissionLevel.WRITE,
          input_schema=ANIMATION_SCHEMAS[self.tool_name],output_schema={"type":"object"},
          examples=(ToolExample("Controlled preset",{},"Typed result"),),
          tags=("animation","owned","confirmed","file-output" if output else "scene-mutation"),
          keywords=tuple(self.tool_name.split("_")),estimated_execution_cost=2 if output else .3,
          safe_to_parallelize=False,mutates_scene=True,requires_confirmation=True)
    @property
    def metadata(self): return self._metadata
    def execute(self,**kwargs):
        _validate(self.tool_name,kwargs)
        if self.adapter is None: raise RuntimeError(f"{self.tool_name} has no Blender adapter")
        return getattr(self.adapter,self.tool_name)(**kwargs)

class CreateTurntableAnimationTool(AnimationTool): tool_name="create_turntable_animation"
class CreateCameraOrbitAnimationTool(AnimationTool): tool_name="create_camera_orbit_animation"
class CreateProductRevealAnimationTool(AnimationTool): tool_name="create_product_reveal_animation"
class CreateCreatureIdleAnimationTool(AnimationTool): tool_name="create_creature_idle_animation"
class ApplySemanticMotionTool(AnimationTool): tool_name="apply_semantic_motion"
class RenderVideoTool(AnimationTool): tool_name="render_video"
def build_animation_tools(adapter=None):
    return [cls(adapter) for cls in (CreateTurntableAnimationTool,
      CreateCameraOrbitAnimationTool,CreateProductRevealAnimationTool,
      CreateCreatureIdleAnimationTool,ApplySemanticMotionTool,RenderVideoTool)]
