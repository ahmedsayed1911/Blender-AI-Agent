"""Translate semantic generation blueprints into constrained geometry plans."""

from __future__ import annotations

from math import sqrt

from generation_engine.models import GenerationBlueprint, GenerationDomain

from .models import (
    AttachmentDefinition, ContinuityConstraint, CrossSectionProfile,
    GeometryIntent, GeometryOperation, GeometryPlan, GeometrySpecification,
    ProfileType, RefinementLevel, SkeletonEdge, SkeletonGraph, SkeletonNode,
    SurfaceSegment, SymmetryDefinition,
)
from .profiles import profile_for_component
from .validation import validate_geometry_plan, validate_specification


def refinement_from_quality(value: str) -> RefinementLevel:
    return {
        "fast": RefinementLevel.BLOCKOUT,
        "balanced": RefinementLevel.REFINED,
        "quality": RefinementLevel.PRESENTATION,
        "blockout": RefinementLevel.BLOCKOUT,
        "refined": RefinementLevel.REFINED,
        "presentation": RefinementLevel.PRESENTATION,
    }.get(value, RefinementLevel.REFINED)


def build_geometry_specification(
    blueprint: GenerationBlueprint,
    refinement_level: RefinementLevel | str = RefinementLevel.REFINED,
) -> GeometrySpecification:
    level = refinement_level if isinstance(refinement_level, RefinementLevel) \
        else refinement_from_quality(refinement_level)
    nodes: list[SkeletonNode] = []
    edges: list[SkeletonEdge] = []
    profiles: dict[str, CrossSectionProfile] = {}
    surfaces: list[SurfaceSegment] = []
    attachments: list[AttachmentDefinition] = []
    symmetry: dict[str, list[str]] = {}
    known = {item.component_id: item for item in blueprint.component_graph.nodes}
    for item in blueprint.component_graph.nodes:
        radius = max(.01, min(item.dimensions) / 2)
        nodes.append(SkeletonNode(
            item.component_id, item.semantic_role, tuple(item.location), radius,
            tuple(item.rotation_degrees), item.parent_id,
            item.symmetry_group,
            ("grounded",) if "grounded" in item.validation_rules else (),
        ))
        profile = profile_for_component(item.component_type, level)
        profiles.setdefault(profile.profile_id, profile)
        edge_id = None
        if item.parent_id and item.parent_id in known:
            parent = known[item.parent_id]
            edge_id = f"edge_{item.parent_id}_{item.component_id}"
            edges.append(SkeletonEdge(
                edge_id, item.parent_id, item.component_id,
                item.semantic_role, max(.01, min(parent.dimensions)/2),
                radius, "controlled_curve",
                2 if level == RefinementLevel.BLOCKOUT else 3,
                "profiled_segment",
            ))
            anchor = item.attachment_point or tuple(item.location)
            attachments.append(AttachmentDefinition(
                f"attach_{item.component_id}", item.parent_id,
                item.component_id, tuple(anchor), .02,
            ))
        surfaces.append(SurfaceSegment(
            f"surface_{item.component_id}", item.component_id,
            item.semantic_role, edge_id, profile.profile_id,
            item.material_role, .035,
        ))
        if item.symmetry_group:
            symmetry.setdefault(item.symmetry_group, []).append(item.component_id)
    graph = SkeletonGraph(
        tuple(nodes), tuple(edges), (blueprint.root_component,)
    )
    spec = GeometrySpecification(
        f"geometry-{blueprint.blueprint_id}",
        GeometryIntent(blueprint.domain.value, blueprint.category, level),
        graph, tuple(profiles.values()), tuple(surfaces), tuple(attachments),
        tuple(ContinuityConstraint(
            tuple(constraint.component_ids), .08
        ) for constraint in blueprint.constraints),
        tuple(SymmetryDefinition(key, tuple(value)) for key, value in symmetry.items()),
        tuple(blueprint.material_roles),
        tuple(blueprint.camera_subjects),
        ("finite_geometry", "bounded_complexity", "owned_components"),
        tuple(blueprint.assumptions),
    )
    result = validate_specification(spec)
    if not result.valid:
        raise ValueError("; ".join(result.errors))
    return spec


def _path_for(item, parent):
    start = tuple(item.attachment_point or parent.location if parent else item.location)
    end = tuple(
        2 * item.location[i] - start[i] for i in range(3)
    )
    midpoint = tuple(
        (start[i] + end[i]) / 2 + (
            item.dimensions[2] * .12 if i == 2 else 0
        ) for i in range(3)
    )
    return [list(start), list(midpoint), list(end)]


def compile_geometry_plan(
    specification: GeometrySpecification, blueprint: GenerationBlueprint, *,
    plan_id: str, job_id: str, revision_id: str,
    max_operations: int = 160,
) -> GeometryPlan:
    level = specification.intent.refinement_level
    sides = {
        RefinementLevel.BLOCKOUT: 8,
        RefinementLevel.REFINED: 12,
        RefinementLevel.PRESENTATION: 16,
    }[level]
    profile_map = {item.profile_id: item for item in specification.profiles}
    node_map = {item.component_id: item for item in blueprint.component_graph.nodes}
    operations: list[GeometryOperation] = []
    estimated_vertices = estimated_faces = 0
    path_types = {"neck", "tail", "horn", "cable", "mandible"}
    lathe_types = {"base", "shade", "housing"}
    for surface in specification.surfaces:
        item = node_map[surface.component_id]
        name = item.generated_object_names[0]
        ownership = {
            "plan_id": plan_id, "job_id": job_id, "revision_id": revision_id,
            "component_id": item.component_id,
            "semantic_role": item.semantic_role,
        }
        if item.component_type in path_types:
            parent = node_map.get(item.parent_id)
            args = {
                **ownership, "name": name, "points": _path_for(item, parent),
                "radii": [
                    max(item.dimensions[0], item.dimensions[1])*.56,
                    max(item.dimensions[0], item.dimensions[1])*.42,
                    max(item.dimensions[0], item.dimensions[1])*.22,
                ],
                "profile": "circular", "sides": sides, "capped": True,
                "smooth": level != RefinementLevel.BLOCKOUT,
                "material_role": item.material_role,
                "_estimated_vertices": sides*3+2,
                "_estimated_faces": sides*3,
            }
            tool = "create_polyline_tube"
        elif (blueprint.domain == GenerationDomain.HARD_SURFACE_PRODUCT
              and item.component_type in lathe_types):
            radius = max(item.dimensions[0], item.dimensions[1])/2
            height = item.dimensions[2]
            if item.component_type == "shade":
                profile_points = [[0.10, -.5*height], [radius, -.42*height],
                                  [radius*.9, .42*height], [0.08, .5*height]]
            else:
                profile_points = [[0, -.5*height], [radius, -.45*height],
                                  [radius, .4*height], [radius*.82, .5*height]]
            args = {
                **ownership, "name": name, "profile_points": profile_points,
                "axis": "Z", "segments": max(12, sides*2), "capped": True,
                "smooth": level != RefinementLevel.BLOCKOUT,
                "location": list(item.location),
                "rotation_degrees": list(item.rotation_degrees),
                "material_role": item.material_role,
                "_estimated_vertices": len(profile_points)*max(12, sides*2),
                "_estimated_faces": (len(profile_points)-1)*max(12, sides*2),
            }
            tool = "create_lathed_profile"
        else:
            parent = node_map.get(item.parent_id)
            if item.attachment_point is not None:
                start = tuple(item.attachment_point)
            elif parent is None or item.component_type in {"body", "head", "jaw"}:
                axis = max(range(3), key=lambda index: item.dimensions[index])
                start_values = list(item.location)
                start_values[axis] -= item.dimensions[axis]/2
                start = tuple(start_values)
            else:
                start = (
                    item.location[0], item.location[1],
                    item.location[2]-item.dimensions[2]/2,
                )
            end = tuple(2*item.location[i]-start[i] for i in range(3))
            profile = profile_map[surface.profile_id]
            args = {
                **ownership, "name": name, "start": list(start),
                "end": list(end), "start_dimensions": [
                    item.dimensions[0], item.dimensions[1]],
                "end_dimensions": [
                    item.dimensions[0]*.82, item.dimensions[1]*.82],
                "profile": profile.profile_type.value, "sides": sides,
                "curvature": [0.0, 0.0, min(item.dimensions)*.08],
                "twist_degrees": 0.0, "capped": True,
                "smooth": level != RefinementLevel.BLOCKOUT,
                "material_role": item.material_role,
                "_estimated_vertices": sides*3+2,
                "_estimated_faces": sides*3,
            }
            if sqrt(sum((end[i]-start[i])**2 for i in range(3))) < .001:
                args["end"][2] += max(.02, item.dimensions[2])
            tool = "create_profiled_segment"
        estimated_vertices += args["_estimated_vertices"]
        estimated_faces += args["_estimated_faces"]
        public_args = {key: value for key, value in args.items()
                       if not key.startswith("_")}
        operations.append(GeometryOperation(
            f"geo_{len(operations)+1:03d}", tool, item.component_id,
            item.semantic_role, public_args,
        ))
    plan = GeometryPlan(
        plan_id, level, tuple(operations), estimated_vertices, estimated_faces
    )
    result = validate_geometry_plan(plan, max_operations=max_operations)
    if not result.valid:
        raise ValueError("; ".join(result.errors))
    return plan
