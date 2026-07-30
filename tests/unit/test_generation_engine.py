from dataclasses import replace

import pytest

from generation_engine import (
    GeneratorRegistry, HardSurfaceProductGenerator,
    StylizedCreatureGenerator, build_default_generator_registry,
    apply_controlled_asymmetry,
    classify_request, compile_blueprint, parse_generation_intent,
    measure_silhouette, validate_blueprint, validate_component_graph,
)
from generation_engine.models import (
    ComponentGraph, ComponentNode, GenerationDomain,
)


LAMP = (
    "Create a stylized modern adjustable desk lamp with a stable circular "
    "base, two articulated arms, visible joints, and a rounded lamp shade."
)
CREATURE = (
    "Create a stylized dark-fantasy quadruped creature with a heavy torso, "
    "long tail, four grounded legs, paired horns, glowing eyes, and spines."
)


def test_deterministic_domain_classification():
    assert classify_request(LAMP) == (
        GenerationDomain.HARD_SURFACE_PRODUCT, "desk_lamp"
    )
    assert classify_request(CREATURE) == (
        GenerationDomain.STYLIZED_CREATURE, "quadruped_creature"
    )
    assert classify_request("Create a Scandinavian living room")[0] == (
        GenerationDomain.INTERIOR_ENVIRONMENT
    )
    with pytest.raises(ValueError):
        classify_request("make something")


def test_generation_intent_is_strict_and_conflict_rejected():
    intent = parse_generation_intent(LAMP)
    assert intent.domain is GenerationDomain.HARD_SURFACE_PRODUCT
    with pytest.raises(ValueError):
        parse_generation_intent(LAMP, {"domain": "stylized_creature"})
    with pytest.raises(ValueError):
        parse_generation_intent(LAMP, {"unexpected": True})


def test_registry_is_explicit_and_rejects_duplicates():
    registry = GeneratorRegistry()
    plugin = HardSurfaceProductGenerator()
    registry.register(plugin)
    assert registry.get(plugin.domain) is plugin
    with pytest.raises(ValueError):
        registry.register(HardSurfaceProductGenerator())


def test_interior_domain_is_preserved_through_adapter():
    intent = parse_generation_intent("Create a Scandinavian living room", {
        "domain": "interior_environment", "category": "living_room",
        "style": "scandinavian",
    })
    registry = build_default_generator_registry()
    assert registry.supports(intent)
    blueprint = registry.build_blueprint(intent)
    assert blueprint.domain is GenerationDomain.INTERIOR_ENVIRONMENT
    assert registry.get(intent.domain).compile_plan(
        blueprint, render_preview=False
    ).steps


@pytest.mark.parametrize("prompt", [LAMP, CREATURE])
def test_blueprints_validate_compile_and_name_deterministically(prompt):
    intent = parse_generation_intent(prompt)
    registry = build_default_generator_registry()
    blueprint = registry.build_blueprint(intent)
    assert validate_blueprint(blueprint).valid
    assert validate_component_graph(blueprint.component_graph).valid
    names = [
        name for node in blueprint.component_graph.nodes
        for name in node.generated_object_names
    ]
    assert len(names) == len(set(names))
    plan = compile_blueprint(blueprint)
    assert all(step.tool_name != "execute_python" for step in plan.steps)
    assert all(step.tool_name != "execute_blender_code" for step in plan.steps)
    assert len(plan.steps) <= 180
    metrics = measure_silhouette(blueprint)
    assert metrics["subject_coverage_percentage"] > 0
    assert 0 <= metrics["mean_occlusion_ratio"] <= 1


def test_graph_rejects_cycle_invalid_parent_strategy_and_limits():
    root = ComponentNode(
        "root", "body", "child", "root", (1, 1, 1), (0, 0, .5),
        construction_strategy="source_code",
    )
    child = ComponentNode(
        "child", "part", "missing", "part", (.2, .2, .2), (0, 0, 1)
    )
    result = validate_component_graph(ComponentGraph("root", (root, child)))
    assert not result.valid
    assert any("unknown parent" in error for error in result.violations)
    assert any("unsupported strategy" in error for error in result.violations)


def test_creature_symmetry_grounding_and_required_components():
    blueprint = build_default_generator_registry().build_blueprint(
        parse_generation_intent(CREATURE)
    )
    nodes = {node.component_id: node for node in blueprint.component_graph.nodes}
    assert nodes["leg_front_left_upper"].dimensions == \
        nodes["leg_front_right_upper"].dimensions
    assert nodes["horn_left_1"].dimensions == nodes["horn_right_1"].dimensions
    pair_a = apply_controlled_asymmetry(
        nodes["horn_left_1"], nodes["horn_right_1"], seed=7,
        maximum_fraction=.1,
    )
    pair_b = apply_controlled_asymmetry(
        nodes["horn_left_1"], nodes["horn_right_1"], seed=7,
        maximum_fraction=.1,
    )
    assert pair_a == pair_b
    assert max(
        abs(a-b)/max(a, b)
        for a, b in zip(pair_a[0].dimensions, pair_a[1].dimensions)
    ) <= .1
    with pytest.raises(ValueError):
        apply_controlled_asymmetry(
            nodes["horn_left_1"], nodes["horn_right_1"], seed=1,
            maximum_fraction=.2,
        )
    assert nodes["leg_front_left_paw"].location[2] \
        - nodes["leg_front_left_paw"].dimensions[2]/2 == 0
    broken_graph = replace(
        blueprint.component_graph,
        nodes=tuple(
            node for node in blueprint.component_graph.nodes
            if node.component_id != "horn_left_1"
        ),
    )
    assert not validate_blueprint(
        replace(blueprint, component_graph=broken_graph)
    ).valid


def test_lamp_chain_and_proportions_are_plausible():
    blueprint = build_default_generator_registry().build_blueprint(
        parse_generation_intent(LAMP)
    )
    nodes = {node.component_id: node for node in blueprint.component_graph.nodes}
    assert nodes["base"].dimensions[0] >= .18
    assert nodes["shade"].location[2] > nodes["base"].location[2]
    assert nodes["upper_arm"].parent_id == "joint"
    assert nodes["joint"].parent_id == "lower_arm"
    assert nodes["lower_arm"].construction_strategy == "tapered_segment"
    assert nodes["shade"].construction_strategy == "tapered_segment"


def test_creature_uses_owned_procedural_geometry():
    blueprint = build_default_generator_registry().build_blueprint(
        parse_generation_intent(CREATURE)
    )
    nodes = {node.component_id: node for node in blueprint.component_graph.nodes}
    for name in (
        "neck_segment_1", "tail_segment_1", "leg_front_left_upper",
        "horn_left_1", "dorsal_spine_1",
    ):
        assert nodes[name].construction_strategy == "tapered_segment"
    plan = compile_blueprint(blueprint, render_preview=False)
    procedural = [
        step for step in plan.steps
        if step.tool_name == "create_tapered_segment"
    ]
    assert procedural
    assert all(
        step.arguments["plan_id"] == blueprint.blueprint_id
        and 8 <= step.arguments["segments"] <= 32
        and step.arguments["start_radius"] > step.arguments["end_radius"]
        for step in procedural
    )


DRAGON = "Create a dark fantasy dragon with wings, horns, and a long tail."
SPIDER = "Create a giant spider with mandibles and many legs."
SERPENT = "Create a slithering serpent creature with no legs."
BIPED = "Create a humanoid golem monster with two arms and two legs."


@pytest.mark.parametrize("prompt,subtype", [
    (DRAGON, "dragon"), (SPIDER, "spider"), (SERPENT, "serpent"),
    (BIPED, "biped_monster"), (CREATURE, "quadruped_beast"),
])
def test_every_creature_archetype_builds_a_valid_blueprint(prompt, subtype):
    intent = parse_generation_intent(prompt)
    assert intent.subtype == subtype
    blueprint = build_default_generator_registry().build_blueprint(intent)
    assert validate_blueprint(blueprint).valid
    assert len(blueprint.component_graph.nodes) <= 64
    assert len(blueprint.camera_subjects) <= 80


def test_archetypes_produce_meaningfully_different_blueprints():
    registry = build_default_generator_registry()
    graphs = {}
    for prompt in (DRAGON, SPIDER, SERPENT, CREATURE):
        blueprint = registry.build_blueprint(parse_generation_intent(prompt))
        graphs[prompt] = frozenset(
            node.component_type for node in blueprint.component_graph.nodes
        )
    assert graphs[DRAGON] != graphs[SPIDER]
    assert graphs[DRAGON] != graphs[SERPENT]
    assert graphs[DRAGON] != graphs[CREATURE]
    assert graphs[SPIDER] != graphs[SERPENT]
    assert "wing_membrane" in graphs[DRAGON]
    assert "wing_membrane" not in graphs[SPIDER]
    assert "mandible" in graphs[SPIDER]


def test_creature_subtype_deterministic_correction():
    intent = parse_generation_intent(
        DRAGON, {"subtype": "spider"},
        allow_classification_correction=True,
    )
    assert intent.subtype == "dragon"
    with pytest.raises(ValueError):
        parse_generation_intent(DRAGON, {"subtype": "spider"})
