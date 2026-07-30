"""Controlled hard-surface and stylized-creature generator plugins."""

from __future__ import annotations

from dataclasses import dataclass, replace

from .blueprint import with_generated_names
from .models import (
    ComponentGraph, ComponentNode, GenerationBlueprint,
    GenerationConstraint, GenerationDomain, GenerationIntent,
    GenerationValidationResult,
)
from .validation import validate_blueprint


def _node(
    component_id, kind, parent, role, dimensions, location, *,
    rotation=(0.0, 0.0, 0.0), attachment=None, symmetry=None,
    material="primary_body", strategy="cube", rules=(),
):
    return ComponentNode(
        component_id, kind, parent, role, dimensions, location, rotation,
        attachment, symmetry, material, strategy,
        (() if parent is None else (parent,)), tuple(rules),
    )


def _stage(nodes, offset_x: float):
    """Place a generated subject away from preserved factory-origin objects."""
    return tuple(
        replace(
            node,
            location=(
                node.location[0]+offset_x,
                node.location[1],
                node.location[2],
            ),
            attachment_point=(
                None if node.attachment_point is None else (
                    node.attachment_point[0]+offset_x,
                    node.attachment_point[1],
                    node.attachment_point[2],
                )
            ),
        )
        for node in nodes
    )


@dataclass(frozen=True, slots=True)
class HardSurfaceProductGenerator:
    domain = GenerationDomain.HARD_SURFACE_PRODUCT
    name = "controlled-hard-surface"
    version = "1.0"
    supported_categories = ("desk_lamp", "bottle", "speaker", "storage_crate")
    supported_styles = ("modern", "industrial", "game_stylized")
    supported_features = ("bevels", "shared_materials", "studio_preview")
    limitations = ("primitive construction", "no mechanical simulation")
    required_tools = (
        "create_primitive", "create_material", "assign_material",
        "add_bevel_modifier", "create_light", "set_camera",
        "frame_camera_on_objects", "configure_render", "render_preview",
    )
    maximum_complexity = 24

    def build_blueprint(self, intent: GenerationIntent) -> GenerationBlueprint:
        if intent.category != "desk_lamp":
            raise ValueError(
                f"{intent.category} is declared but not implemented in Phase 1"
            )
        nodes = _stage((
            _node("base", "base", None, "foundation", (.42, .42, .08),
                  (0, 0, .04), material="rubber", strategy="cylinder",
                  rules=("grounded",)),
            _node("lower_arm", "arm", "base", "support", (.09, .09, .65),
                  (0, 0, .42), rotation=(0, -18, 0),
                  attachment=(0, 0, .08), material="metal",
                  strategy="tapered_segment"),
            _node("joint", "joint", "lower_arm", "articulation",
                  (.16, .16, .16), (.10, 0, .72),
                  attachment=(0, 0, .72), material="secondary_body",
                  strategy="sphere"),
            _node("upper_arm", "arm", "joint", "support", (.08, .08, .58),
                  (.25, 0, .96), rotation=(0, 35, 0),
                  attachment=(.10, 0, .72), material="metal",
                  strategy="tapered_segment"),
            _node("shade", "shade", "upper_arm", "light_direction",
                  (.38, .38, .28), (.47, 0, 1.21), rotation=(0, 55, 0),
                  attachment=(.43, 0, 1.18), material="primary_body",
                  strategy="tapered_segment"),
            _node("bulb_housing", "housing", "shade", "light_source",
                  (.18, .18, .18), (.57, 0, 1.14),
                  attachment=(.53, 0, 1.15), material="emissive_hint",
                  strategy="sphere"),
            _node("cable_hint", "cable", "base", "detail",
                  (.025, .025, .45), (-.12, .04, .28),
                  attachment=(0, 0, .08), material="rubber",
                  strategy="cylinder"),
        ), 20.0)
        blueprint = GenerationBlueprint(
            "modern-desk-lamp", self.domain, intent.category, intent.style,
            (.9, .55, 1.35), "base", ComponentGraph("base", nodes),
            (
                GenerationConstraint(
                    "connected_arm_chain",
                    ("base", "lower_arm", "joint", "upper_arm", "shade"),
                ),
                GenerationConstraint("ground_contact", ("base",)),
            ),
            ("primary_body", "secondary_body", "metal", "rubber",
             "emissive_hint"),
            "none", intent.detail_level,
            ("base", "lower_arm", "joint", "upper_arm", "shade",
             "bulb_housing"),
            ("recognizable_lamp_silhouette", "full_product_visible"),
            intent.assumptions + self.limitations,
        )
        return with_generated_names(blueprint)

    def validate_blueprint(self, blueprint) -> GenerationValidationResult:
        return validate_blueprint(blueprint)

    def compile_plan(self, blueprint, **kwargs):
        from .compiler import compile_blueprint
        return compile_blueprint(blueprint, **kwargs)


@dataclass(frozen=True, slots=True)
class StylizedCreatureGenerator:
    domain = GenerationDomain.STYLIZED_CREATURE
    name = "controlled-stylized-creature"
    version = "1.0"
    supported_categories = ("quadruped_creature",)
    supported_styles = (
        "cute", "game_stylized", "low_poly", "dark_fantasy_blockout",
    )
    supported_features = (
        "bilateral_symmetry", "paired_horns", "dorsal_spines",
        "simple_pose", "dynamic_anatomy", "wings", "radial_limbs",
        "segmented_tail",
    )
    limitations = (
        "procedural stylized blockout", "not anatomical realism",
        "not production topology", "not rigged",
    )
    required_tools = HardSurfaceProductGenerator.required_tools
    maximum_complexity = 60

    def build_blueprint(self, intent: GenerationIntent) -> GenerationBlueprint:
        from anatomy_engine import (
            AnatomyArchetype, build_anatomy_graph, classify_archetype,
            compile_anatomy_to_components,
        )
        try:
            archetype = AnatomyArchetype(intent.subtype)
        except ValueError:
            archetype = classify_archetype(intent.raw_request)
        anatomy = build_anatomy_graph(archetype)
        nodes = list(compile_anatomy_to_components(anatomy))
        by_id = {node.component_id: node for node in nodes}

        head = next(node for node in nodes if node.component_type == "head")
        body_chain = []
        current: str | None = head.component_id
        while current is not None:
            body_chain.append(current)
            current = by_id[current].parent_id
        body_chain.reverse()
        jaw = next((node for node in nodes if node.component_type == "jaw"), None)
        if jaw is not None:
            body_chain.append(jaw.component_id)
        grounded_limbs = tuple(
            node.component_id for node in nodes
            if "grounded" in node.validation_rules
        )
        bilateral_features = tuple(
            node.component_id for node in nodes if node.symmetry_group
        )
        constraints = [GenerationConstraint("body_chain", tuple(body_chain))]
        if grounded_limbs:
            constraints.append(
                GenerationConstraint("grounded_limbs", grounded_limbs)
            )
        if bilateral_features:
            constraints.append(
                GenerationConstraint("bilateral_features", bilateral_features)
            )
        material_roles = tuple(dict.fromkeys(node.material_role for node in nodes))
        validation_rules = ("coherent_silhouette", "head_visible", "full_body_visible")
        if any(node.component_type == "leg" for node in nodes):
            validation_rules += ("limbs_visible",)

        blueprint = GenerationBlueprint(
            f"{archetype.value.replace('_', '-')}-creature", self.domain,
            intent.category, intent.style, intent.target_scale,
            anatomy.graph.root_id,
            ComponentGraph(anatomy.graph.root_id, _stage(tuple(nodes), 20.0)),
            tuple(constraints), material_roles, "bilateral_x",
            intent.detail_level,
            tuple(node.component_id for node in nodes), validation_rules,
            intent.assumptions + self.limitations,
        )
        return with_generated_names(blueprint)

    def validate_blueprint(self, blueprint) -> GenerationValidationResult:
        return validate_blueprint(blueprint)

    def compile_plan(self, blueprint, **kwargs):
        from .compiler import compile_blueprint
        return compile_blueprint(blueprint, **kwargs)


@dataclass(frozen=True, slots=True)
class InteriorEnvironmentGenerator:
    """Adapter over the accepted interior design-intelligence pipeline."""

    domain = GenerationDomain.INTERIOR_ENVIRONMENT
    name = "interior-design-intelligence-adapter"
    version = "1.0"
    supported_categories = ("living_room", "bedroom", "office", "coffee_shop")
    supported_styles = (
        "modern", "minimalist", "scandinavian", "industrial",
    )
    supported_features = ("semantic_layout", "camera_candidates", "preview")
    limitations = ("primitive-built interiors",)
    required_tools = HardSurfaceProductGenerator.required_tools
    maximum_complexity = 24

    def build_blueprint(self, intent: GenerationIntent) -> GenerationBlueprint:
        from design_intelligence import (
            create_component_plan, resolve_room_specification, resolve_style,
        )
        from design_intelligence.models import DesignIntent
        requested = {
            "living_room": ("sofa", "coffee_table", "rug"),
            "bedroom": ("bed", "nightstand"),
            "office": ("desk", "chair", "bookshelf"),
            "coffee_shop": ("counter", "cafe_table", "chair"),
        }[intent.category]
        design_intent = DesignIntent(
            intent.raw_request, intent.category, intent.style,
            intent.purpose, requested, assumptions=intent.assumptions,
        )
        component_plan = create_component_plan(
            design_intent, resolve_room_specification(design_intent),
            resolve_style(intent.style),
        )
        nodes = tuple(_node(
            item.instance_id, item.component_type,
            None if item.component_type == "floor" else "floor_01",
            item.material_role, item.dimensions, item.location,
            material=(
                item.material_role
                if item.material_role in {
                    "primary_body", "secondary_body", "metal", "rubber",
                } else "primary_body"
            ),
        ) for item in component_plan.components)
        return with_generated_names(GenerationBlueprint(
            component_plan.plan_id, self.domain, intent.category, intent.style,
            (component_plan.room.width, component_plan.room.depth,
             component_plan.room.height),
            "floor_01", ComponentGraph("floor_01", nodes),
            (), tuple(dict.fromkeys(node.material_role for node in nodes)),
            "none", intent.detail_level,
            tuple(node.component_id for node in nodes),
            ("interior_layout_validation",), intent.assumptions,
        ))

    def validate_blueprint(self, blueprint) -> GenerationValidationResult:
        return validate_blueprint(blueprint)

    def compile_plan(self, blueprint, **kwargs):
        from design_intelligence import (
            compile_component_plan, create_component_plan,
            resolve_room_specification, resolve_style,
        )
        from design_intelligence.models import DesignIntent
        requested = tuple(
            node.component_type for node in blueprint.component_graph.nodes
            if node.component_type not in {"floor", "wall"}
        )
        intent = DesignIntent(
            blueprint.assumptions[0] if blueprint.assumptions else blueprint.category,
            blueprint.category, blueprint.style, "interior environment",
            requested, assumptions=blueprint.assumptions,
        )
        component_plan = create_component_plan(
            intent, resolve_room_specification(intent),
            resolve_style(intent.style),
        )
        return compile_component_plan(
            component_plan, render_preview=kwargs.get("render_preview", True),
            max_objects=kwargs.get("max_objects", 80),
            max_steps=kwargs.get("max_steps", 180),
        )
