import pytest

from core.tools.loft import (
    LOFT_SCHEMA, MAX_SECTIONS, SECTION_PROFILES, build_loft_tools,
    validate_loft_arguments,
)
from general_3d_engine import build_object, compile_to_component_nodes
from general_3d_engine.models import ObjectFamily
from shape_refinement_engine import (
    ARCHITECTURAL, BLADED, MECHANICAL, MAX_TOTAL_FEATURES, ORGANIC,
    DetailBudget, FormLevel, analyze_silhouette, budget_policy,
    compile_refinement_plan, refine_components, repair_silhouette,
    resolve_budget, select_policy, validate_refinement,
    validate_refinement_complexity,
)
from shape_refinement_engine.budget import MAX_GEOMETRY_OPERATIONS
from shape_refinement_engine.refiner import ATTACHMENT_LENGTH

SWORD = "Create a medieval longsword with a steel blade and leather grip."
ROBOT = "Create a futuristic battle robot with armored shoulders."
SHIP = "Create a small sci-fi spaceship with cockpit, wings and engines."
CASTLE = "Create a fantasy castle with towers, walls and a large gate."


def _nodes(prompt):
    specification = build_object(prompt)
    return specification, compile_to_component_nodes(specification)


# --- new shape operator -----------------------------------------------------

def _loft_arguments(**overrides):
    base = dict(
        plan_id="plan", job_id="job", revision_id="revision",
        component_id="blade", semantic_role="blade", name="Blade",
        path=[[0, 0, 0], [0, 0, 1]],
        sections=[
            {"width": .1, "height": .03, "profile": "lens"},
            {"width": .02, "height": .01, "profile": "lens"},
        ],
        sides=12, capped=True, smooth=True, material_role="steel",
    )
    base.update(overrides)
    return base


def test_loft_tool_is_strict_confirmed_and_registered_everywhere():
    from core.di import build_registry
    from mcp_server.tools import build_default_service

    tool = build_loft_tools()[0]
    assert tool.metadata.requires_confirmation and tool.metadata.mutates_scene
    assert not tool.metadata.safe_to_parallelize
    assert LOFT_SCHEMA["additionalProperties"] is False
    # A tool missing from either registry fails plan validation at runtime.
    assert "create_lofted_form" in build_registry().names()
    assert "create_lofted_form" in build_default_service().registry.names()


def test_loft_rejects_unsafe_input():
    with pytest.raises(RuntimeError, match="no Blender adapter"):
        build_loft_tools()[0].execute(**_loft_arguments())
    with pytest.raises(ValueError, match="Unknown arguments"):
        validate_loft_arguments(_loft_arguments(script="import bpy"))
    with pytest.raises(ValueError, match="match path length"):
        validate_loft_arguments(_loft_arguments(
            sections=[{"width": .1, "height": .1, "profile": "lens"}]
        ))
    with pytest.raises(ValueError, match="Unsupported section profile"):
        validate_loft_arguments(_loft_arguments(sections=[
            {"width": .1, "height": .1, "profile": "arbitrary_mesh"},
            {"width": .1, "height": .1, "profile": "arbitrary_mesh"},
        ]))
    with pytest.raises(ValueError, match="coincident"):
        validate_loft_arguments(_loft_arguments(path=[[0, 0, 0], [0, 0, 0]]))


def test_loft_enforces_hard_vertex_and_section_limits():
    long_path = [[0, 0, index * .1] for index in range(MAX_SECTIONS + 4)]
    sections = [
        {"width": .1, "height": .1, "profile": "circular"}
        for _ in long_path
    ]
    with pytest.raises(ValueError, match="path requires"):
        validate_loft_arguments(_loft_arguments(path=long_path, sections=sections))
    with pytest.raises(ValueError, match="sides must be"):
        validate_loft_arguments(_loft_arguments(sides=512))


def test_loft_profiles_are_a_fixed_allowlist():
    assert set(SECTION_PROFILES) == {
        "circular", "elliptical", "rounded_rectangular", "lens",
        "hexagonal", "teardrop",
    }


# --- detail budgets ---------------------------------------------------------

@pytest.mark.parametrize("value,expected", [
    ("draft", DetailBudget.DRAFT), ("blockout", DetailBudget.DRAFT),
    ("balanced", DetailBudget.STANDARD), ("refined", DetailBudget.STANDARD),
    ("quality", DetailBudget.HIGH), ("high", DetailBudget.HIGH),
    ("presentation", DetailBudget.PRESENTATION),
    ("nonsense", DetailBudget.STANDARD),
])
def test_budget_resolution(value, expected):
    assert resolve_budget(value) is expected


def test_budget_levels_gate_form_generation():
    _, nodes = _nodes(ROBOT)
    draft = refine_components(nodes, family=ObjectFamily.MECHANICAL_FIGURE,
                              budget="draft")
    assert draft.secondary_count == 0 and draft.tertiary_count == 0
    assert not draft.transitions

    standard = refine_components(nodes, family=ObjectFamily.MECHANICAL_FIGURE,
                                 budget="standard")
    assert standard.secondary_count > 0
    assert standard.tertiary_count == 0

    high = refine_components(nodes, family=ObjectFamily.MECHANICAL_FIGURE,
                             budget="high")
    assert high.tertiary_count > 0
    assert high.total_features <= MAX_TOTAL_FEATURES


def test_budgets_cannot_be_inflated_beyond_ceilings():
    policy = budget_policy("presentation")
    assert policy.max_total_features <= MAX_TOTAL_FEATURES
    assert policy.sides <= 32
    assert budget_policy("draft").levels == (FormLevel.PRIMARY,)


def test_complexity_ceiling_is_enforced():
    result = validate_refinement_complexity(
        MAX_GEOMETRY_OPERATIONS + 1, 10, 10
    )
    assert not result.valid
    assert validate_refinement_complexity(10, 10, 10).valid


# --- policy selection -------------------------------------------------------

@pytest.mark.parametrize("family,expected", [
    (ObjectFamily.MECHANICAL_FIGURE, MECHANICAL),
    (ObjectFamily.VEHICLE, MECHANICAL),
    (ObjectFamily.BLADED_TOOL, BLADED),
    (ObjectFamily.CREATURE, ORGANIC),
    (ObjectFamily.ARCHITECTURE, ARCHITECTURAL),
])
def test_policies_are_selected_by_family_not_noun(family, expected):
    assert select_policy(family) is expected


def test_policies_resolve_by_semantic_role():
    # The same role shapes identically regardless of which object owns it.
    assert MECHANICAL.shape_for("wing") is MECHANICAL.shape_for("fin")
    assert BLADED.shape_for("blade").profile.value == "lens"
    assert ORGANIC.shape_for("head_identity").profile.value == "teardrop"
    # Masonry stays faceted: rounding towers melted them into stacked rings.
    tower = ARCHITECTURAL.shape_for("tower")
    assert tower.corner_radius == 0
    assert tower.profile.value in {"hexagonal", "rounded_rectangular"}


def test_blade_takes_no_tertiary_detail():
    """An explicit empty tuple means none, not 'inherit the policy'."""
    assert BLADED.shape_for("blade").detail_kinds == ()
    _, nodes = _nodes(SWORD)
    refinement = refine_components(
        nodes, family=ObjectFamily.BLADED_TOOL, budget="high"
    )
    blade = next(
        item for item in refinement.components if item.component_id == "blade"
    )
    assert blade.details == ()


# --- refinement structure ---------------------------------------------------

@pytest.mark.parametrize("prompt,family", [
    (SWORD, ObjectFamily.BLADED_TOOL),
    (ROBOT, ObjectFamily.MECHANICAL_FIGURE),
    (SHIP, ObjectFamily.VEHICLE),
    (CASTLE, ObjectFamily.ARCHITECTURE),
])
def test_every_family_refines_validly(prompt, family):
    _, nodes = _nodes(prompt)
    refinement = refine_components(nodes, family=family, budget="high")
    assert validate_refinement(refinement).valid
    assert refinement.primary_count == len(nodes)
    for component in refinement.components:
        assert len(component.primary.sections) >= 2
        assert all(
            section.width > 0 and section.height > 0
            for section in component.primary.sections
        )


def test_refinement_adds_transitions_between_parent_and_child():
    _, nodes = _nodes(ROBOT)
    refinement = refine_components(
        nodes, family=ObjectFamily.MECHANICAL_FIGURE, budget="high"
    )
    assert refinement.transitions
    known = {item.component_id for item in refinement.components}
    for transition in refinement.transitions:
        assert transition.parent_component_id in known
        assert transition.child_component_id in known
        assert all(value > 0 for value in transition.dimensions)


def test_asymmetry_is_seeded_and_reproducible():
    _, nodes = _nodes(ROBOT)
    first = refine_components(nodes, family=ObjectFamily.MECHANICAL_FIGURE,
                              budget="high", asymmetry_seed=11)
    second = refine_components(nodes, family=ObjectFamily.MECHANICAL_FIGURE,
                               budget="high", asymmetry_seed=11)
    third = refine_components(nodes, family=ObjectFamily.MECHANICAL_FIGURE,
                              budget="high", asymmetry_seed=12)

    def widths(spec):
        return [
            section.width
            for component in spec.components
            for section in component.primary.sections
        ]

    assert widths(first) == widths(second)
    assert widths(first) != widths(third)


def test_asymmetry_stays_bounded():
    _, nodes = _nodes(ROBOT)
    seeded = refine_components(nodes, family=ObjectFamily.MECHANICAL_FIGURE,
                               budget="high", asymmetry_seed=5)
    plain = refine_components(nodes, family=ObjectFamily.MECHANICAL_FIGURE,
                              budget="high", asymmetry_seed=None)
    for left, right in zip(seeded.components, plain.components):
        for a, b in zip(left.primary.sections, right.primary.sections):
            assert abs(a.width - b.width) <= b.width * .25


def test_detail_density_is_bounded_for_dense_objects():
    """Details go to the forms that carry the silhouette, not everywhere."""
    _, nodes = _nodes(ROBOT)
    refinement = refine_components(
        nodes, family=ObjectFamily.MECHANICAL_FIGURE, budget="high"
    )
    detailed = [c for c in refinement.components if c.details]
    assert detailed, "some components should carry detail"
    assert len(detailed) < len(refinement.components), \
        "detail must not be sprayed over every component"


# --- compilation ------------------------------------------------------------

def test_refinement_compiles_to_allowlisted_owned_operations():
    _, nodes = _nodes(SHIP)
    refinement = refine_components(nodes, family=ObjectFamily.VEHICLE,
                                   budget="high")
    plan, materials, primaries = compile_refinement_plan(
        refinement, plan_id="plan", job_id="job", revision_id="rev",
        name_prefix="Ship", revision_token="ab12cd34",
    )
    assert {op.tool_name for op in plan.operations} <= {
        "create_lofted_form", "create_profiled_segment",
    }
    for operation in plan.operations:
        assert operation.arguments["revision_id"] == "rev"
        assert operation.arguments["job_id"] == "job"
        assert operation.arguments["plan_id"] == "plan"
        assert len(operation.arguments["name"]) <= 63
    names = [op.arguments["name"] for op in plan.operations]
    assert len(names) == len(set(names))
    assert set(materials) == set(names)
    assert len(primaries) == refinement.primary_count


def test_compilation_rejects_over_budget_plans():
    _, nodes = _nodes(ROBOT)
    refinement = refine_components(nodes, family=ObjectFamily.MECHANICAL_FIGURE,
                                   budget="presentation")
    with pytest.raises(ValueError, match="exceed"):
        compile_refinement_plan(
            refinement, plan_id="p", job_id="j", revision_id="r",
            name_prefix="R", revision_token="tok", max_operations=5,
        )


def test_creature_convention_sweeps_along_attachment():
    from generation_engine import (
        build_default_generator_registry, parse_generation_intent,
        with_generated_names,
    )

    blueprint = with_generated_names(
        build_default_generator_registry().build_blueprint(
            parse_generation_intent("Create a dark fantasy dragon")
        ),
        revision_id="rev_creature",
    )
    refinement = refine_components(
        blueprint.component_graph.nodes, family=ObjectFamily.CREATURE,
        budget="high", convention=ATTACHMENT_LENGTH,
    )
    assert validate_refinement(refinement).valid
    assert refinement.policy == "organic"
    assert refinement.secondary_count > 0


# --- silhouette -------------------------------------------------------------

def test_silhouette_reports_three_views_without_judging_aesthetics():
    _, nodes = _nodes(ROBOT)
    report = analyze_silhouette(nodes)
    assert set(report.views) == {"front", "side", "three_quarter"}
    assert report.artistic_quality_assessed is False
    assert all(0.0 <= value <= 1.0 for value in report.occupancy.values())


def test_silhouette_repair_is_bounded_and_only_moves_reported_parts():
    from generation_engine import (
        build_default_generator_registry, parse_generation_intent,
        with_generated_names,
    )

    blueprint = with_generated_names(
        build_default_generator_registry().build_blueprint(
            parse_generation_intent("Create a dark fantasy dragon")
        ),
        revision_id="rev_sil",
    )
    nodes = blueprint.component_graph.nodes
    report = analyze_silhouette(nodes)
    repaired, applied = repair_silhouette(nodes, report)
    assert len(repaired) == len(nodes)
    if applied:
        moved = [
            (before, after)
            for before, after in zip(nodes, repaired)
            if before.location != after.location
        ]
        assert moved
        for before, after in moved:
            shift = max(
                abs(after.location[index] - before.location[index])
                for index in range(3)
            )
            assert shift <= .2, "silhouette repair must stay bounded"


def test_silhouette_repair_without_findings_is_a_no_op():
    _, nodes = _nodes(SWORD)
    report = analyze_silhouette(nodes)
    repaired, applied = repair_silhouette(nodes, report)
    if not report.findings:
        assert repaired == nodes and applied == ()


# --- membranes, claws, shading, efficiency (M15 completion pass) ------------

def _dragon_nodes():
    from generation_engine import (
        build_default_generator_registry, parse_generation_intent,
        with_generated_names,
    )

    blueprint = with_generated_names(
        build_default_generator_registry().build_blueprint(
            parse_generation_intent("Create a dark fantasy dragon")
        ),
        revision_id="rev_membrane",
    )
    return blueprint, blueprint.component_graph.nodes


def test_membrane_tool_is_strict_and_registered_everywhere():
    from core.di import build_registry
    from core.tools.membrane import (
        MEMBRANE_SCHEMA, build_membrane_tools, validate_membrane_arguments,
    )
    from mcp_server.tools import build_default_service

    tool = build_membrane_tools()[0]
    assert tool.metadata.requires_confirmation and tool.metadata.mutates_scene
    assert MEMBRANE_SCHEMA["additionalProperties"] is False
    assert "create_membrane_panel" in build_registry().names()
    assert "create_membrane_panel" in build_default_service().registry.names()

    base = dict(
        plan_id="p", job_id="j", revision_id="r", component_id="wing",
        semantic_role="membrane", name="Panel",
        outline=[[0, 0, 0], [1, 0, 0], [0, 1, 0]],
        thickness=.02, smooth=False, material_role="membrane",
    )
    with pytest.raises(RuntimeError, match="no Blender adapter"):
        tool.execute(**base)
    with pytest.raises(ValueError, match="Unknown arguments"):
        validate_membrane_arguments({**base, "script": "import bpy"})
    with pytest.raises(ValueError, match="degenerate"):
        validate_membrane_arguments({
            **base, "outline": [[0, 0, 0], [1, 0, 0], [2, 0, 0]],
        })
    with pytest.raises(ValueError, match="outline requires"):
        validate_membrane_arguments({**base, "outline": [[0, 0, 0], [1, 0, 0]]})


def test_wing_struts_produce_connected_membrane_surfaces():
    _, nodes = _dragon_nodes()
    refinement = refine_components(
        nodes, family=ObjectFamily.CREATURE, budget="high",
        convention=ATTACHMENT_LENGTH,
    )
    assert refinement.membranes, "wings must span membrane surfaces"
    for membrane in refinement.membranes:
        assert len(membrane.outline) >= 3
        assert 0 < membrane.thickness <= 2
        assert len(membrane.component_ids) >= 2


def test_membranes_compile_to_the_membrane_tool():
    _, nodes = _dragon_nodes()
    refinement = refine_components(
        nodes, family=ObjectFamily.CREATURE, budget="high",
        convention=ATTACHMENT_LENGTH,
    )
    plan, _, _ = compile_refinement_plan(
        refinement, plan_id="p", job_id="j", revision_id="r",
        name_prefix="D", revision_token="tok12345",
    )
    membrane_ops = [
        op for op in plan.operations
        if op.tool_name == "create_membrane_panel"
    ]
    assert len(membrane_ops) == len(refinement.membranes)
    for operation in membrane_ops:
        assert operation.arguments["revision_id"] == "r"
        assert len(operation.arguments["outline"]) >= 3


def test_claws_taper_to_a_point_rather_than_a_sphere():
    _, nodes = _dragon_nodes()
    refinement = refine_components(
        nodes, family=ObjectFamily.CREATURE, budget="high",
        convention=ATTACHMENT_LENGTH,
    )
    claws = [
        component for component in refinement.components
        if "claw" in component.component_id
    ]
    assert claws, "the dragon should have claws"
    for claw in claws:
        widths = [section.width for section in claw.primary.sections]
        assert widths[-1] < widths[0] * .25, "a claw must taper to a point"


def test_faceted_profiles_are_not_smooth_shaded():
    """Smoothing masonry and hard panels rounded them into blobs."""
    from shape_refinement_engine.refiner import _smooth_for
    from shape_refinement_engine.models import SectionProfile

    assert _smooth_for(SectionProfile.HEXAGONAL, 0.0) is False
    assert _smooth_for(SectionProfile.ROUNDED_RECTANGULAR, 0.0) is False
    assert _smooth_for(SectionProfile.ROUNDED_RECTANGULAR, .5) is True
    assert _smooth_for(SectionProfile.ELLIPTICAL, 0.0) is True

    _, nodes = _nodes(CASTLE)
    refinement = refine_components(
        nodes, family=ObjectFamily.ARCHITECTURE, budget="high"
    )
    assert not any(
        component.primary.smooth for component in refinement.components
    ), "architecture must stay faceted"


def test_collars_only_appear_at_a_visible_step():
    """A collar at every junction inflated object count for no visual gain."""
    _, nodes = _nodes(ROBOT)
    refinement = refine_components(
        nodes, family=ObjectFamily.MECHANICAL_FIGURE, budget="high"
    )
    junctions = sum(1 for node in nodes if node.parent_id is not None)
    assert len(refinement.transitions) < junctions


def test_refinement_efficiency_report_flags_wasteful_plans():
    from shape_refinement_engine.efficiency import (
        evaluate_refinement_efficiency,
    )

    _, nodes = _nodes(ROBOT)
    high = refine_components(
        nodes, family=ObjectFamily.MECHANICAL_FIGURE, budget="high"
    )
    report = evaluate_refinement_efficiency(high, estimated_vertices=7000)
    assert report.semantic_components == high.primary_count
    assert report.total_objects >= report.primary_forms
    assert report.features_per_component > 0
    assert report.objects_per_component > 0

    draft = refine_components(
        nodes, family=ObjectFamily.MECHANICAL_FIGURE, budget="draft"
    )
    lean = evaluate_refinement_efficiency(draft)
    # Draft adds no detail features at all, which the metric should notice.
    assert lean.features_per_component == 0
    assert not lean.acceptable
