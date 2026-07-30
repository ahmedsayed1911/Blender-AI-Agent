"""Milestone 16 Gate A: architecture features and articulation readiness."""

import pytest

from general_3d_engine import (
    build_object, compile_to_component_nodes, resolve_structure,
)
from general_3d_engine.architecture_validation import (
    MIN_HIERARCHY_RATIO, MIN_OPENING_DEPTH_RATIO, MIN_WALL_THICKNESS_RATIO,
    evaluate_architecture_features,
)
from general_3d_engine.grammar import PatternRequest, expand_pattern
from generation_engine import (
    build_default_generator_registry, parse_generation_intent,
    with_generated_names,
)
from shape_refinement_engine.articulation import (
    JointKind, build_articulation, evaluate_articulation,
)
from shape_refinement_engine.refiner import ATTACHMENT_LENGTH, refine_components

CASTLE = ("Create a fortified medieval castle with a central keep, four "
          "corner towers, thick walls, battlements, a deep arched gatehouse, "
          "stepped stone foundation and slate roofs.")
WATCHTOWER = ("Create a fantasy watchtower with a faceted stone shaft, "
              "external ledges, arched windows, a readable entrance, an "
              "upper observation level and a pointed roof.")
ROBOT = "Create a futuristic battle robot with armored shoulders."
DRAGON = "Create a dark fantasy dragon"


# --- architecture grammar ---------------------------------------------------

def test_framed_opening_recesses_behind_its_surround():
    """A pasted-on dark box was the failure; depth needs two cues."""
    parts = expand_pattern(PatternRequest(
        pattern="framed_opening", role="gate", parent_id="wall",
        material_role="wood", size=(.8, 1.2, .5), offset=(1.0, 0, .8),
    ))
    assert len(parts) == 3
    surround = next(p for p in parts if p.component_id.endswith("_surround"))
    recess = next(p for p in parts if p.component_id.endswith("_recess"))
    lintel = next(p for p in parts if p.component_id.endswith("_lintel"))
    assert recess.relative_offset[0] < surround.relative_offset[0]
    assert lintel.relative_offset[2] > surround.relative_offset[2]
    assert recess.parent_id == surround.component_id


def test_battlement_ring_is_bounded():
    parts = expand_pattern(PatternRequest(
        pattern="battlement_ring", role="merlon", parent_id="wall",
        material_role="stone", size=(.2, .2, .3), spread=1.0, count=400,
    ))
    assert 2 <= len(parts) <= 12, "a parapet must not cost hundreds of objects"
    assert all(p.symmetry_group == "merlon_parapet" for p in parts)


def test_stepped_base_narrows_upward():
    parts = expand_pattern(PatternRequest(
        pattern="stepped_base", role="foundation", parent_id=None,
        material_role="stone", size=(3.0, 3.0, .2), count=3, taper=.9,
        grounded=True,
    ))
    assert len(parts) == 3
    assert parts[2].relative_size[0] < parts[0].relative_size[0]
    assert parts[0].grounded and not parts[2].grounded


# --- deterministic architecture features ------------------------------------

def test_castle_satisfies_every_architectural_requirement():
    report = evaluate_architecture_features(
        resolve_structure(CASTLE).specification
    )
    assert report.satisfied, report.findings
    assert report.wall_thickness_ratio >= MIN_WALL_THICKNESS_RATIO
    assert report.opening_depth_ratio >= MIN_OPENING_DEPTH_RATIO
    assert report.hierarchy_ratio >= MIN_HIERARCHY_RATIO
    assert report.merlon_count >= 4
    assert report.foundation_course_count >= 2
    assert report.has_entrance and report.has_roof


def test_watchtower_requirements_that_do_not_apply_are_not_failures():
    """A single tower has no curtain wall; absent is not broken."""
    report = evaluate_architecture_features(
        resolve_structure(WATCHTOWER).specification
    )
    assert report.satisfied, report.findings
    assert not report.wall_applicable
    assert not report.hierarchy_applicable
    assert report.has_opening_depth and report.has_battlements


def test_a_recipe_without_architecture_features_is_reported_unsatisfied():
    report = evaluate_architecture_features(build_object("Create a desk lamp"))
    assert not report.satisfied
    assert "no readable entrance" in report.findings


# --- articulation readiness -------------------------------------------------

def test_robot_articulation_is_ready_and_bilateral():
    nodes = compile_to_component_nodes(build_object(ROBOT))
    articulation = build_articulation(
        nodes, subject_id="robot", family="mechanical_figure"
    )
    readiness = evaluate_articulation(articulation, len(nodes))
    assert readiness.ready, (readiness.missing_regions, readiness.warnings)
    for region in ("hip", "knee", "ankle", "shoulder", "elbow"):
        sides = {j.side for j in articulation.joints if j.region == region}
        assert {"left", "right"} <= sides, f"{region} must be bilateral"
    assert articulation.joint_for("root") is not None


def test_dragon_articulation_covers_the_wing_chain():
    blueprint = with_generated_names(
        build_default_generator_registry().build_blueprint(
            parse_generation_intent(DRAGON)
        ),
        revision_id="rev_art",
    )
    nodes = blueprint.component_graph.nodes
    articulation = build_articulation(
        nodes, subject_id="dragon", family="creature"
    )
    readiness = evaluate_articulation(articulation, len(nodes))
    assert readiness.ready, (readiness.missing_regions, readiness.warnings)
    # A multi-part flap needs root, arm and tip driven separately.
    for region in ("wing_root", "wing_arm", "wing_tip"):
        assert articulation.joint_for(region, "left") is not None
    assert articulation.joint_for("tail") is not None


def test_decorative_parts_do_not_become_joints():
    nodes = compile_to_component_nodes(build_object(ROBOT))
    articulation = build_articulation(
        nodes, subject_id="robot", family="mechanical_figure"
    )
    readiness = evaluate_articulation(articulation, len(nodes))
    assert readiness.joint_count < readiness.total_components
    assert readiness.driven_fraction <= 1.0


def test_joint_limits_are_bounded_and_hinges_turn_on_one_axis():
    nodes = compile_to_component_nodes(build_object(ROBOT))
    articulation = build_articulation(
        nodes, subject_id="robot", family="mechanical_figure"
    )
    for joint in articulation.joints:
        assert all(0 <= limit <= 90 for limit in joint.rotation_limits_degrees)
        if joint.kind is JointKind.HINGE:
            assert sum(
                1 for limit in joint.rotation_limits_degrees if limit > 0
            ) == 1


def test_articulation_matches_whole_tokens_not_substrings():
    """"ledge_upper" is not a hip and "upper_arm" is not a wing."""
    tower = compile_to_component_nodes(
        resolve_structure(WATCHTOWER).specification
    )
    tower_regions = build_articulation(
        tower, subject_id="watchtower", family="architecture"
    ).regions
    assert set(tower_regions) == {"root"}, tower_regions

    robot = build_articulation(
        compile_to_component_nodes(build_object(ROBOT)),
        subject_id="robot", family="mechanical_figure",
    )
    assert not [r for r in robot.regions if r.startswith("wing")]
    shoulder = robot.joint_for("shoulder", "left")
    assert "upper_arm_left_1" in shoulder.member_ids


def test_a_spaceship_tail_fin_is_not_a_tail_chain():
    ship = build_articulation(
        compile_to_component_nodes(
            resolve_structure("Create a small sci-fi spaceship with wings, "
                              "engines and landing gear").specification
        ),
        subject_id="spaceship", family="vehicle",
    )
    assert "tail" not in ship.regions
    assert ship.joint_for("root") is not None


def test_a_quadruped_keeps_front_and_back_limbs_apart():
    blueprint = with_generated_names(
        build_default_generator_registry().build_blueprint(
            parse_generation_intent(DRAGON)
        ),
        revision_id="rev_quad",
    )
    articulation = build_articulation(
        blueprint.component_graph.nodes, subject_id="dragon", family="creature"
    )
    for side in ("front_left", "front_right", "back_left", "back_right"):
        assert articulation.joint_for("hip", side) is not None, side
    front = articulation.joint_for("hip", "front_left")
    back = articulation.joint_for("hip", "back_left")
    assert front.pivot[0] != back.pivot[0]


def test_every_joint_parent_is_a_region_the_subject_has():
    """A robot has shoulders but no chest mass; the link must not dangle."""
    articulation = build_articulation(
        compile_to_component_nodes(build_object(ROBOT)),
        subject_id="robot", family="mechanical_figure",
    )
    regions = set(articulation.regions)
    for joint in articulation.joints:
        if joint.parent_region is not None:
            assert joint.parent_region in regions, joint.joint_id


def test_asymmetric_or_floating_pivots_are_reported():
    from shape_refinement_engine.articulation import (
        ArticulationSpecification, SemanticJoint,
    )

    def joint(region, side, pivot, kind=JointKind.HINGE):
        return SemanticJoint(
            joint_id=f"{region}_{side}", region=region, kind=kind,
            parent_region="root", pivot=pivot, member_ids=(f"{region}_{side}",),
            rotation_limits_degrees=(0.0, 62.0, 0.0), side=side,
        )

    broken = ArticulationSpecification(
        subject_id="broken", family="mechanical_figure",
        joints=(
            joint("root", "center", (0, 0, 1), JointKind.ROOT),
            joint("hip", "left", (0, .4, .2), JointKind.BALL_LIMITED),
            joint("hip", "right", (0, -.4, .2), JointKind.BALL_LIMITED),
            # A knee above its hip cannot bend as the geometry implies.
            joint("knee", "left", (0, .4, .9)),
            joint("knee", "right", (0, -.4, .9)),
            # One foot hanging above the other is not stable contact.
            joint("ankle", "left", (0, .4, 0.0)),
            joint("ankle", "right", (0, -.4, .5)),
        ),
    )
    readiness = evaluate_articulation(broken, 7)
    assert not readiness.ready
    assert any("does not descend" in w for w in readiness.warnings)
    assert any("foot contact" in w for w in readiness.warnings)


def test_a_whole_object_subject_still_has_a_structural_root():
    """A sword's root is its grip, not a torso; naming must not decide this."""
    nodes = compile_to_component_nodes(build_object("Create a longsword"))
    articulation = build_articulation(
        nodes, subject_id="sword", family="bladed_tool"
    )
    readiness = evaluate_articulation(articulation, len(nodes))
    root = articulation.joint_for("root")
    assert root is not None and root.kind is JointKind.ROOT
    assert readiness.ready, (readiness.missing_regions, readiness.warnings)


def test_the_refined_build_reports_articulation_readiness():
    """Articulation is a pipeline output, not just a library helper."""
    from shape_refinement_engine.pipeline import build_refined_plan

    build = build_refined_plan(
        build_object(ROBOT), job_id="job-art", revision_id="rev-art",
        budget="presentation", render_preview=False,
    )
    assert build.articulation is not None
    assert build.articulation_readiness.ready, (
        build.articulation_readiness.missing_regions,
        build.articulation_readiness.warnings,
    )
    assert build.articulation.family == "mechanical_figure"


def test_missing_regions_are_reported_not_hidden():
    nodes = compile_to_component_nodes(build_object("Create a desk lamp"))
    articulation = build_articulation(
        nodes, subject_id="lamp", family="mechanical_figure"
    )
    readiness = evaluate_articulation(articulation, len(nodes))
    assert not readiness.ready
    assert readiness.missing_regions


# --- dragon polish ----------------------------------------------------------

def test_wing_membranes_are_curved_and_scale_their_thickness():
    blueprint = with_generated_names(
        build_default_generator_registry().build_blueprint(
            parse_generation_intent(DRAGON)
        ),
        revision_id="rev_membrane16",
    )
    refinement = refine_components(
        blueprint.component_graph.nodes, family="creature", budget="high",
        convention=ATTACHMENT_LENGTH,
    )
    assert refinement.membranes
    for membrane in refinement.membranes:
        # A flat triangle read as a cut-out; the bowed outline has more points.
        assert len(membrane.outline) >= 4
        assert 0 < membrane.thickness <= 2


def test_creature_camera_presets_offer_body_and_span_framing():
    from general_3d_engine.camera import select_camera_framing
    from general_3d_engine.models import ObjectFamily

    body = select_camera_framing(
        ObjectFamily.CREATURE, (6.7, 9.9, 5.8),
        preset_override="creature_body_focus",
    )
    span = select_camera_framing(
        ObjectFamily.CREATURE, (6.7, 9.9, 5.8),
        preset_override="creature_full_span",
    )
    assert body.preset == "creature_body_focus"
    assert span.preset == "creature_full_span"
    # Body focus fills more of the frame.
    assert body.margin < span.margin


def test_a_square_render_is_framed_on_a_square_field_of_view():
    """Fitting to a 36x24 sensor's vertical FOV parked the camera too far."""
    from math import atan, isclose, radians

    from core.camera_framing import fit_distance, rendered_fov

    lens_angle = 2 * atan(18.0 / 45.0)  # 45mm lens on a 36mm sensor
    horizontal, vertical = rendered_fov(lens_angle, "AUTO", 1.0)
    assert isclose(horizontal, vertical)
    assert isclose(horizontal, lens_angle)

    # A widescreen render really is narrower vertically.
    wide_h, wide_v = rendered_fov(lens_angle, "AUTO", 16 / 9)
    assert wide_v < wide_h == lens_angle

    # A portrait render fits the vertical axis instead.
    tall_h, tall_v = rendered_fov(lens_angle, "AUTO", 9 / 16)
    assert tall_h < tall_v == lens_angle

    # The square case must place the camera closer than the old 36x24 read.
    box = ((-1.0, -1.0, 0.0), (1.0, 1.0, 4.0))
    old_vertical = 2 * atan(12.0 / 45.0)
    _, _, corrected = fit_distance(*box, min(horizontal, vertical), 1.0)
    _, _, previous = fit_distance(*box, old_vertical, 1.0)
    assert corrected < previous

    with pytest.raises(ValueError):
        rendered_fov(radians(45), "AUTO", 0.0)


def _screen_extent(points, view, margin, fov):
    """Where the fitted camera actually puts the points, in -1..1 frame units."""
    from math import tan

    from core.camera_framing import _cross, _normalize, fit_distance_for_view

    low = tuple(min(p[i] for p in points) for i in range(3))
    high = tuple(max(p[i] for p in points) for i in range(3))
    target, _, distance = fit_distance_for_view(
        low, high, view, fov, fov, margin, points
    )
    forward = _normalize(view)
    world_up = (0.0, 0.0, 1.0) if abs(forward[2]) < .999 else (0.0, 1.0, 0.0)
    right = _normalize(_cross(forward, world_up))
    up = _normalize(_cross(right, forward))
    location = tuple(target[i] - forward[i] * distance for i in range(3))
    tangent = tan(fov / 2)
    horizontal, vertical = [], []
    for point in points:
        offset = tuple(point[i] - location[i] for i in range(3))
        depth = sum(offset[i] * forward[i] for i in range(3))
        assert depth > 0, "the subject must be in front of the camera"
        horizontal.append(
            sum(offset[i] * right[i] for i in range(3)) / depth / tangent
        )
        vertical.append(
            sum(offset[i] * up[i] for i in range(3)) / depth / tangent
        )
    return min(horizontal), max(horizontal), min(vertical), max(vertical)


@pytest.mark.parametrize("view", [
    (0, 1, 0), (-.78, 1.0, -.26), (-.92, 1.0, -.34), (1, .2, -.9),
])
def test_a_fitted_subject_lands_inside_the_frame_and_centred(view):
    """The whole subject must fit, centred, from any supported viewpoint."""
    from math import atan

    # A wingspan-dominated subject staged away from the world origin, which is
    # where the framing errors showed up.
    points = [
        (16.4, -6.8, -.1), (23.4, 6.8, 4.4), (20.0, 0.0, 1.3),
        (17.0, -6.8, 3.9), (22.9, 6.8, .2), (19.5, -2.0, 4.4),
    ]
    fov = 2 * atan(18.0 / 45.0)
    left, right_edge, bottom, top = _screen_extent(points, view, 1.0, fov)
    # The fit is exact, so the extreme point lands on the frame edge itself.
    edge = 1.0 + 1e-9
    assert -edge <= left and right_edge <= edge
    assert -edge <= bottom and top <= edge
    # One axis fills the frame; the subject is centred on both.
    assert max(right_edge - left, top - bottom) > 1.99
    assert abs(left + right_edge) < 1e-3
    assert abs(bottom + top) < 1e-3


def test_framing_fits_what_the_camera_sees_not_the_bounding_sphere():
    """An elongated subject was framed against its diagonal and looked tiny."""
    from math import atan, tan

    from core.camera_framing import fit_distance, fit_distance_for_view

    fov = 2 * atan(18.0 / 45.0)
    # A wingspan-dominated subject: wide across Y, shallow in X and Z.
    low, high = (-1.0, -5.0, -1.0), (1.0, 5.0, 1.0)
    view = (1.0, 0.0, 0.0)  # looking along X sees the full span

    _, _, sphere = fit_distance(low, high, fov, 1.0)
    _, radius, projected = fit_distance_for_view(low, high, view, fov, fov, 1.0)
    assert projected < sphere

    # The span must still fit: half of it inside the half-angle at that range.
    visible_half = (projected - 1.0) * tan(fov / 2)
    assert visible_half >= 5.0 - 1e-6
    # ...and not by a wide margin, which is the point of the change.
    assert visible_half < 5.0 * 1.05
    assert radius > 5.0  # the sphere is still reported for clip planes

    with pytest.raises(ValueError):
        fit_distance_for_view(low, high, (0.0, 0.0, 0.0), fov, fov, 1.0)


def test_a_larger_margin_pulls_the_camera_back():
    from math import atan

    from core.camera_framing import fit_distance_for_view

    fov = 2 * atan(18.0 / 45.0)
    box = ((-1.0, -1.0, 0.0), (1.0, 1.0, 3.0))
    _, _, tight = fit_distance_for_view(box[0], box[1], (0, 1, 0), fov, fov, 1.0)
    _, _, loose = fit_distance_for_view(box[0], box[1], (0, 1, 0), fov, fov, 1.5)
    assert loose > tight


def test_every_preset_margin_is_one_the_framing_tool_accepts():
    """A preset outside the tool's range cannot render at all."""
    from general_3d_engine.camera import (
        _PRESETS, MAX_MARGIN, MIN_MARGIN, select_camera_framing,
    )
    from general_3d_engine.models import ObjectFamily

    for name in _PRESETS:
        framing = select_camera_framing(
            ObjectFamily.CREATURE, (2.0, 2.0, 2.0), preset_override=name,
        )
        assert MIN_MARGIN <= framing.margin <= MAX_MARGIN, name
    for family in ObjectFamily:
        for dimensions in ((1, 1, 8), (8, 1, 1), (2, 3, 2)):
            framing = select_camera_framing(family, dimensions)
            assert MIN_MARGIN <= framing.margin <= MAX_MARGIN
