from __future__ import annotations

import asyncio
from dataclasses import asdict
from typing import Callable, Protocol

from core.bridge.socket_bridge import SocketBridge
from core.config import RuntimeConfig
from core.serialization import to_json_compatible
from design_runtime.executor import DesignExecutor
from design_runtime.planning import validate_design_plan
from generation_engine import (
    GenerationDomain, build_default_generator_registry,
    build_generation_quality_report, measure_silhouette,
    parse_generation_intent, resolve_generation_target, with_generated_names,
)
from mcp_client.client import MCPClient
from ollama_adapter.client import OllamaAdapter
from geometry_engine import build_geometry_specification, compile_geometry_plan
from geometry_engine.compiler import refinement_from_quality
from geometry_engine.models import GeometryQualityReport
from geometry_engine.topology import aggregate_topology
from animation_engine import (
    build_animation_specification, compile_animation_plan,
)

from .models import (
    GenerationJob, WorkerCapability, WorkerJobOutput, WorkerReference,
)


def _remap_targets(names, blueprint, refined_names, limit=60):
    """Map blueprint object names onto the refined objects that replaced them.

    Refined objects are named ``<Prefix>_<FeatureId>_<token>`` where the
    feature id starts with the component id, so a component's refined parts
    are found by matching that stem.
    """
    components = []
    for name in names:
        for node in blueprint.component_graph.nodes:
            if node.generated_object_names[0] == name:
                components.append(node.component_id)
                break
    resolved = []
    for component in components:
        stem = "".join(part.title() for part in component.split("_"))
        for refined in refined_names:
            if f"_{stem}Primary_" in refined and refined not in resolved:
                resolved.append(refined)
    if not resolved:
        resolved = [
            refined for refined in refined_names if "Primary_" in refined
        ]
    return resolved[:limit] or list(refined_names[:limit])


class CancellationToken:
    def __init__(self): self.cancelled = False; self.reason = ""
    def cancel(self, reason=""): self.cancelled, self.reason = True, reason
    def check(self):
        if self.cancelled:
            raise asyncio.CancelledError(self.reason or "Job cancelled")


class IBlenderWorker(Protocol):
    worker_id: str
    current_job_id: str | None
    async def start_job(
        self, job: GenerationJob, cancellation: CancellationToken
    ) -> WorkerJobOutput: ...
    async def cancel_job(self, job_id: str) -> bool: ...
    async def health(self) -> WorkerReference: ...


class LocalBlenderWorker:
    """Adapter over the accepted Ollama -> MCP -> Blender generation runtime."""
    worker_id = "local_blender_worker"

    def __init__(self, config: RuntimeConfig | None = None):
        self.config = config or RuntimeConfig.from_env()
        self.current_job_id = None
        self._token: CancellationToken | None = None
        self.progress_callback: Callable[[str, dict], None] | None = None

    def _progress(self, message: str, metadata: dict | None = None) -> None:
        if self.progress_callback is not None:
            self.progress_callback(message, metadata or {})

    async def health(self):
        try:
            bridge = SocketBridge(
                self.config.blender_host, self.config.blender_port,
                self.config.blender_timeout,
            )
            bridge.connect()
            status = "available" if bridge.is_connected() else "unavailable"
        except Exception:
            status = "unavailable"
        return WorkerReference(self.worker_id, status, WorkerCapability(
            "runtime-reported", (), tuple(
                item.strip() for item in
                self.config.enabled_generation_domains.split(",")
            ), ("BLENDER_EEVEE_NEXT",), True, ("png", "json"),
            min(self.config.render_max_width, self.config.render_max_height),
            self.config.generation_timeout,
        ))

    async def cancel_job(self, job_id):
        if self.current_job_id == job_id and self._token:
            self._token.cancel("Cancellation requested")
            return True
        return False

    async def start_job(self, job, cancellation):
        if self.current_job_id is not None:
            raise RuntimeError("Local Blender worker is busy")
        self.current_job_id, self._token = job.job_id, cancellation
        try:
            if job.revision_id is None:
                from .models import new_id
                job.revision_id = new_id("rev")
            cancellation.check()
            adapter = OllamaAdapter(self.config)
            domain, _ = resolve_generation_target(job.prompt)
            general = domain is GenerationDomain.GENERAL_OBJECT
            if general:
                # General composition: the planner proposes structure only and
                # policy validates it, so no legacy intent extraction is needed.
                intent = parse_generation_intent(
                    job.prompt, allow_general_fallback=True
                )
            else:
                intent_text = await adapter.extract_generation_intent(job.prompt)
                intent = parse_generation_intent(
                    job.prompt, intent_text,
                    allow_classification_correction=True,
                )
            cancellation.check()
            registry = build_default_generator_registry()
            if general:
                structure_payload = None
                try:
                    structure_payload = await adapter.propose_object_structure(
                        job.prompt
                    )
                except Exception:
                    structure_payload = None
                cancellation.check()
                from general_3d_engine import resolve_structure
                from general_3d_engine.adapter import (
                    blueprint_from_specification,
                )

                resolution = resolve_structure(job.prompt, structure_payload)
                blueprint = blueprint_from_specification(
                    resolution.specification, style=intent.style,
                    detail_level=intent.detail_level,
                )
            else:
                blueprint = registry.build_blueprint(intent)
            # Scene object names carry a revision token so the same subject can
            # be regenerated in one long-running Blender session.
            blueprint = with_generated_names(
                blueprint, revision_id=job.revision_id
            )
            level = refinement_from_quality(
                job.refinement_level or job.quality_mode
            )
            geometry_specification = build_geometry_specification(
                blueprint, level
            )
            geometry_plan = compile_geometry_plan(
                geometry_specification, blueprint,
                plan_id=blueprint.blueprint_id, job_id=job.job_id,
                revision_id=job.revision_id,
                max_operations=self.config.max_plan_steps,
            )
            # Shape refinement replaces the blockout geometry body whenever the
            # requested detail level asks for it. Draft keeps the original
            # unrefined pipeline so the fast path stays fast.
            from shape_refinement_engine.budget import (
                DetailBudget, resolve_budget,
            )

            budget = resolve_budget(job.refinement_level or job.quality_mode)
            refinement = None
            refinement_efficiency = None
            refined_object_names: tuple[str, ...] = ()
            refined_build = None
            subject_family = "product"
            if budget is not DetailBudget.DRAFT:
                from general_3d_engine.models import ObjectFamily
                from shape_refinement_engine.efficiency import (
                    evaluate_refinement_efficiency,
                )
                from shape_refinement_engine.pipeline import (
                    build_refined_plan_for_nodes,
                )
                from shape_refinement_engine.refiner import (
                    ATTACHMENT_LENGTH, WORLD_EXTENT,
                )

                family = (
                    ObjectFamily(blueprint.category) if general
                    else ObjectFamily.CREATURE
                    if intent.domain is GenerationDomain.STYLIZED_CREATURE
                    else ObjectFamily.PRODUCT
                )
                build = build_refined_plan_for_nodes(
                    blueprint.component_graph.nodes, blueprint=blueprint,
                    family=family, object_id=blueprint.blueprint_id,
                    job_id=job.job_id, revision_id=job.revision_id,
                    budget=budget.value,
                    max_steps=self.config.max_plan_steps,
                    convention=(
                        WORLD_EXTENT if general else ATTACHMENT_LENGTH
                    ),
                )
                plan = build.plan
                refinement = build.refinement
                geometry_plan = build.geometry_plan
                refined_object_names = build.object_names
                refined_build = build
                subject_family = family.value
                refinement_efficiency = evaluate_refinement_efficiency(
                    refinement, estimated_vertices=geometry_plan.estimated_vertices,
                )
            else:
                plugin = registry.get(intent.domain)
                plan = plugin.compile_plan(
                    blueprint, render_preview=True,
                    max_steps=self.config.max_plan_steps,
                    max_objects=self.config.max_generated_objects,
                    job_id=job.job_id, revision_id=job.revision_id,
                    refinement_level=level.value,
                )
            async with MCPClient(config=self.config) as mcp:
                tools = await mcp.list_tools()
                validate_design_plan(
                    plan, tools, max_steps=self.config.max_plan_steps
                )
                cancellation.check()
                transaction = SocketBridge(
                    self.config.blender_host, self.config.blender_port,
                    self.config.blender_timeout,
                )
                transaction.begin_design_transaction()

                async def rollback(_plan, _before):
                    ok = await asyncio.to_thread(
                        transaction.rollback_design_transaction
                    )
                    return ok, "" if ok else "rollback snapshot mismatch"

                executor = DesignExecutor(
                    mcp, per_tool_timeout=self.config.per_tool_timeout,
                    plan_timeout=self.config.generation_timeout,
                    transform_tolerance=self.config.transform_tolerance,
                    rollback=rollback,
                    cancellation_check=cancellation.check,
                )
                result = await executor.execute(plan)
                if not result.success:
                    raise RuntimeError(
                        f"Blender execution failed: {result.error}; "
                        f"rollback_verified={result.rollback_verified}"
                    )
                transaction.commit_design_transaction()
            cancellation.check()
            quality = build_generation_quality_report(
                blueprint,
                generated_names=set(result.validation.expected_objects),
                render_content_valid=bool(
                    result.render_validation and result.render_validation.valid
                ),
                silhouette_metrics=measure_silhouette(blueprint),
            )
            topology_items = []
            for step in plan.steps:
                if step.tool_name.startswith("create_") and isinstance(step.result, dict) \
                        and "vertex_count" in step.result:
                    topology_items.append(step.result)
            topology = aggregate_topology(topology_items)
            primitive_fallbacks = sum(
                1 for step in plan.steps if step.tool_name == "create_primitive"
            )
            geometry_quality = GeometryQualityReport(
                score=max(0.0, 100.0-primitive_fallbacks*4
                          -len(topology.warnings)*2),
                refinement_level=level,
                component_connectivity=1.0,
                surface_continuity=1.0,
                grounded_component_count=sum(
                    1 for node in blueprint.component_graph.nodes
                    if "grounded" in node.validation_rules
                ),
                profile_usage=len(geometry_specification.profiles),
                procedural_segment_usage=len(geometry_plan.operations),
                primitive_fallback_count=primitive_fallbacks,
                topology=topology,
            )
            quality_json = to_json_compatible(quality)
            quality_json["geometry"] = to_json_compatible(geometry_quality)
            render_step = next(
                step for step in plan.steps if step.tool_name == "render_preview"
            )
            model_path = None
            model_metadata = {}
            if "glb_model" in job.requested_outputs:
                cancellation.check()
                # Refinement replaces the blockout meshes with its own owned
                # objects, so export those rather than the blueprint names.
                object_names = list(refined_object_names) if refined_object_names else [
                    node.generated_object_names[0]
                    for node in blueprint.component_graph.nodes
                ]
                async with MCPClient(config=self.config) as mcp:
                    export = await mcp.call_tool("export_glb", {
                        "output_name": blueprint.blueprint_id,
                        "plan_id": blueprint.blueprint_id,
                        "object_names": object_names,
                        "include_materials": True,
                        "include_cameras": False,
                        "include_lights": False,
                        "apply_transforms": True,
                    })
                model_path = export["output_path"]
                model_metadata = export["metadata"]
                model_metadata["source_object_names"] = object_names
                model_metadata["exporter_settings"] = {
                    "include_materials": True, "include_cameras": False,
                    "include_lights": False, "apply_transforms": True,
                }
            animation_specification = {}
            animation_plan = {}
            animation_metadata = {}
            motion_summary = {}
            video_path = video_thumbnail_path = None
            # A semantic clip is used only when the request names one; the
            # preset path stays the default so existing jobs are unchanged.
            wants_motion = (
                job.motion_clip != "auto" or job.motion_mode != "auto"
            ) and refined_build is not None and refined_build.articulation
            if wants_motion and {"mp4_animation"} & set(job.requested_outputs):
                cancellation.check()
                from motion_engine.compiler import (
                    compile_motion_operations, compile_video_operation,
                )
                from motion_engine.service import (
                    expand_to_owned_objects, plan_motion,
                )

                requested = (
                    job.motion_clip if job.motion_clip != "auto"
                    else job.motion_mode
                )
                motion = plan_motion(
                    articulation=refined_build.articulation,
                    # The build's own placed nodes: they carry the staging the
                    # geometry was created with.
                    nodes=refined_build.nodes,
                    geometry_plan=geometry_plan, family=subject_family,
                    requested_clip=requested, style_name=job.motion_style,
                    fps=job.animation_fps,
                )
                self._progress("animation_specification_created", {
                    "preset": motion.clip.clip_id,
                })
                if not motion.report.valid:
                    raise RuntimeError(
                        "Semantic motion failed validation: "
                        f"{motion.report.error_count} findings"
                    )
                self._progress("animation_plan_validated", {
                    "frame_end": motion.clip.frame_end,
                })
                expanded = expand_to_owned_objects(
                    motion.baked, motion.component_objects
                )
                operations = [
                    *compile_motion_operations(
                        expanded, plan_id=blueprint.blueprint_id,
                        job_id=job.job_id, revision_id=job.revision_id,
                    ),
                    compile_video_operation(
                        expanded,
                        output_name=f"motion-{job.job_id}"[:60],
                        quality=job.video_quality,
                    ),
                ]
                self._progress("animation_execution_started")
                async with MCPClient(config=self.config) as mcp:
                    for operation in operations:
                        cancellation.check()
                        if operation.tool_name == "render_video":
                            self._progress("frame_render_started")
                            self._progress("video_encoding_started")
                        response = await mcp.call_tool(
                            operation.tool_name, dict(operation.arguments)
                        )
                        if operation.tool_name == "render_video":
                            animation_metadata = response
                            frames = motion.clip.frame_count
                            self._progress("frame_render_progress", {
                                "completed_frames": frames,
                                "total_frames": frames,
                            })
                            self._progress("frame_render_completed")
                            self._progress("video_encoding_completed")
                            self._progress("video_validation_completed", {
                                key: value for key, value in response.items()
                                if key not in {"output_path", "thumbnail_path"}
                            })
                        else:
                            self._progress("animation_keyframes_created", {
                                "tool": operation.tool_name,
                            })
                video_path = animation_metadata["output_path"]
                video_thumbnail_path = animation_metadata["thumbnail_path"]
                animation_metadata = {
                    key: value for key, value in animation_metadata.items()
                    if key not in {"output_path", "thumbnail_path"}
                }
                motion_summary = motion.summary()
                animation_specification = {"semantic_motion": motion_summary}
                animation_plan = {
                    "tool_calls": len(operations),
                    "clip": motion.clip.clip_id,
                }
            elif {"mp4_turntable", "mp4_animation"} & set(job.requested_outputs):
                cancellation.check()
                animation_spec = build_animation_specification(
                    blueprint, preset=job.animation_preset,
                    plan_id=blueprint.blueprint_id, job_id=job.job_id,
                    revision_id=job.revision_id,
                    duration_seconds=job.animation_duration,
                    fps=job.animation_fps, resolution=(512, 512),
                )
                self._progress("animation_specification_created", {
                    "preset": animation_spec.intent.preset.value,
                })
                animation_compiled = compile_animation_plan(animation_spec)
                self._progress("animation_plan_validated", {
                    "frame_end": animation_compiled.frame_end,
                })
                self._progress("animation_execution_started")
                async with MCPClient(config=self.config) as mcp:
                    discovered = {
                        item["name"] if isinstance(item, dict) else item.name
                        for item in await mcp.list_tools()
                    }
                    for operation in animation_compiled.operations:
                        if operation.tool_name not in discovered:
                            raise RuntimeError(
                                f"Animation tool unavailable: {operation.tool_name}"
                            )
                        cancellation.check()
                        if operation.tool_name == "render_video":
                            self._progress("frame_render_started")
                            self._progress("video_encoding_started")
                        arguments = dict(operation.arguments)
                        if refined_object_names:
                            # Animation targets are blueprint names; the scene
                            # holds refined objects, so remap onto those.
                            for key in (
                                "object_names", "torso_names", "head_names",
                                "tail_names",
                            ):
                                if key in arguments:
                                    arguments[key] = _remap_targets(
                                        arguments[key], blueprint,
                                        refined_object_names,
                                    )
                        response = await mcp.call_tool(
                            operation.tool_name, arguments
                        )
                        if operation.tool_name == "render_video":
                            animation_metadata = response
                            self._progress("frame_render_progress", {
                                "completed_frames":
                                    animation_compiled.frame_end
                                    - animation_compiled.frame_start + 1,
                                "total_frames":
                                    animation_compiled.frame_end
                                    - animation_compiled.frame_start + 1,
                            })
                            self._progress("frame_render_completed")
                            self._progress("video_encoding_completed")
                            self._progress("video_validation_completed", {
                                key: value for key, value in response.items()
                                if key not in {"output_path", "thumbnail_path"}
                            })
                        else:
                            self._progress("animation_keyframes_created", {
                                "tool": operation.tool_name,
                            })
                video_path = animation_metadata["output_path"]
                video_thumbnail_path = animation_metadata["thumbnail_path"]
                animation_metadata = {
                    key: value for key, value in animation_metadata.items()
                    if key not in {"output_path", "thumbnail_path"}
                }
                animation_specification = to_json_compatible(animation_spec)
                animation_plan = to_json_compatible(animation_compiled)
            return WorkerJobOutput(
                to_json_compatible(intent), to_json_compatible(blueprint),
                to_json_compatible(plan), quality_json,
                str(render_step.result["output_path"]), model_path=model_path,
                model_metadata=model_metadata,
                geometry_specification=to_json_compatible(geometry_specification),
                geometry_plan=to_json_compatible(geometry_plan),
                geometry_quality_report=to_json_compatible(geometry_quality),
                topology_report=to_json_compatible(topology),
                animation_specification=animation_specification,
                animation_plan=animation_plan,
                animation_metadata=animation_metadata,
                video_path=video_path,
                video_thumbnail_path=video_thumbnail_path,
                refinement_specification=(
                    to_json_compatible(refinement) if refinement else {}
                ),
                refinement_efficiency=(
                    to_json_compatible(refinement_efficiency)
                    if refinement_efficiency else {}
                ),
            )
        finally:
            self.current_job_id = self._token = None
