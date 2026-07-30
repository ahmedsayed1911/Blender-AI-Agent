"""Controlled Blender mutations used by the Phase 1 design tools.

This module is the only Phase 1 design layer that imports Blender. Public tool
rotations are degrees; conversion to/from Blender radians happens here.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, replace
from math import degrees, radians
import os
from pathlib import Path
import struct
import time
from typing import Iterator

import bpy

from core.design_models import (
    CameraData,
    LightData,
    MaterialAssignmentResult,
    MaterialData,
    ObjectMutationResult,
    TransformData,
    color as validate_color,
    finite,
    object_name as validate_name,
    vector3,
)
from core.visual_models import (
    CameraAimResult,
    CameraFramingData,
    CollectionData,
    CollectionMoveResult,
    ModifierResult,
    ProceduralModifierResult,
    RenderConfigurationResult,
    RenderPreviewResult,
    RenderSettingsData,
    ShadingResult,
)
from core.camera_framing import (
    combined_bounds, fit_distance_for_view, rendered_fov,
)
from core.render_validation import analyze_rgba_pixels
from core.export_models import (
    GLBExportResult, ModelBounds, validate_glb,
)
from core.geometry_models import GeometryObjectResult


def _transform(obj: object) -> TransformData:
    return TransformData(
        location=tuple(float(value) for value in obj.location),
        rotation_degrees=tuple(degrees(float(value)) for value in obj.rotation_euler),
        scale=tuple(float(value) for value in obj.scale),
    )


def _set_transform(
    obj: object,
    *,
    location: object | None = None,
    rotation_degrees: object | None = None,
    scale: object | None = None,
) -> None:
    if location is not None:
        obj.location = vector3(location, "location")
    if rotation_degrees is not None:
        rotation = vector3(rotation_degrees, "rotation_degrees")
        obj.rotation_euler = tuple(radians(value) for value in rotation)
    if scale is not None:
        obj.scale = vector3(scale, "scale", positive=True)


def _object(name: str) -> object:
    value = bpy.data.objects.get(validate_name(name))
    if value is None:
        raise ValueError(f"Object not found: {name}")
    return value


def _unused_object_name(name: str) -> str:
    value = validate_name(name)
    if bpy.data.objects.get(value) is not None:
        raise ValueError(f"Object already exists: {value}")
    return value


@contextmanager
def _selection_guard() -> Iterator[None]:
    view_layer = bpy.context.view_layer
    selected = tuple(bpy.context.selected_objects)
    active = view_layer.objects.active
    try:
        yield
    finally:
        for obj in tuple(bpy.context.selected_objects):
            obj.select_set(False)
        for obj in selected:
            if obj.name in view_layer.objects:
                obj.select_set(True)
        if active is not None and active.name in view_layer.objects:
            view_layer.objects.active = active


class BlenderDesignService:
    """Small allowlisted adapter; it accepts data, never Python source."""

    @staticmethod
    def _owned_mesh_result(obj, ownership, profile):
        edge_faces = {
            tuple(sorted((edge.vertices[0], edge.vertices[1]))): 0
            for edge in obj.data.edges
        }
        degenerate = 0
        for polygon in obj.data.polygons:
            if polygon.area <= 1e-10:
                degenerate += 1
            for edge_key in polygon.edge_keys:
                key = tuple(sorted(edge_key))
                if key in edge_faces:
                    edge_faces[key] += 1
        loose = sum(1 for count in edge_faces.values() if count == 0)
        non_manifold = sum(1 for count in edge_faces.values() if count != 2)
        return GeometryObjectResult(
            obj.name, obj.type, _transform(obj), ownership["plan_id"],
            ownership["job_id"], ownership["revision_id"],
            ownership["component_id"], ownership["semantic_role"], profile,
            len(obj.data.vertices), len(obj.data.edges), len(obj.data.polygons),
            loose, non_manifold, degenerate,
        )

    @staticmethod
    def _apply_ownership(obj, ownership):
        obj["baa_owned"] = True
        for key, value in ownership.items():
            obj[f"baa_{key}"] = validate_name(value, name=key)
        if obj.data is not None:
            obj.data["baa_owned"] = True
            for key, value in ownership.items():
                obj.data[f"baa_{key}"] = value

    @staticmethod
    def _mesh_object(name, vertices, faces, ownership, smooth, profile):
        target = _unused_object_name(name)
        mesh = bpy.data.meshes.new(f"{target}Mesh")
        mesh.from_pydata(vertices, [], faces)
        mesh.validate(verbose=False)
        mesh.update()
        if not mesh.vertices or not mesh.polygons:
            bpy.data.meshes.remove(mesh)
            raise RuntimeError("Controlled geometry produced an empty mesh")
        obj = bpy.data.objects.new(target, mesh)
        bpy.context.scene.collection.objects.link(obj)
        BlenderDesignService._apply_ownership(obj, ownership)
        for polygon in mesh.polygons:
            polygon.use_smooth = bool(smooth)
        return BlenderDesignService._owned_mesh_result(obj, ownership, profile)

    def create_profiled_segment(
        self, *, name, plan_id, job_id, revision_id, component_id,
        semantic_role, start, end, start_dimensions, end_dimensions,
        profile, sides, curvature, twist_degrees, capped, smooth,
        material_role,
    ):
        from math import cos, pi, sin
        from mathutils import Vector

        a, b = Vector(vector3(start, "start")), Vector(vector3(end, "end"))
        direction = b-a
        if direction.length <= 1e-6:
            raise ValueError("profiled segment length must be non-zero")
        curve = Vector(vector3(curvature, "curvature"))
        tangent = direction.normalized()
        basis_x = tangent.cross(Vector((0, 0, 1)))
        if basis_x.length <= 1e-6:
            basis_x = tangent.cross(Vector((0, 1, 0)))
        basis_x.normalize()
        basis_y = tangent.cross(basis_x).normalized()
        vertices = []
        rings = (a, (a+b)/2+curve, b)
        for ring_index, center in enumerate(rings):
            t = ring_index/2
            dx = (start_dimensions[0]*(1-t)+end_dimensions[0]*t)/2
            dy = (start_dimensions[1]*(1-t)+end_dimensions[1]*t)/2
            twist = radians(float(twist_degrees))*t
            for index in range(sides):
                angle = 2*pi*index/sides + twist
                vertices.append(tuple(center+basis_x*(cos(angle)*dx)
                                      + basis_y*(sin(angle)*dy)))
        faces = []
        for ring in range(2):
            for index in range(sides):
                nxt = (index+1) % sides
                faces.append((ring*sides+index, ring*sides+nxt,
                              (ring+1)*sides+nxt, (ring+1)*sides+index))
        if capped:
            faces.extend((tuple(reversed(range(sides))),
                          tuple(range(2*sides, 3*sides))))
        ownership = dict(plan_id=plan_id, job_id=job_id,
                         revision_id=revision_id, component_id=component_id,
                         semantic_role=semantic_role)
        return self._mesh_object(name, vertices, faces, ownership, smooth, profile)

    @staticmethod
    def _section_offsets(profile, sides, width, height, corner_radius):
        """Unit cross-section offsets for one allowlisted profile shape.

        Returns ``sides`` (x, y) pairs describing a closed outline. Shapes are
        fixed formulas; no outline is ever supplied by a model.
        """
        from math import cos, pi, sin

        half_w, half_h = width / 2.0, height / 2.0
        points = []
        for index in range(sides):
            t = index / sides
            angle = 2 * pi * t
            cosine, sine = cos(angle), sin(angle)
            if profile == "circular":
                x, y = cosine * half_w, sine * half_w
            elif profile == "elliptical":
                x, y = cosine * half_w, sine * half_h
            elif profile == "rounded_rectangular":
                # Superellipse: corner_radius 0 is boxy, 1 is elliptical.
                power = 2.0 + (1.0 - min(1.0, max(0.0, corner_radius))) * 6.0
                x = half_w * (abs(cosine) ** (2.0 / power)) * (1 if cosine >= 0 else -1)
                y = half_h * (abs(sine) ** (2.0 / power)) * (1 if sine >= 0 else -1)
            elif profile == "lens":
                # Blade-like: wide in x, tapering to sharp edges at +/-x.
                x = cosine * half_w
                y = sine * half_h * (1.0 - abs(cosine) ** 1.6)
            elif profile == "hexagonal":
                segment = int(t * 6) % 6
                local = t * 6 - int(t * 6)
                corners = [
                    (1.0, 0.0), (0.5, 0.866), (-0.5, 0.866),
                    (-1.0, 0.0), (-0.5, -0.866), (0.5, -0.866),
                ]
                start_corner = corners[segment]
                end_corner = corners[(segment + 1) % 6]
                x = (start_corner[0] + (end_corner[0] - start_corner[0]) * local) * half_w
                y = (start_corner[1] + (end_corner[1] - start_corner[1]) * local) * half_h
            else:  # teardrop
                x = cosine * half_w
                y = sine * half_h * (0.55 + 0.45 * (1.0 - cosine) / 2.0)
            points.append((x, y))
        return points

    def create_lofted_form(
        self, *, name, plan_id, job_id, revision_id, component_id,
        semantic_role, path, sections, sides, capped, smooth, material_role,
    ):
        """Sweep explicit cross-sections along an explicit path."""
        from math import radians as _radians
        from mathutils import Vector

        centers = [Vector(vector3(point, "path point")) for point in path]
        vertices = []
        for index, center in enumerate(centers):
            tangent = (
                centers[1] - centers[0] if index == 0 else
                centers[-1] - centers[-2] if index == len(centers) - 1 else
                centers[index + 1] - centers[index - 1]
            )
            if tangent.length <= 1e-6:
                tangent = Vector((0.0, 0.0, 1.0))
            tangent = tangent.normalized()
            basis_x = tangent.cross(Vector((0.0, 0.0, 1.0)))
            if basis_x.length <= 1e-6:
                basis_x = tangent.cross(Vector((0.0, 1.0, 0.0)))
            basis_x.normalize()
            basis_y = tangent.cross(basis_x).normalized()

            section = sections[index]
            roll = _radians(float(section.get("roll_degrees", 0.0)))
            offsets = self._section_offsets(
                section["profile"], sides,
                float(section["width"]), float(section["height"]),
                float(section.get("corner_radius", 0.0)),
            )
            for offset_x, offset_y in offsets:
                if roll:
                    from math import cos as _cos, sin as _sin
                    rotated_x = offset_x * _cos(roll) - offset_y * _sin(roll)
                    rotated_y = offset_x * _sin(roll) + offset_y * _cos(roll)
                    offset_x, offset_y = rotated_x, rotated_y
                vertices.append(tuple(
                    center + basis_x * offset_x + basis_y * offset_y
                ))

        faces = []
        ring_count = len(centers)
        for ring in range(ring_count - 1):
            for index in range(sides):
                nxt = (index + 1) % sides
                faces.append((
                    ring * sides + index, ring * sides + nxt,
                    (ring + 1) * sides + nxt, (ring + 1) * sides + index,
                ))
        if capped:
            faces.append(tuple(reversed(range(sides))))
            faces.append(tuple(
                range((ring_count - 1) * sides, ring_count * sides)
            ))
        ownership = dict(
            plan_id=plan_id, job_id=job_id, revision_id=revision_id,
            component_id=component_id, semantic_role=semantic_role,
        )
        return self._mesh_object(
            name, vertices, faces, ownership, smooth,
            sections[0]["profile"],
        )

    def create_membrane_panel(
        self, *, name, plan_id, job_id, revision_id, component_id,
        semantic_role, outline, thickness, smooth, material_role,
    ):
        """Thin owned shell from a bounded outline.

        Triangulation policy is fixed: a fan from the centroid on each face
        plus quad side walls. No BMesh, no operators, no arbitrary topology.
        """
        from mathutils import Vector

        points = [Vector(vector3(point, "outline point")) for point in outline]
        count = len(points)
        centroid = sum(points, Vector((0.0, 0.0, 0.0))) / count

        # Best-fit normal via Newell's method over the outline.
        normal = Vector((0.0, 0.0, 0.0))
        for index in range(count):
            current = points[index]
            following = points[(index + 1) % count]
            normal.x += (current.y - following.y) * (current.z + following.z)
            normal.y += (current.z - following.z) * (current.x + following.x)
            normal.z += (current.x - following.x) * (current.y + following.y)
        if normal.length <= 1e-9:
            normal = Vector((0.0, 0.0, 1.0))
        normal.normalize()
        offset = normal * (float(thickness) / 2.0)

        vertices = [tuple(point + offset) for point in points]
        vertices += [tuple(point - offset) for point in points]
        vertices.append(tuple(centroid + offset))
        vertices.append(tuple(centroid - offset))
        top_centre = 2 * count
        bottom_centre = 2 * count + 1

        faces = []
        for index in range(count):
            following = (index + 1) % count
            faces.append((top_centre, index, following))
            faces.append((bottom_centre, count + following, count + index))
            faces.append((
                index, count + index, count + following, following,
            ))
        ownership = dict(
            plan_id=plan_id, job_id=job_id, revision_id=revision_id,
            component_id=component_id, semantic_role=semantic_role,
        )
        return self._mesh_object(
            name, vertices, faces, ownership, smooth, "membrane"
        )

    def create_polyline_tube(
        self, *, name, plan_id, job_id, revision_id, component_id,
        semantic_role, points, radii, profile, sides, capped, smooth,
        material_role,
    ):
        from math import cos, pi, sin
        from mathutils import Vector

        path = [Vector(vector3(point, "point")) for point in points]
        vertices = []
        for index, center in enumerate(path):
            tangent = (
                path[1]-path[0] if index == 0 else
                path[-1]-path[-2] if index == len(path)-1 else
                path[index+1]-path[index-1]
            ).normalized()
            bx = tangent.cross(Vector((0, 0, 1)))
            if bx.length <= 1e-6:
                bx = tangent.cross(Vector((0, 1, 0)))
            bx.normalize()
            by = tangent.cross(bx).normalized()
            for side in range(sides):
                angle = 2*pi*side/sides
                vertices.append(tuple(center + bx*cos(angle)*radii[index]
                                      + by*sin(angle)*radii[index]))
        faces = []
        for ring in range(len(path)-1):
            for side in range(sides):
                nxt = (side+1) % sides
                faces.append((ring*sides+side, ring*sides+nxt,
                              (ring+1)*sides+nxt, (ring+1)*sides+side))
        if capped:
            faces.extend((tuple(reversed(range(sides))),
                          tuple(range((len(path)-1)*sides, len(path)*sides))))
        ownership = dict(plan_id=plan_id, job_id=job_id,
                         revision_id=revision_id, component_id=component_id,
                         semantic_role=semantic_role)
        return self._mesh_object(name, vertices, faces, ownership, smooth, profile)

    def create_lathed_profile(
        self, *, name, plan_id, job_id, revision_id, component_id,
        semantic_role, profile_points, axis, segments, capped, smooth,
        location, rotation_degrees, material_role,
    ):
        from math import cos, pi, sin
        points = [(float(r), float(z)) for r, z in profile_points]
        vertices = []
        for radius, height in points:
            for index in range(segments):
                angle = 2*pi*index/segments
                xyz = (radius*cos(angle), radius*sin(angle), height)
                if axis == "X": xyz = (height, radius*cos(angle), radius*sin(angle))
                elif axis == "Y": xyz = (radius*cos(angle), height, radius*sin(angle))
                vertices.append(xyz)
        faces = []
        for ring in range(len(points)-1):
            for index in range(segments):
                nxt = (index+1) % segments
                faces.append((ring*segments+index, ring*segments+nxt,
                              (ring+1)*segments+nxt, (ring+1)*segments+index))
        if capped:
            faces.extend((tuple(reversed(range(segments))),
                          tuple(range((len(points)-1)*segments,
                                      len(points)*segments))))
        ownership = dict(plan_id=plan_id, job_id=job_id,
                         revision_id=revision_id, component_id=component_id,
                         semantic_role=semantic_role)
        result = self._mesh_object(
            name, vertices, faces, ownership, smooth, "lathed_profile"
        )
        obj = bpy.data.objects[result.name]
        _set_transform(obj, location=location, rotation_degrees=rotation_degrees)
        return replace(result, transform=_transform(obj))

    def create_primitive(
        self,
        *,
        primitive_type: str,
        name: str,
        location: object,
        rotation_degrees: object,
        scale: object,
    ) -> ObjectMutationResult:
        primitive = str(primitive_type).lower()
        operators = {
            "cube": bpy.ops.mesh.primitive_cube_add,
            "plane": bpy.ops.mesh.primitive_plane_add,
            "cylinder": bpy.ops.mesh.primitive_cylinder_add,
            "sphere": bpy.ops.mesh.primitive_uv_sphere_add,
        }
        if primitive not in operators:
            raise ValueError(f"Unsupported primitive_type: {primitive_type}")
        target_name = _unused_object_name(name)
        location_value = vector3(location, "location")
        rotation_value = vector3(rotation_degrees, "rotation_degrees")
        scale_value = vector3(scale, "scale", positive=True)

        with _selection_guard():
            before = set(bpy.data.objects)
            operators[primitive]()
            created = [obj for obj in bpy.data.objects if obj not in before]
            if len(created) != 1:
                raise RuntimeError(
                    f"Expected one created object, observed {len(created)}"
                )
            obj = created[0]
            obj.name = target_name
            if obj.data is not None:
                obj.data.name = f"{target_name}Mesh"
            _set_transform(
                obj,
                location=location_value,
                rotation_degrees=rotation_value,
                scale=scale_value,
            )
            result = ObjectMutationResult(
                name=obj.name,
                object_type=obj.type,
                transform=_transform(obj),
            )
        return result

    def create_tapered_segment(
        self, *, name: str, plan_id: str, start: object, end: object,
        start_radius: object, end_radius: object, segments: int,
        capped: bool, smooth: bool,
    ) -> ObjectMutationResult:
        from mathutils import Vector

        target_name = _unused_object_name(name)
        start_value = Vector(vector3(start, "start"))
        end_value = Vector(vector3(end, "end"))
        direction = end_value - start_value
        if direction.length <= 1e-6:
            raise ValueError("segment start and end must differ")
        radius1 = finite(start_radius, "start_radius", minimum=.001, maximum=2)
        radius2 = finite(end_radius, "end_radius", minimum=.001, maximum=2)
        if isinstance(segments, bool) or not isinstance(segments, int) \
                or not 8 <= segments <= 32:
            raise ValueError("segments must be 8..32")
        with _selection_guard():
            before = set(bpy.data.objects)
            bpy.ops.mesh.primitive_cone_add(
                vertices=segments, radius1=radius1, radius2=radius2,
                depth=direction.length,
                end_fill_type="NGON" if capped else "NOTHING",
                location=(start_value+end_value)/2,
            )
            created = [obj for obj in bpy.data.objects if obj not in before]
            if len(created) != 1:
                raise RuntimeError("Expected one tapered segment")
            obj = created[0]
            obj.name = target_name
            obj.data.name = f"{target_name}Mesh"
            obj.rotation_euler = direction.to_track_quat("Z", "Y").to_euler()
            obj["baa_plan_id"] = validate_name(plan_id, name="plan_id")
            obj["baa_owned"] = True
            if smooth:
                for polygon in obj.data.polygons:
                    polygon.use_smooth = True
            bpy.context.view_layer.update()
            return ObjectMutationResult(obj.name, obj.type, _transform(obj))

    def add_controlled_subdivision(
        self, *, object_name: str, plan_id: str, levels: int,
        render_levels: int, modifier_name: str,
    ) -> ProceduralModifierResult:
        obj = _object(object_name)
        owner = validate_name(plan_id, name="plan_id")
        if not obj.get("baa_owned") or obj.get("baa_plan_id") != owner:
            raise ValueError("Subdivision requires an object owned by this plan")
        if obj.type != "MESH":
            raise ValueError("Subdivision supports owned mesh objects only")
        if levels not in {1, 2} or render_levels not in {1, 2}:
            raise ValueError("Subdivision levels must be 1 or 2")
        name = validate_name(modifier_name, name="modifier_name")
        if obj.modifiers.get(name):
            raise ValueError(f"Duplicate modifier name: {name}")
        modifier = obj.modifiers.new(name, "SUBSURF")
        modifier.levels = levels
        modifier.render_levels = render_levels
        return ProceduralModifierResult(
            obj.name, name, "SUBSURF", levels, render_levels, False
        )

    def transform_object(
        self,
        *,
        object_name: str,
        location: object | None = None,
        rotation_degrees: object | None = None,
        scale: object | None = None,
    ) -> ObjectMutationResult:
        if location is None and rotation_degrees is None and scale is None:
            raise ValueError("At least one transform field must be supplied")
        obj = _object(object_name)
        previous = _transform(obj)
        _set_transform(
            obj,
            location=location,
            rotation_degrees=rotation_degrees,
            scale=scale,
        )
        return ObjectMutationResult(
            name=obj.name,
            object_type=obj.type,
            transform=_transform(obj),
            previous_transform=previous,
        )

    def duplicate_object(
        self,
        *,
        source_object_name: str,
        new_name: str,
        location: object | None = None,
        rotation_degrees: object | None = None,
        scale: object | None = None,
    ) -> ObjectMutationResult:
        source = _object(source_object_name)
        target_name = _unused_object_name(new_name)
        obj = source.copy()
        # Phase 1 duplicates object data so later edits cannot affect the source.
        if source.data is not None:
            obj.data = source.data.copy()
        collection = source.users_collection[0] if source.users_collection else bpy.context.scene.collection
        collection.objects.link(obj)
        obj.name = target_name
        _set_transform(
            obj,
            location=location,
            rotation_degrees=rotation_degrees,
            scale=scale,
        )
        return ObjectMutationResult(
            name=obj.name,
            object_type=obj.type,
            transform=_transform(obj),
            source_object_name=source.name,
        )

    def rename_object(self, *, object_name: str, new_name: str) -> ObjectMutationResult:
        obj = _object(object_name)
        target_name = _unused_object_name(new_name)
        previous_name = obj.name
        obj.name = target_name
        return ObjectMutationResult(
            name=obj.name,
            object_type=obj.type,
            transform=_transform(obj),
            old_name=previous_name,
        )

    def create_material(
        self,
        *,
        name: str,
        base_color: object,
        roughness: object,
        metallic: object,
    ) -> MaterialData:
        material_name = validate_name(name, name="material name")
        if bpy.data.materials.get(material_name) is not None:
            raise ValueError(f"Material already exists: {material_name}")
        rgba = validate_color(base_color, "base_color", alpha=True)
        roughness_value = finite(roughness, "roughness", minimum=0.0, maximum=1.0)
        metallic_value = finite(metallic, "metallic", minimum=0.0, maximum=1.0)
        material = bpy.data.materials.new(material_name)
        material.use_nodes = True
        principled = material.node_tree.nodes.get("Principled BSDF")
        if principled is None:
            bpy.data.materials.remove(material)
            raise RuntimeError("Blender did not create the expected Principled BSDF node")
        principled.inputs["Base Color"].default_value = rgba
        principled.inputs["Roughness"].default_value = roughness_value
        principled.inputs["Metallic"].default_value = metallic_value
        return MaterialData(
            name=material.name,
            base_color=rgba,
            roughness=roughness_value,
            metallic=metallic_value,
        )

    def assign_material(
        self, *, object_name: str, material_name: str
    ) -> MaterialAssignmentResult:
        obj = _object(object_name)
        material = bpy.data.materials.get(
            validate_name(material_name, name="material name")
        )
        if material is None:
            raise ValueError(f"Material not found: {material_name}")
        if obj.data is None or not hasattr(obj.data, "materials"):
            raise ValueError(f"Object does not support materials: {obj.name}")
        previous = obj.data.materials[0].name if obj.data.materials else None
        # Deterministic Phase 1 policy: exactly one material slot after assignment.
        obj.data.materials.clear()
        obj.data.materials.append(material)
        return MaterialAssignmentResult(
            object_name=obj.name,
            previous_material=previous,
            material_name=material.name,
        )

    def create_light(
        self,
        *,
        name: str,
        light_type: str,
        location: object,
        rotation_degrees: object,
        energy: object,
        color: object,
        size: object | None = None,
    ) -> LightData:
        target_name = _unused_object_name(name)
        kind = str(light_type).upper()
        if kind not in {"POINT", "AREA", "SUN"}:
            raise ValueError(f"Unsupported light_type: {light_type}")
        energy_value = finite(energy, "energy", minimum=0.0)
        rgb = validate_color(color, "color", alpha=False)
        size_value = None
        if kind == "AREA":
            if size is None:
                raise ValueError("size is required for AREA lights")
            size_value = finite(size, "size")
            if size_value <= 0:
                raise ValueError("size must be strictly positive")
        elif size is not None:
            size_value = finite(size, "size")
            if size_value <= 0:
                raise ValueError("size must be strictly positive")
        light = bpy.data.lights.new(f"{target_name}Data", type=kind)
        light.energy = energy_value
        light.color = rgb
        if kind == "AREA":
            light.shape = "SQUARE"
            light.size = size_value
        obj = bpy.data.objects.new(target_name, light)
        bpy.context.scene.collection.objects.link(obj)
        _set_transform(
            obj, location=location, rotation_degrees=rotation_degrees, scale=(1, 1, 1)
        )
        return LightData(
            name=obj.name,
            light_type=kind,
            transform=_transform(obj),
            energy=energy_value,
            color=rgb,
            size=size_value,
        )

    def set_camera(
        self,
        *,
        name: str,
        location: object,
        rotation_degrees: object,
        create_if_missing: bool,
        make_active: bool,
    ) -> CameraData:
        target_name = validate_name(name)
        obj = bpy.data.objects.get(target_name)
        created = False
        if obj is None:
            if not create_if_missing:
                raise ValueError(f"Camera not found: {target_name}")
            camera = bpy.data.cameras.new(f"{target_name}Data")
            obj = bpy.data.objects.new(target_name, camera)
            bpy.context.scene.collection.objects.link(obj)
            created = True
        elif obj.type != "CAMERA":
            raise ValueError(f"Existing object is not a camera: {target_name}")
        _set_transform(
            obj, location=location, rotation_degrees=rotation_degrees, scale=(1, 1, 1)
        )
        if make_active:
            bpy.context.scene.camera = obj
        return CameraData(
            name=obj.name,
            transform=_transform(obj),
            active=bpy.context.scene.camera == obj,
            created=created,
        )

    def add_bevel_modifier(
        self, *, object_name: str, width: object, segments: int,
        limit_method: str, angle_degrees: object, modifier_name: str,
    ) -> ModifierResult:
        obj = _object(object_name)
        if obj.type != "MESH":
            raise ValueError(f"Bevel requires a mesh object: {obj.name}")
        modifier_label = validate_name(modifier_name, name="modifier_name")
        if obj.modifiers.get(modifier_label) is not None:
            raise ValueError(f"Modifier already exists: {modifier_label}")
        width_value = finite(width, "width")
        max_width = float(os.environ.get("BAA_BEVEL_MAX_WIDTH", "1.0"))
        if width_value <= 0 or width_value > max_width:
            raise ValueError(f"width must be > 0 and <= {max_width}")
        max_segments = int(os.environ.get("BAA_BEVEL_MAX_SEGMENTS", "8"))
        if isinstance(segments, bool) or not isinstance(segments, int) \
                or not 1 <= segments <= max_segments:
            raise ValueError(f"segments must be between 1 and {max_segments}")
        if limit_method not in {"ANGLE", "NONE"}:
            raise ValueError("limit_method must be ANGLE or NONE")
        angle = finite(angle_degrees, "angle_degrees", minimum=0, maximum=180)
        modifier = obj.modifiers.new(modifier_label, "BEVEL")
        modifier.width = width_value
        modifier.segments = segments
        modifier.limit_method = limit_method
        modifier.angle_limit = radians(angle)
        return ModifierResult(
            obj.name, modifier.name, "BEVEL", width_value, segments,
            limit_method, angle, False,
        )

    def set_smooth_shading(
        self, *, object_name: str, smooth: bool
    ) -> ShadingResult:
        obj = _object(object_name)
        if obj.type != "MESH" or obj.data is None:
            raise ValueError(f"Smooth shading requires a mesh object: {obj.name}")
        polygons = tuple(obj.data.polygons)
        previous = bool(polygons) and all(poly.use_smooth for poly in polygons)
        for polygon in polygons:
            polygon.use_smooth = smooth
        return ShadingResult(obj.name, previous, smooth, len(polygons))

    def create_collection(
        self, *, name: str, parent_collection: str | None
    ) -> CollectionData:
        collection_name = validate_name(name, name="collection name")
        if bpy.data.collections.get(collection_name) is not None:
            raise ValueError(f"Collection already exists: {collection_name}")
        parent = bpy.context.scene.collection
        parent_name = None
        if parent_collection is not None:
            parent = bpy.data.collections.get(
                validate_name(parent_collection, name="parent_collection")
            )
            if parent is None:
                raise ValueError(f"Parent collection not found: {parent_collection}")
            parent_name = parent.name
        collection = bpy.data.collections.new(collection_name)
        parent.children.link(collection)
        return CollectionData(collection.name, parent_name)

    def move_to_collection(
        self, *, object_name: str, collection_name: str,
        unlink_from_other_collections: bool,
    ) -> CollectionMoveResult:
        obj = _object(object_name)
        collection = bpy.data.collections.get(
            validate_name(collection_name, name="collection_name")
        )
        if collection is None:
            raise ValueError(f"Collection not found: {collection_name}")
        previous = tuple(sorted(item.name for item in obj.users_collection))
        if collection not in obj.users_collection:
            collection.objects.link(obj)
        if unlink_from_other_collections:
            for current in tuple(obj.users_collection):
                if current is not collection:
                    current.objects.unlink(obj)
        if not obj.users_collection:
            collection.objects.link(obj)
            raise RuntimeError("Refused to leave object unlinked")
        return CollectionMoveResult(
            obj.name,
            previous,
            tuple(sorted(item.name for item in obj.users_collection)),
        )

    def aim_camera_at(
        self, *, camera_name: str, target_object_name: str | None,
        target_location: object | None, roll_degrees: object,
    ) -> CameraAimResult:
        camera = _object(camera_name)
        if camera.type != "CAMERA":
            raise ValueError(f"Object is not a camera: {camera.name}")
        if (target_object_name is None) == (target_location is None):
            raise ValueError("Exactly one target mode is required")
        if target_object_name is not None:
            target = tuple(float(v) for v in _object(target_object_name).matrix_world.translation)
        else:
            target = vector3(target_location, "target_location")
        direction = __import__("mathutils").Vector(target) - camera.matrix_world.translation
        if direction.length <= 1e-9:
            raise ValueError("Camera and target cannot occupy the same location")
        roll = finite(roll_degrees, "roll_degrees", minimum=-180, maximum=180)
        previous = tuple(degrees(float(v)) for v in camera.rotation_euler)
        rotation = direction.to_track_quat("-Z", "Y").to_euler()
        rotation.rotate_axis("Z", radians(roll))
        camera.rotation_euler = rotation
        current = tuple(degrees(float(v)) for v in camera.rotation_euler)
        return CameraAimResult(
            camera.name, tuple(float(v) for v in target), previous, current, roll
        )

    def frame_camera_on_objects(
        self, *, camera_name: str, object_names: list[str], margin: object,
        view_direction: object | None,
    ) -> CameraFramingData:
        from bpy_extras.object_utils import world_to_camera_view
        from mathutils import Vector

        camera = _object(camera_name)
        if camera.type != "CAMERA":
            raise ValueError(f"Object is not a camera: {camera.name}")
        if not object_names or len(object_names) != len(set(object_names)):
            raise ValueError("object_names must be non-empty and unique")
        # Tool calls can create and transform several objects immediately
        # before framing. Ensure matrix_world reflects those transforms before
        # deriving bounds; otherwise Blender may expose an identity matrix from
        # the previous dependency-graph evaluation.
        bpy.context.view_layer.update()
        objects = []
        world_boxes = []
        for raw_name in object_names:
            obj = _object(validate_name(raw_name, name="object_name"))
            collection_visible = any(
                not collection.hide_render for collection in obj.users_collection
            )
            if obj.hide_render or not collection_visible:
                raise ValueError(f"Object is hidden from render: {obj.name}")
            objects.append(obj)
            world_boxes.append([
                tuple(float(v) for v in obj.matrix_world @ Vector(corner))
                for corner in obj.bound_box
            ])
        low, high = combined_bounds(world_boxes)
        safe_margin = finite(margin, "margin", minimum=1, maximum=3)
        direction_values = (
            vector3(view_direction, "view_direction")
            if view_direction is not None else (0.0, 1.0, -0.35)
        )
        requested_direction = Vector(direction_values)
        if requested_direction.length <= 1e-9:
            raise ValueError("view_direction cannot be zero")
        requested_direction.normalize()
        previous_location = tuple(float(v) for v in camera.matrix_world.translation)
        previous_rotation = tuple(degrees(float(v)) for v in camera.rotation_euler)
        camera.data.lens = 45.0
        # Fit against the field of view this render actually has, derived from
        # the sensor fit and the output aspect ratio.
        render = bpy.context.scene.render
        aspect = (
            (render.resolution_x * render.pixel_aspect_x)
            / max(1e-6, render.resolution_y * render.pixel_aspect_y)
        )
        horizontal_fov, vertical_fov = rendered_fov(
            float(camera.data.angle), camera.data.sensor_fit, aspect,
        )

        # Fit the objects' own corners rather than the enclosing box's, whose
        # corners are empty space for anything that is not itself a box.
        fitted_points = [corner for box in world_boxes for corner in box]

        def fit_for(direction) -> tuple[tuple[float, float, float], float, float]:
            return fit_distance_for_view(
                low, high, tuple(direction), horizontal_fov, vertical_fov,
                safe_margin, fitted_points,
            )

        center, radius, distance = fit_for(requested_direction)
        target = Vector(center)
        # A mathematically fitted camera may still be blocked by an unrelated
        # pre-existing object.  Evaluate a small deterministic set of safe
        # viewpoints against Blender's actual scene and prefer the one whose
        # center rays reach the requested objects.  This never hides, deletes,
        # or otherwise alters the potential occluders.
        raw_candidates = (
            requested_direction,
            Vector((-requested_direction.x, requested_direction.y,
                    requested_direction.z)),
            Vector((0.0, requested_direction.y, requested_direction.z)),
            Vector((.72, requested_direction.y, requested_direction.z)),
            Vector((-.72, requested_direction.y, requested_direction.z)),
            Vector((requested_direction.x, -requested_direction.y,
                    requested_direction.z)),
        )
        candidates = []
        for candidate in raw_candidates:
            if candidate.length <= 1e-9:
                continue
            candidate.normalize()
            if not any((candidate-existing).length < 1e-6
                       for existing in candidates):
                candidates.append(candidate)
        scene = bpy.context.scene
        depsgraph = bpy.context.evaluated_depsgraph_get()
        best = None
        target_set = set(objects)
        potential_occluders = [
            obj for obj in scene.objects
            if obj not in target_set and obj.type == "MESH"
            and not obj.hide_render
            and all(float(value) > .2 for value in obj.dimensions)
            and max(float(value) for value in obj.dimensions) < 4.0
        ]

        def projected_rect(obj):
            points = [
                world_to_camera_view(
                    scene, camera, obj.matrix_world @ Vector(corner)
                )
                for corner in obj.bound_box
            ]
            points = [point for point in points if point.z > 0]
            if not points:
                return None
            return (
                max(0.0, min(point.x for point in points)),
                min(1.0, max(point.x for point in points)),
                max(0.0, min(point.y for point in points)),
                min(1.0, max(point.y for point in points)),
            )

        for index, candidate in enumerate(candidates):
            # Each viewpoint sees a different projected extent, so each has
            # its own aim point and fitted distance.
            candidate_center, _, candidate_distance = fit_for(candidate)
            candidate_target = Vector(candidate_center)
            location = candidate_target - candidate * candidate_distance
            camera.location = location
            camera.rotation_euler = candidate.to_track_quat("-Z", "Y").to_euler()
            bpy.context.view_layer.update()
            reached = 0
            for obj in objects:
                object_target = obj.matrix_world.translation
                ray = object_target - location
                ray_distance = ray.length
                if ray_distance <= 1e-9:
                    continue
                hit, _, _, _, hit_object, _ = scene.ray_cast(
                    depsgraph, location, ray.normalized(),
                    distance=ray_distance + 0.01,
                )
                if not hit or hit_object == obj:
                    reached += 1
            target_rects = [projected_rect(obj) for obj in objects]
            target_rects = [rect for rect in target_rects if rect is not None]
            blocking_overlap = 0.0
            if target_rects:
                target_union = (
                    min(rect[0] for rect in target_rects),
                    max(rect[1] for rect in target_rects),
                    min(rect[2] for rect in target_rects),
                    max(rect[3] for rect in target_rects),
                )
                target_depth = (target-location).length
                for obj in potential_occluders:
                    object_depth = (
                        obj.matrix_world.translation-location
                    ).dot(candidate)
                    if object_depth >= target_depth:
                        continue
                    rect = projected_rect(obj)
                    if rect is None:
                        continue
                    blocking_overlap += max(
                        0.0, min(target_union[1], rect[1])
                        - max(target_union[0], rect[0])
                    ) * max(
                        0.0, min(target_union[3], rect[3])
                        - max(target_union[2], rect[2])
                    )
            # Stable tie-break: retain the earlier, planner-preferred view.
            score = (reached, -blocking_overlap, -index)
            if best is None or score > best[0]:
                best = (
                    score, candidate.copy(), candidate_distance,
                    candidate_target.copy(),
                )
        direction = best[1]
        distance = best[2]
        target = best[3]
        camera.location = target - direction * distance
        camera.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        camera.data.clip_start = max(0.05, distance - radius * 2.0)
        camera.data.clip_end = max(100.0, distance + radius * 3.0)
        bpy.context.view_layer.update()
        visible = []
        for obj, box in zip(objects, world_boxes):
            projected = [world_to_camera_view(scene, camera, Vector(corner))
                         for corner in box]
            in_front = [point for point in projected if point.z > 0]
            if in_front and min(point.x for point in in_front) <= 1 \
                    and max(point.x for point in in_front) >= 0 \
                    and min(point.y for point in in_front) <= 1 \
                    and max(point.y for point in in_front) >= 0:
                visible.append(obj.name)
        return CameraFramingData(
            camera.name, tuple(obj.name for obj in objects), low, high, center,
            previous_location, previous_rotation,
            tuple(float(v) for v in camera.location),
            tuple(degrees(float(v)) for v in camera.rotation_euler),
            tuple(float(v) for v in direction), distance, safe_margin,
            float(camera.data.lens), float(camera.data.clip_start),
            float(camera.data.clip_end), tuple(visible),
        )

    @staticmethod
    def _render_settings() -> RenderSettingsData:
        scene = bpy.context.scene
        samples = 1
        if hasattr(scene, "eevee"):
            samples = int(getattr(scene.eevee, "taa_samples", 1))
        elif hasattr(scene.render, "engine"):
            samples = int(getattr(scene.render, "preview_pixel_size", 1))
        return RenderSettingsData(
            (
                "BLENDER_EEVEE_NEXT"
                if scene.render.engine == "BLENDER_EEVEE"
                else scene.render.engine
            ),
            scene.render.resolution_x,
            scene.render.resolution_y,
            scene.render.resolution_percentage,
            samples,
            scene.render.film_transparent,
            scene.render.image_settings.file_format,
        )

    def configure_render(
        self, *, engine: str, resolution_x: int, resolution_y: int,
        resolution_percentage: int, samples: int,
        transparent_background: bool, file_format: str,
    ) -> RenderConfigurationResult:
        if engine != "BLENDER_EEVEE_NEXT":
            raise ValueError("Only BLENDER_EEVEE_NEXT is supported")
        max_x = int(os.environ.get("BAA_RENDER_MAX_WIDTH", "2048"))
        max_y = int(os.environ.get("BAA_RENDER_MAX_HEIGHT", "2048"))
        max_samples = int(os.environ.get("BAA_RENDER_MAX_SAMPLES", "128"))
        for value, label, low, high in (
            (resolution_x, "resolution_x", 64, max_x),
            (resolution_y, "resolution_y", 64, max_y),
            (resolution_percentage, "resolution_percentage", 1, 100),
            (samples, "samples", 1, max_samples),
        ):
            if isinstance(value, bool) or not isinstance(value, int) \
                    or not low <= value <= high:
                raise ValueError(f"{label} must be an integer in {low}..{high}")
        if file_format != "PNG":
            raise ValueError("Only PNG previews are supported")
        scene = bpy.context.scene
        previous = self._render_settings()
        engine_items = {
            item.identifier
            for item in scene.render.bl_rna.properties["engine"].enum_items
        }
        blender_engine = (
            "BLENDER_EEVEE_NEXT"
            if "BLENDER_EEVEE_NEXT" in engine_items
            else "BLENDER_EEVEE"
        )
        scene.render.engine = blender_engine
        scene.render.resolution_x = resolution_x
        scene.render.resolution_y = resolution_y
        scene.render.resolution_percentage = resolution_percentage
        scene.render.film_transparent = transparent_background
        scene.render.image_settings.file_format = "PNG"
        if hasattr(scene, "eevee") and hasattr(scene.eevee, "taa_samples"):
            scene.eevee.taa_samples = samples
        elif hasattr(scene.render, "preview_pixel_size"):
            # Blender 5 has no exposed Eevee TAA count; preserve requested
            # samples in a namespaced scene property for typed reporting.
            scene["baa_preview_samples"] = samples
        current = RenderSettingsData(
            engine, resolution_x, resolution_y, resolution_percentage,
            samples, transparent_background, "PNG",
        )
        return RenderConfigurationResult(previous, current)

    @staticmethod
    def _preview_directory() -> Path:
        project_root = Path(__file__).resolve().parents[1]
        configured = Path(os.environ.get(
            "BAA_PREVIEW_OUTPUT_DIR", "artifacts/previews"
        ))
        if configured.is_absolute():
            raise ValueError("BAA_PREVIEW_OUTPUT_DIR must be project-relative")
        resolved = (project_root / configured).resolve()
        try:
            resolved.relative_to(project_root.resolve())
        except ValueError as exc:
            raise ValueError("Preview directory escapes the project") from exc
        return resolved

    def render_preview(
        self, *, output_name: str, overwrite: bool, diagnostic_mode: bool
    ) -> RenderPreviewResult:
        if not isinstance(output_name, str) or not __import__("re").fullmatch(
            r"[A-Za-z][A-Za-z0-9_-]{0,63}", output_name
        ):
            raise ValueError("output_name must be a safe filename stem")
        scene = bpy.context.scene
        if scene.camera is None or scene.camera.type != "CAMERA":
            raise ValueError("An active scene camera is required")
        directory = self._preview_directory()
        directory.mkdir(parents=True, exist_ok=True)
        output = (directory / f"{output_name}.png").resolve()
        output.relative_to(directory)
        if output.exists() and not overwrite:
            raise FileExistsError(f"Preview already exists: {output.name}")
        prior_path = scene.render.filepath
        diagnostic_object = None
        diagnostic_data = None
        world = scene.world
        prior_world_color = tuple(world.color) if world is not None else None
        timeout = float(os.environ.get("BAA_RENDER_TIMEOUT", "120"))
        started = time.monotonic()
        try:
            if output.exists():
                output.unlink()
            if diagnostic_mode:
                if world is not None:
                    world.color = (0.12, 0.12, 0.12)
                diagnostic_data = bpy.data.lights.new(
                    "BAA_DiagnosticKey", type="POINT"
                )
                diagnostic_data.energy = 1500
                diagnostic_object = bpy.data.objects.new(
                    "BAA_DiagnosticKey", diagnostic_data
                )
                scene.collection.objects.link(diagnostic_object)
                diagnostic_object.location = scene.camera.location
            scene.render.filepath = str(output)
            bpy.ops.render.render(write_still=True, animation=False)
            duration = time.monotonic() - started
            if duration > timeout:
                raise TimeoutError(f"Render exceeded {timeout} seconds")
            if not output.is_file() or output.stat().st_size <= 32:
                raise RuntimeError("Render did not produce a non-empty PNG")
            with output.open("rb") as handle:
                header = handle.read(24)
            if header[:8] != b"\x89PNG\r\n\x1a\n":
                raise RuntimeError("Render output has an invalid PNG header")
            width, height = struct.unpack(">II", header[16:24])
            expected = (
                scene.render.resolution_x * scene.render.resolution_percentage // 100,
                scene.render.resolution_y * scene.render.resolution_percentage // 100,
            )
            if (width, height) != expected:
                raise RuntimeError(
                    f"PNG dimensions {(width, height)} do not match {expected}"
                )
            image = bpy.data.images.load(str(output), check_existing=False)
            try:
                stats = analyze_rgba_pixels(
                    image.pixels[:], int(image.size[0]), int(image.size[1])
                )
            finally:
                bpy.data.images.remove(image)
            if not stats.content_valid:
                raise RuntimeError(
                    "Render contains no meaningful visual content "
                    f"(luminance_stddev={stats.luminance_stddev:.6f}, "
                    f"changed_pixels={stats.changed_pixel_percentage:.3f}%)"
                )
            return RenderPreviewResult(
                True, str(output), (width, height),
                (
                    "BLENDER_EEVEE_NEXT"
                    if scene.render.engine == "BLENDER_EEVEE"
                    else scene.render.engine
                ),
                duration, output.stat().st_size, stats,
            )
        except Exception:
            # This call removed any prior approved output before rendering, so
            # any file now present was created by this failed render attempt.
            if output.exists():
                output.unlink()
            raise
        finally:
            scene.render.filepath = prior_path
            if diagnostic_object is not None:
                bpy.data.objects.remove(diagnostic_object, do_unlink=True)
            if diagnostic_data is not None and diagnostic_data.name in bpy.data.lights:
                bpy.data.lights.remove(diagnostic_data)
            if world is not None and prior_world_color is not None:
                world.color = prior_world_color

    @staticmethod
    def _export_directory() -> Path:
        project_root = Path(__file__).resolve().parents[1]
        configured = Path(os.environ.get(
            "BAA_MODEL_EXPORT_DIR", "artifacts/exports"
        ))
        if configured.is_absolute():
            raise ValueError("BAA_MODEL_EXPORT_DIR must be project-relative")
        resolved = (project_root / configured).resolve()
        resolved.relative_to(project_root.resolve())
        return resolved

    def export_glb(
        self, *, output_name: str, plan_id: str, object_names: list[str],
        include_materials: bool, include_cameras: bool, include_lights: bool,
        apply_transforms: bool, include_animations: bool = False,
        animation_name: str = "",
    ) -> GLBExportResult:
        import re
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,63}", output_name):
            raise ValueError("output_name must be a safe filename stem")
        owner = validate_name(plan_id, name="plan_id")
        prefix = "".join(part.title() for part in owner.split("-")) + "_"
        if include_cameras or include_lights:
            raise ValueError("Cameras and lights cannot be exported")
        objects = []
        for name in object_names:
            obj = _object(name)
            if not obj.name.startswith(prefix):
                raise ValueError(f"Object is not owned by plan {owner}: {obj.name}")
            if obj.type != "MESH" or obj.hide_render:
                raise ValueError(f"Object is not an exportable visible mesh: {obj.name}")
            explicit = obj.get("baa_plan_id")
            if explicit is not None and explicit != owner:
                raise ValueError(f"Object ownership mismatch: {obj.name}")
            objects.append(obj)
        directory = self._export_directory()
        directory.mkdir(parents=True, exist_ok=True)
        output = (directory / f"{output_name}.glb").resolve()
        output.relative_to(directory)
        low = [float("inf")]*3; high = [float("-inf")]*3
        for obj in objects:
            for corner in obj.bound_box:
                world = obj.matrix_world @ __import__("mathutils").Vector(corner)
                for index in range(3):
                    low[index] = min(low[index], float(world[index]))
                    high[index] = max(high[index], float(world[index]))
        bounds = ModelBounds(
            tuple(low), tuple(high),
            tuple(high[index]-low[index] for index in range(3)),
        )
        with _selection_guard():
            for selected in tuple(bpy.context.selected_objects):
                selected.select_set(False)
            for obj in objects: obj.select_set(True)
            bpy.context.view_layer.objects.active = objects[0]
            if output.exists(): output.unlink()
            kwargs = {
                "filepath": str(output), "export_format": "GLB",
                "use_selection": True, "export_cameras": False,
                "export_lights": False,
                # Object transform tracks become glTF node TRS animation,
                # which is exactly what the semantic motion produced and what
                # a browser can play without a rig.
                "export_animations": bool(include_animations),
                "export_materials": (
                    "EXPORT" if include_materials else "NONE"
                ),
                "export_apply": bool(apply_transforms),
            }
            if include_animations:
                # One clip for the whole scene timeline rather than one per
                # object action, which would emit hundreds of tracks.
                kwargs["export_animation_mode"] = "SCENE"
                kwargs["export_frame_range"] = True
                # Applying modifiers bakes the pose and drops the animation.
                kwargs["export_apply"] = False
            try:
                bpy.ops.export_scene.gltf(**kwargs)
            except TypeError:
                for key in ("export_animation_mode", "export_frame_range",
                            "export_apply"):
                    kwargs.pop(key, None)
                bpy.ops.export_scene.gltf(**kwargs)
            if include_animations and animation_name:
                from blender_addon.glb_animation import rename_animations

                rename_animations(output, animation_name)
        validation = validate_glb(output, bounds)
        if not validation.valid or validation.metadata is None:
            output.unlink(missing_ok=True)
            raise RuntimeError("GLB validation failed: " + "; ".join(validation.errors))
        metadata = replace(
            validation.metadata, blender_version=bpy.app.version_string
        )
        return GLBExportResult(
            str(output), tuple(obj.name for obj in objects),
            bool(include_materials), bool(apply_transforms),
            metadata,
        )

    def isolate_revision_render(
        self, *, plan_id, job_id, revision_id, always_visible_object_names,
        hide_unowned_objects,
    ):
        """Restrict rendering to one owned revision without deleting anything.

        Owned objects from other revisions are hidden from render; the
        current revision's owned objects are shown. Unowned objects (factory
        content, generation lights and cameras, shared environment) are only
        hidden when explicitly requested, and never when named in the
        allowlist. Only ``hide_render`` changes, which the design transaction
        snapshots and restores on rollback.
        """
        from core.geometry_models import RenderIsolationResult

        owner = validate_name(plan_id, name="plan_id")
        revision = validate_name(revision_id, name="revision_id")
        validate_name(job_id, name="job_id")
        allowlist = {
            validate_name(value, name="always_visible_object_names")
            for value in always_visible_object_names
        }
        visible = hidden = always = hidden_unowned = untouched = 0
        for obj in bpy.data.objects:
            if obj.get("baa_owned"):
                if obj.get("baa_revision_id") == revision \
                        and obj.get("baa_plan_id") == owner:
                    obj.hide_render = False
                    visible += 1
                else:
                    obj.hide_render = True
                    hidden += 1
                continue
            if obj.name in allowlist:
                obj.hide_render = False
                always += 1
            elif hide_unowned_objects:
                obj.hide_render = True
                hidden_unowned += 1
            else:
                untouched += 1
        return RenderIsolationResult(
            revision, visible, hidden, always, hidden_unowned, untouched
        )

    @staticmethod
    def _animation_target(name, plan_id, revision_id):
        obj = _object(name)
        if not obj.get("baa_owned") or obj.get("baa_plan_id") != plan_id \
                or obj.get("baa_revision_id") != revision_id or obj.type != "MESH":
            raise ValueError(f"Animation target is not owned by this revision: {name}")
        return obj

    @staticmethod
    def _owned_action(obj, plan_id, job_id, revision_id, preset):
        action = obj.animation_data.action if obj.animation_data else None
        if action is None: raise RuntimeError(f"No action created for {obj.name}")
        for key, value in {
            "owned": True, "plan_id": plan_id, "job_id": job_id,
            "revision_id": revision_id, "animation_preset": preset,
            "target_component_id": obj.get("baa_component_id", "camera"),
        }.items(): action[f"baa_{key}"] = value
        return action

    def create_turntable_animation(
        self, *, plan_id, job_id, revision_id, object_names, pivot,
        clockwise, angle_degrees, frame_start, frame_end, fps, interpolation,
    ):
        from math import cos, sin
        from mathutils import Vector
        from core.animation_models import AnimationCreationResult
        center=Vector(vector3(pivot,"pivot")); scene=bpy.context.scene
        scene.frame_start,scene.frame_end,scene.render.fps=frame_start,frame_end,fps
        actions=[]; keyframes=0; sign=-1 if clockwise else 1
        for name in object_names:
            obj=self._animation_target(name,plan_id,revision_id)
            location=obj.location.copy(); rotation=obj.rotation_euler.copy()
            offset=location-center
            for frame,fraction in ((frame_start,0),((frame_start+frame_end)//2,.5),(frame_end,1)):
                angle=radians(angle_degrees*sign*fraction)
                obj.location=center+Vector((offset.x*cos(angle)-offset.y*sin(angle),
                    offset.x*sin(angle)+offset.y*cos(angle),offset.z))
                obj.rotation_euler=rotation; obj.rotation_euler.z+=angle
                obj.keyframe_insert("location",frame=frame)
                obj.keyframe_insert("rotation_euler",frame=frame); keyframes+=6
            actions.append(self._owned_action(
                obj,plan_id,job_id,revision_id,"turntable_360").name)
        scene.frame_set(frame_start)
        return AnimationCreationResult("turntable_360",frame_start,frame_end,fps,
            tuple(object_names),tuple(actions),keyframes,True)

    def _camera_orbit(self, *, preset, plan_id, job_id, revision_id,
                      camera_name, object_names, azimuth_start, azimuth_end,
                      elevation, radius, frame_start, frame_end, fps,
                      interpolation):
        from math import cos, sin
        from mathutils import Vector
        from core.camera_framing import combined_bounds
        from core.animation_models import AnimationCreationResult
        objects=[self._animation_target(n,plan_id,revision_id) for n in object_names]
        camera=_object(camera_name)
        if camera.type!="CAMERA" or bpy.context.scene.camera is not camera:
            raise ValueError("camera must be the active scene camera")
        # combined_bounds takes world-space corner groups, not objects.
        low,high=combined_bounds([
            [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
            for obj in objects
        ])
        center=Vector(tuple((low[i]+high[i])/2 for i in range(3)))
        extent=max(high[i]-low[i] for i in range(3))
        distance=finite(radius,"radius",minimum=.1,maximum=100) if radius is not None else max(extent*2.8,2)
        scene=bpy.context.scene
        scene.frame_start,scene.frame_end,scene.render.fps=frame_start,frame_end,fps
        for frame,fraction in ((frame_start,0),((frame_start+frame_end)//2,.5),(frame_end,1)):
            az=radians(azimuth_start+(azimuth_end-azimuth_start)*fraction)
            el=radians(elevation)
            camera.location=center+Vector((distance*cos(el)*cos(az),
                distance*cos(el)*sin(az),distance*sin(el)))
            camera.rotation_euler=(center-camera.location).to_track_quat("-Z","Y").to_euler()
            camera.keyframe_insert("location",frame=frame)
            camera.keyframe_insert("rotation_euler",frame=frame)
        action=self._owned_action(camera,plan_id,job_id,revision_id,preset)
        scene.frame_set(frame_start)
        return AnimationCreationResult(preset,frame_start,frame_end,fps,
            tuple(object_names),(action.name,),18,
            abs(azimuth_end-azimuth_start)>=359)

    def create_camera_orbit_animation(self, **kwargs):
        return self._camera_orbit(preset="camera_orbit",**kwargs)

    def create_product_reveal_animation(self, **kwargs):
        return self._camera_orbit(preset="product_reveal",**kwargs)

    def create_creature_idle_animation(
        self, *, plan_id, job_id, revision_id, torso_names, head_names,
        tail_names, vertical_amplitude, head_degrees, tail_degrees,
        jaw_degrees, frame_start, frame_end, fps, interpolation,
    ):
        from core.animation_models import AnimationCreationResult
        scene=bpy.context.scene
        scene.frame_start,scene.frame_end,scene.render.fps=frame_start,frame_end,fps
        groups=((torso_names,"location",vertical_amplitude),
                (head_names,"rotation_euler",radians(head_degrees)),
                (tail_names,"rotation_euler",radians(tail_degrees)))
        actions=[]; targets=[]; keyframes=0; middle=(frame_start+frame_end)//2
        for names,channel,amount in groups:
            for name in names:
                obj=self._animation_target(name,plan_id,revision_id)
                base_location=obj.location.copy(); base_rotation=obj.rotation_euler.copy()
                for frame,peak in ((frame_start,0),(middle,1),(frame_end,0)):
                    obj.location=base_location.copy(); obj.rotation_euler=base_rotation.copy()
                    if channel=="location": obj.location.z+=amount*peak
                    else:
                        obj.rotation_euler.y+=amount*peak
                        if obj.get("baa_component_id")=="jaw":
                            obj.rotation_euler.y+=radians(jaw_degrees)*peak
                    obj.keyframe_insert(channel,frame=frame); keyframes+=3
                actions.append(self._owned_action(
                    obj,plan_id,job_id,revision_id,"creature_idle").name)
                targets.append(name)
        scene.frame_set(frame_start)
        return AnimationCreationResult("creature_idle",frame_start,frame_end,fps,
            tuple(targets),tuple(actions),keyframes,True)

    def apply_semantic_motion(
        self, *, plan_id, job_id, revision_id, clip_id, tracks,
        frame_start, frame_end, fps, interpolation,
    ):
        """Key baked semantic motion onto owned objects.

        The motion engine has already validated the clip against joint limits,
        contact and continuity; this writes the resulting numbers. Only
        ``location`` and ``rotation_euler`` are ever touched -- the channel set
        is fixed here, so no caller can name a data path, F-curve, driver or
        constraint.
        """
        from core.animation_models import AnimationCreationResult

        scene = bpy.context.scene
        scene.frame_start, scene.frame_end = frame_start, frame_end
        scene.render.fps = fps
        # Interpolation is chosen from the allowlisted pair and applied as the
        # default for the keys inserted below. Setting it here rather than
        # editing curves afterwards keeps this free of F-curve manipulation
        # and works across Blender's action API versions.
        mode = "LINEAR" if interpolation == "linear" else "BEZIER"
        preferences = bpy.context.preferences.edit
        previous_mode = preferences.keyframe_new_interpolation_type
        preferences.keyframe_new_interpolation_type = mode
        actions, targets, keyframes = [], [], 0
        try:
            for track in tracks:
                name = track["object_name"]
                obj = self._animation_target(name, plan_id, revision_id)
                for frame, location, rotation in zip(
                    track["frames"], track["locations"],
                    track["rotations_degrees"],
                ):
                    obj.location = tuple(float(v) for v in location)
                    obj.rotation_euler = tuple(
                        radians(float(v)) for v in rotation
                    )
                    obj.keyframe_insert("location", frame=frame)
                    obj.keyframe_insert("rotation_euler", frame=frame)
                    keyframes += 6
                action = self._owned_action(
                    obj, plan_id, job_id, revision_id,
                    f"semantic_{clip_id}"[:63],
                )
                actions.append(action.name)
                targets.append(name)
        finally:
            preferences.keyframe_new_interpolation_type = previous_mode
        scene.frame_set(frame_start)
        return AnimationCreationResult(
            f"semantic_{clip_id}"[:63], frame_start, frame_end, fps,
            tuple(targets), tuple(actions), keyframes, False,
        )

    def render_video(self, *, output_name, container, width, height, quality,
                     overwrite):
        from hashlib import sha256
        import shutil
        import subprocess
        from core.animation_models import VideoRenderResult
        safe=validate_name(output_name,name="output_name").replace(" ","_")
        root=Path(os.environ.get("BAA_VIDEO_OUTPUT_DIR","artifacts/videos")).resolve()
        root.mkdir(parents=True,exist_ok=True)
        target=(root/f"{safe}.mp4").resolve()
        thumbnail=(root/f"{safe}-thumbnail.png").resolve()
        if root not in target.parents or root not in thumbnail.parents:
            raise ValueError("Video output escapes controlled directory")
        if target.exists() and not overwrite: raise ValueError("Video already exists")
        target.unlink(missing_ok=True)
        scene=bpy.context.scene
        if scene.camera is None: raise ValueError("Video render requires active camera")
        scene.render.resolution_x,scene.render.resolution_y=width,height
        scene.render.resolution_percentage=100
        ffmpeg=shutil.which("ffmpeg")
        if not ffmpeg:
            raise RuntimeError(
                "Blender FFmpeg output is unavailable and trusted ffmpeg was not found"
            )
        frames_dir=(root/f".{safe}-frames").resolve()
        if root not in frames_dir.parents:
            raise ValueError("Frame output escapes controlled directory")
        if frames_dir.exists(): shutil.rmtree(frames_dir)
        frames_dir.mkdir()
        scene.render.image_settings.file_format="PNG"
        scene.render.filepath=str(frames_dir/"frame_")
        try:
            bpy.ops.render.render(animation=True)
            pattern=str(frames_dir/"frame_%04d.png")
            crf={"draft":"28","medium":"23","high":"18"}[quality]
            completed=subprocess.run([
                ffmpeg,"-hide_banner","-loglevel","error","-y",
                "-framerate",str(scene.render.fps),"-start_number",
                str(scene.frame_start),"-i",pattern,"-c:v","libx264",
                "-crf",crf,"-pix_fmt","yuv420p","-an",
                "-movflags","+faststart",str(target),
            ],capture_output=True,text=True,timeout=900,check=False)
            if completed.returncode:
                raise RuntimeError(
                    f"Controlled ffmpeg encoding failed: {completed.stderr[-500:]}"
                )
            middle=(scene.frame_start+scene.frame_end)//2
            source=frames_dir/f"frame_{middle:04d}.png"
            if not source.is_file(): raise RuntimeError("Video thumbnail frame missing")
            shutil.copy2(source,thumbnail)
        except Exception:
            target.unlink(missing_ok=True); thumbnail.unlink(missing_ok=True); raise
        finally:
            if frames_dir.exists() and root in frames_dir.parents:
                shutil.rmtree(frames_dir)
        if not target.is_file() or target.stat().st_size<1024 or b"ftyp" not in target.read_bytes()[:32]:
            target.unlink(missing_ok=True); raise RuntimeError("Invalid MP4 output")
        frames=scene.frame_end-scene.frame_start+1; data=target.read_bytes()
        return VideoRenderResult(True,str(target),str(thumbnail),width,height,
            scene.render.fps,frames,frames/scene.render.fps,len(data),
            sha256(data).hexdigest(),"video/mp4","H.264","MP4",True)

    def capture_rollback_state(self) -> "_RollbackState":
        """Capture exact identities and mutable Phase 1 state (internal only)."""
        return _RollbackState(
            objects={
                obj: (
                    obj.name,
                    _transform(obj),
                    tuple(obj.data.materials) if obj.data is not None
                    and hasattr(obj.data, "materials") else (),
                )
                for obj in bpy.data.objects
            },
            materials=set(bpy.data.materials),
            active_camera=bpy.context.scene.camera,
            collections=set(bpy.data.collections),
            object_collections={
                obj: tuple(obj.users_collection) for obj in bpy.data.objects
            },
            modifiers={
                obj: set(obj.modifiers) for obj in bpy.data.objects
            },
            smooth={
                obj: tuple(poly.use_smooth for poly in obj.data.polygons)
                for obj in bpy.data.objects
                if obj.type == "MESH" and obj.data is not None
            },
            render_settings=self._render_settings(),
            timeline_settings=(
                bpy.context.scene.frame_start,
                bpy.context.scene.frame_end,
                bpy.context.scene.frame_current,
                bpy.context.scene.render.fps,
                bpy.context.scene.render.fps_base,
            ),
            actions=set(bpy.data.actions),
            animation_actions={
                obj: obj.animation_data.action if obj.animation_data else None
                for obj in bpy.data.objects
            },
            render_visibility={
                obj: bool(obj.hide_render) for obj in bpy.data.objects
            },
        )

    def rollback_to(self, state: "_RollbackState") -> bool:
        """Compensate only data created/changed since an internal snapshot."""
        for obj in tuple(bpy.data.objects):
            if obj not in state.objects:
                bpy.data.objects.remove(obj, do_unlink=True)
        for material in tuple(bpy.data.materials):
            if material not in state.materials:
                bpy.data.materials.remove(material, do_unlink=True)
        for obj, original_modifiers in state.modifiers.items():
            for modifier in tuple(obj.modifiers):
                if modifier not in original_modifiers:
                    obj.modifiers.remove(modifier)
        for action in tuple(bpy.data.actions):
            if action not in state.actions:
                bpy.data.actions.remove(action)
        for obj, action in state.animation_actions.items():
            if obj.name not in bpy.data.objects:
                continue
            if action is None:
                obj.animation_data_clear()
            else:
                if obj.animation_data is None:
                    obj.animation_data_create()
                obj.animation_data.action = action
        for obj, hidden in state.render_visibility.items():
            if obj.name in bpy.data.objects:
                obj.hide_render = hidden
        for obj, (name, transform, materials) in state.objects.items():
            if obj.name not in bpy.data.objects:
                return False
            obj.name = name
            _set_transform(
                obj,
                location=transform.location,
                rotation_degrees=transform.rotation_degrees,
                scale=transform.scale,
            )
            if obj.data is not None and hasattr(obj.data, "materials"):
                obj.data.materials.clear()
                for material in materials:
                    if material.name in bpy.data.materials:
                        obj.data.materials.append(material)
            if obj in state.smooth:
                for polygon, smooth in zip(obj.data.polygons, state.smooth[obj]):
                    polygon.use_smooth = smooth
            desired_collections = state.object_collections[obj]
            for collection in tuple(obj.users_collection):
                if collection not in desired_collections:
                    collection.objects.unlink(obj)
            for collection in desired_collections:
                if collection not in obj.users_collection:
                    collection.objects.link(obj)
        for collection in tuple(bpy.data.collections):
            if collection not in state.collections:
                bpy.data.collections.remove(collection)
        bpy.context.scene.camera = (
            state.active_camera
            if state.active_camera is not None
            and state.active_camera.name in bpy.data.objects
            else None
        )
        render = state.render_settings
        scene = bpy.context.scene
        restore_engine = render.engine
        if restore_engine == "BLENDER_EEVEE_NEXT":
            engine_items = {
                item.identifier
                for item in scene.render.bl_rna.properties["engine"].enum_items
            }
            if "BLENDER_EEVEE_NEXT" not in engine_items:
                restore_engine = "BLENDER_EEVEE"
        scene.render.engine = restore_engine
        scene.render.resolution_x = render.resolution_x
        scene.render.resolution_y = render.resolution_y
        scene.render.resolution_percentage = render.resolution_percentage
        scene.render.film_transparent = render.transparent_background
        scene.render.image_settings.file_format = render.file_format
        (
            scene.frame_start,
            scene.frame_end,
            current_frame,
            scene.render.fps,
            scene.render.fps_base,
        ) = state.timeline_settings
        scene.frame_set(current_frame)
        return self.capture_rollback_state().equivalent(state)


@dataclass
class _RollbackState:
    objects: dict[object, tuple[str, TransformData, tuple[object, ...]]]
    materials: set[object]
    active_camera: object | None
    collections: set[object]
    object_collections: dict[object, tuple[object, ...]]
    modifiers: dict[object, set[object]]
    smooth: dict[object, tuple[bool, ...]]
    render_settings: RenderSettingsData
    timeline_settings: tuple[int, int, int, int, float]
    actions: set[object]
    animation_actions: dict[object, object | None]
    render_visibility: dict[object, bool]

    def equivalent(self, other: "_RollbackState") -> bool:
        if set(self.objects) != set(other.objects):
            return False
        if self.materials != other.materials:
            return False
        if self.active_camera is not other.active_camera:
            return False
        if self.collections != other.collections:
            return False
        if self.object_collections != other.object_collections:
            return False
        if self.modifiers != other.modifiers or self.smooth != other.smooth:
            return False
        if self.actions != other.actions \
                or self.animation_actions != other.animation_actions:
            return False
        if self.render_settings != other.render_settings:
            return False
        if self.timeline_settings != other.timeline_settings:
            return False
        for obj, value in self.objects.items():
            if value != other.objects[obj]:
                return False
        return True
