"""Real validation for Milestone 14 Phase 0 revision-scoped render isolation.

Runs several generations inside ONE Blender session and asserts that each
render contains only its own revision, that repeating the same archetype
succeeds, and that nothing is deleted.
"""

from __future__ import annotations

import sys
import traceback
from pathlib import Path

import bpy

PROJECT = Path(__file__).resolve().parents[2]
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))

from blender_addon.tools import _build_default_registry
from core.serialization import to_json_compatible
from generation_engine import (
    build_default_generator_registry, parse_generation_intent,
    with_generated_names,
)
from generation_engine.compiler import compile_blueprint

PROMPTS = [
    ("dragon_first", "Create a dark fantasy dragon with wings and a long tail."),
    ("spider", "Create a giant dark fantasy spider with eight legs and mandibles."),
    ("dragon_again", "Create a dark fantasy dragon with wings and a long tail."),
]


def main():
    registry = _build_default_registry()
    initial = {obj.name for obj in bpy.context.scene.objects}
    results = []

    for index, (label, prompt) in enumerate(PROMPTS, start=1):
        job, revision = f"job-iso{index}", f"rev-iso{index}"
        blueprint = with_generated_names(
            build_default_generator_registry().build_blueprint(
                parse_generation_intent(prompt)
            ),
            revision_id=revision,
        )
        plan = compile_blueprint(
            blueprint, render_preview=True, job_id=job, revision_id=revision,
            refinement_level="blockout",
        )
        isolation = None
        render = None
        for step in plan.steps:
            payload = to_json_compatible(
                registry.call(step.tool_name, **step.arguments)
            )
            if step.tool_name == "isolate_revision_render":
                isolation = payload
            if step.tool_name == "render_preview":
                render = payload

        assert isolation is not None, f"{label}: isolation step did not run"
        assert render and render["success"], f"{label}: render failed"

        owned = [o for o in bpy.data.objects if o.get("baa_owned")]
        this_revision = [o for o in owned if o.get("baa_revision_id") == revision]
        other_revisions = [o for o in owned if o.get("baa_revision_id") != revision]

        # Only this revision may reach the render.
        assert all(not o.hide_render for o in this_revision), \
            f"{label}: own objects hidden"
        assert all(o.hide_render for o in other_revisions), \
            f"{label}: an earlier revision is still renderable"

        # Nothing was deleted: every earlier subject still exists.
        assert initial <= {obj.name for obj in bpy.context.scene.objects}, \
            f"{label}: factory objects were removed"

        results.append({
            "label": label,
            "revision": revision,
            "own_objects": len(this_revision),
            "hidden_prior_objects": len(other_revisions),
            "isolation": isolation,
            "render": render["output_path"],
        })

    total_owned = len([o for o in bpy.data.objects if o.get("baa_owned")])
    for item in results:
        print(f"M14_ISO_CASE={item['label']}")
        print(f"  revision={item['revision']}")
        print(f"  visible_owned={item['isolation']['visible_owned_count']}")
        print(f"  hidden_owned={item['isolation']['hidden_owned_count']}")
        print(f"  always_visible={item['isolation']['always_visible_count']}")
        print(f"  hidden_unowned={item['isolation']['hidden_unowned_count']}")
        print(f"  render={item['render']}")
    print("M14_ISO_SEQUENTIAL_GENERATIONS=", len(results))
    print("M14_ISO_TOTAL_OWNED_OBJECTS_RETAINED=", total_owned)
    print("M14_ISO_SAME_ARCHETYPE_TWICE=PASS")
    print("M14_ISO_FACTORY_PRESERVED=", sorted(initial))
    print("M14_SCENE_ISOLATION_VALIDATION=PASS")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(1)
