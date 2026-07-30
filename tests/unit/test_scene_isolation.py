import pytest

from core.tools.isolation import (
    MAX_ALWAYS_VISIBLE, build_isolation_tools, validate_isolation_arguments,
)
from generation_engine import (
    build_default_generator_registry, deterministic_object_name,
    parse_generation_intent, revision_token, with_generated_names,
)

DRAGON = "Create a dark fantasy dragon with wings, horns, and a long tail."


def _arguments(**overrides):
    base = dict(
        plan_id="plan", job_id="job", revision_id="revision",
        always_visible_object_names=["GenerationCamera"],
        hide_unowned_objects=True,
    )
    base.update(overrides)
    return base


def test_isolation_tool_is_exposed_by_every_registry():
    """The MCP server keeps its own registry; a tool missing there fails plan
    validation at execution time with "Unknown or unavailable tool"."""
    from core.di import build_registry
    from mcp_server.tools import build_default_service

    assert "isolate_revision_render" in build_registry().names()
    assert "isolate_revision_render" in build_default_service().registry.names()


def test_isolation_tool_is_strict_and_confirmed():
    tools = build_isolation_tools()
    assert len(tools) == 1
    metadata = tools[0].metadata
    assert metadata.name == "isolate_revision_render"
    assert metadata.requires_confirmation and metadata.mutates_scene
    assert not metadata.safe_to_parallelize
    assert metadata.input_schema["additionalProperties"] is False


def test_isolation_requires_a_blender_adapter():
    tool = build_isolation_tools()[0]
    with pytest.raises(RuntimeError, match="no Blender adapter"):
        tool.execute(**_arguments())


@pytest.mark.parametrize("overrides,match", [
    ({"always_visible_object_names": ["../escape"]}, "always_visible"),
    ({"always_visible_object_names": ["Dup", "Dup"]}, "unique"),
    ({"hide_unowned_objects": "yes"}, "boolean"),
    ({"plan_id": "../plan"}, "plan_id"),
])
def test_isolation_rejects_unsafe_arguments(overrides, match):
    with pytest.raises(ValueError, match=match):
        validate_isolation_arguments(_arguments(**overrides))


def test_isolation_rejects_missing_and_unknown_arguments():
    arguments = _arguments()
    arguments.pop("revision_id")
    with pytest.raises(ValueError, match="Missing required"):
        validate_isolation_arguments(arguments)
    with pytest.raises(ValueError, match="Unknown arguments"):
        validate_isolation_arguments(_arguments(script="import bpy"))


def test_isolation_bounds_the_allowlist():
    names = [f"Object{index}" for index in range(MAX_ALWAYS_VISIBLE + 1)]
    with pytest.raises(ValueError, match="at most"):
        validate_isolation_arguments(
            _arguments(always_visible_object_names=names)
        )


def test_revision_scoped_names_are_unique_and_bounded():
    blueprint = build_default_generator_registry().build_blueprint(
        parse_generation_intent(DRAGON)
    )
    first = with_generated_names(blueprint, revision_id="rev_one")
    second = with_generated_names(blueprint, revision_id="rev_two")
    first_names = [
        node.generated_object_names[0] for node in first.component_graph.nodes
    ]
    second_names = [
        node.generated_object_names[0] for node in second.component_graph.nodes
    ]
    assert len(first_names) == len(set(first_names))
    assert not set(first_names) & set(second_names)
    assert all(len(name) <= 63 for name in first_names)
    assert revision_token("rev_one") in first_names[0]


def test_long_component_names_stay_unique_after_truncation():
    token = revision_token("rev_one")
    long_blueprint_id = "a-very-long-generated-object-family-identifier-value"
    names = {
        deterministic_object_name(long_blueprint_id, component, token)
        for component in (
            "an_extremely_long_component_identifier_alpha",
            "an_extremely_long_component_identifier_beta",
        )
    }
    assert all(len(name) <= 63 for name in names)


def test_unscoped_names_remain_backward_compatible():
    blueprint = build_default_generator_registry().build_blueprint(
        parse_generation_intent(DRAGON)
    )
    bare = with_generated_names(blueprint)
    assert bare.component_graph.nodes[0].generated_object_names[0] == \
        deterministic_object_name(
            blueprint.blueprint_id,
            blueprint.component_graph.nodes[0].component_id,
        )


def test_isolation_step_only_emitted_for_revisioned_jobs():
    registry = build_default_generator_registry()
    intent = parse_generation_intent(DRAGON)
    blueprint = registry.build_blueprint(intent)
    plugin = registry.get(intent.domain)

    standalone = plugin.compile_plan(blueprint, render_preview=True)
    assert not [
        step for step in standalone.steps
        if step.tool_name == "isolate_revision_render"
    ]

    scoped = plugin.compile_plan(
        blueprint, render_preview=True, job_id="job_x", revision_id="rev_x",
    )
    isolation = [
        step for step in scoped.steps
        if step.tool_name == "isolate_revision_render"
    ]
    assert len(isolation) == 1
    arguments = isolation[0].arguments
    assert arguments["revision_id"] == "rev_x"
    assert arguments["hide_unowned_objects"] is True
    assert "GenerationCamera" in arguments["always_visible_object_names"]
    # The revision's own lights must survive isolation or the render goes dark.
    assert any(
        name.startswith("GenerationKey")
        for name in arguments["always_visible_object_names"]
    )
    render_index = next(
        index for index, step in enumerate(scoped.steps)
        if step.tool_name == "render_preview"
    )
    isolation_index = scoped.steps.index(isolation[0])
    assert isolation_index < render_index
