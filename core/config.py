"""Environment-backed Milestone 2 runtime configuration."""

from __future__ import annotations

import os
from dataclasses import dataclass


def _float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except ValueError as exc:
        raise ValueError(f"{name} must be a number") from exc


def _bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    if raw.lower() in {"1", "true", "yes"}:
        return True
    if raw.lower() in {"0", "false", "no"}:
        return False
    raise ValueError(f"{name} must be true or false")


@dataclass(frozen=True, slots=True)
class RuntimeConfig:
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen3-coder-next:latest"
    blender_host: str = "127.0.0.1"
    blender_port: int = 8765
    blender_timeout: float = 120.0
    mcp_transport: str = "stdio"
    mcp_timeout: float = 150.0
    ollama_timeout: float = 300.0
    log_level: str = "INFO"
    max_plan_steps: int = 820
    confirmation_required: bool = True
    per_tool_timeout: float = 150.0
    complete_plan_timeout: float = 600.0
    rollback_enabled: bool = True
    transform_tolerance: float = 0.0001
    preview_output_dir: str = "artifacts/previews"
    render_timeout: float = 120.0
    render_max_width: int = 2048
    render_max_height: int = 2048
    render_max_samples: int = 128
    bevel_max_width: float = 1.0
    bevel_max_segments: int = 8
    render_engine: str = "BLENDER_EEVEE_NEXT"
    planning_model: str = ""
    default_room_width: float = 6.0
    default_room_depth: float = 5.0
    default_room_height: float = 2.7
    minimum_walkway: float = 0.8
    layout_tolerance: float = 0.01
    max_components: int = 24
    max_generated_objects: int = 80
    layout_seed: int = 1
    enabled_generation_domains: str = (
        "interior_environment,hard_surface_product,stylized_creature"
    )
    max_blueprint_nodes: int = 64
    max_generation_modifiers: int = 64
    max_curve_points: int = 32
    max_creature_dimension: float = 12.0
    max_product_dimension: float = 5.0
    symmetry_seed: int = 1
    asymmetry_limit: float = 0.15
    connectivity_tolerance: float = 0.35
    ground_contact_tolerance: float = 0.08
    minimum_silhouette_coverage: float = 0.02
    generation_timeout: float = 900.0
    max_geometry_operations: int = 160
    max_vertices_per_object: int = 50_000
    max_faces_per_object: int = 50_000
    max_total_vertices: int = 250_000
    max_total_faces: int = 250_000
    max_geometry_path_points: int = 16
    max_lathe_profile_points: int = 16
    max_subdivision_level: int = 2
    max_join_inputs: int = 0
    max_boolean_inputs: int = 0
    geometry_execution_timeout: float = 600.0
    animation_min_fps: int = 12
    animation_max_fps: int = 60
    animation_max_frames: int = 240
    animation_max_duration: float = 10.0
    animation_max_targets: int = 80
    animation_max_lights: int = 3
    animation_max_channels: int = 240
    video_render_timeout: float = 900.0
    video_output_dir: str = "artifacts/videos"
    vision_model: str = "qwen3-vl:32b"
    vision_critic_model: str = ""
    vision_comparator_model: str = ""
    vision_final_audit_model: str = ""
    vision_quality_mode: str = "balanced"
    vision_fast_timeout: float = 300.0
    vision_quality_timeout: float = 1200.0
    vision_max_queue_wait: float = 120.0
    vision_web_latency_budget: float = 180.0
    vision_timeout: float = 900.0
    vision_connect_timeout: float = 30.0
    vision_inference_timeout: float = 900.0
    vision_total_timeout: float = 1200.0
    vision_max_iterations: int = 2
    vision_improvement_threshold: float = 3.0

    @classmethod
    def from_env(cls) -> RuntimeConfig:
        defaults = cls()
        return cls(
            ollama_base_url=os.environ.get(
                "BAA_OLLAMA_BASE_URL", defaults.ollama_base_url
            ).rstrip("/"),
            ollama_model=os.environ.get(
                "BAA_OLLAMA_MODEL", defaults.ollama_model
            ),
            blender_host=os.environ.get(
                "BAA_BLENDER_HOST", defaults.blender_host
            ),
            blender_port=int(
                os.environ.get("BAA_BLENDER_PORT", defaults.blender_port)
            ),
            blender_timeout=_float(
                "BAA_BLENDER_TIMEOUT", defaults.blender_timeout
            ),
            mcp_transport=os.environ.get(
                "BAA_MCP_TRANSPORT", defaults.mcp_transport
            ),
            mcp_timeout=_float("BAA_MCP_TIMEOUT", defaults.mcp_timeout),
            ollama_timeout=_float(
                "BAA_OLLAMA_TIMEOUT", defaults.ollama_timeout
            ),
            log_level=os.environ.get(
                "BAA_LOG_LEVEL", defaults.log_level
            ).upper(),
            max_plan_steps=int(
                os.environ.get("BAA_MAX_PLAN_STEPS", defaults.max_plan_steps)
            ),
            confirmation_required=_bool(
                "BAA_CONFIRMATION_REQUIRED", defaults.confirmation_required
            ),
            per_tool_timeout=_float(
                "BAA_PER_TOOL_TIMEOUT", defaults.per_tool_timeout
            ),
            complete_plan_timeout=_float(
                "BAA_COMPLETE_PLAN_TIMEOUT", defaults.complete_plan_timeout
            ),
            rollback_enabled=_bool(
                "BAA_ROLLBACK_ENABLED", defaults.rollback_enabled
            ),
            transform_tolerance=_float(
                "BAA_TRANSFORM_TOLERANCE", defaults.transform_tolerance
            ),
            preview_output_dir=os.environ.get(
                "BAA_PREVIEW_OUTPUT_DIR", defaults.preview_output_dir
            ),
            render_timeout=_float("BAA_RENDER_TIMEOUT", defaults.render_timeout),
            render_max_width=int(os.environ.get(
                "BAA_RENDER_MAX_WIDTH", defaults.render_max_width
            )),
            render_max_height=int(os.environ.get(
                "BAA_RENDER_MAX_HEIGHT", defaults.render_max_height
            )),
            render_max_samples=int(os.environ.get(
                "BAA_RENDER_MAX_SAMPLES", defaults.render_max_samples
            )),
            bevel_max_width=_float(
                "BAA_BEVEL_MAX_WIDTH", defaults.bevel_max_width
            ),
            bevel_max_segments=int(os.environ.get(
                "BAA_BEVEL_MAX_SEGMENTS", defaults.bevel_max_segments
            )),
            render_engine=os.environ.get(
                "BAA_RENDER_ENGINE", defaults.render_engine
            ),
            planning_model=os.environ.get(
                "BAA_PLANNING_MODEL", defaults.planning_model
            ),
            default_room_width=_float(
                "BAA_DEFAULT_ROOM_WIDTH", defaults.default_room_width
            ),
            default_room_depth=_float(
                "BAA_DEFAULT_ROOM_DEPTH", defaults.default_room_depth
            ),
            default_room_height=_float(
                "BAA_DEFAULT_ROOM_HEIGHT", defaults.default_room_height
            ),
            minimum_walkway=_float(
                "BAA_MINIMUM_WALKWAY", defaults.minimum_walkway
            ),
            layout_tolerance=_float(
                "BAA_LAYOUT_TOLERANCE", defaults.layout_tolerance
            ),
            max_components=int(os.environ.get(
                "BAA_MAX_COMPONENTS", defaults.max_components
            )),
            max_generated_objects=int(os.environ.get(
                "BAA_MAX_GENERATED_OBJECTS", defaults.max_generated_objects
            )),
            layout_seed=int(os.environ.get(
                "BAA_LAYOUT_SEED", defaults.layout_seed
            )),
            enabled_generation_domains=os.environ.get(
                "BAA_ENABLED_GENERATION_DOMAINS",
                defaults.enabled_generation_domains,
            ),
            max_blueprint_nodes=int(os.environ.get(
                "BAA_MAX_BLUEPRINT_NODES", defaults.max_blueprint_nodes
            )),
            max_generation_modifiers=int(os.environ.get(
                "BAA_MAX_GENERATION_MODIFIERS",
                defaults.max_generation_modifiers,
            )),
            max_curve_points=int(os.environ.get(
                "BAA_MAX_CURVE_POINTS", defaults.max_curve_points
            )),
            max_creature_dimension=_float(
                "BAA_MAX_CREATURE_DIMENSION", defaults.max_creature_dimension
            ),
            max_product_dimension=_float(
                "BAA_MAX_PRODUCT_DIMENSION", defaults.max_product_dimension
            ),
            symmetry_seed=int(os.environ.get(
                "BAA_SYMMETRY_SEED", defaults.symmetry_seed
            )),
            asymmetry_limit=_float(
                "BAA_ASYMMETRY_LIMIT", defaults.asymmetry_limit
            ),
            connectivity_tolerance=_float(
                "BAA_CONNECTIVITY_TOLERANCE",
                defaults.connectivity_tolerance,
            ),
            ground_contact_tolerance=_float(
                "BAA_GROUND_CONTACT_TOLERANCE",
                defaults.ground_contact_tolerance,
            ),
            minimum_silhouette_coverage=_float(
                "BAA_MINIMUM_SILHOUETTE_COVERAGE",
                defaults.minimum_silhouette_coverage,
            ),
            generation_timeout=_float(
                "BAA_GENERATION_TIMEOUT", defaults.generation_timeout
            ),
            max_geometry_operations=int(os.environ.get(
                "BAA_MAX_GEOMETRY_OPERATIONS", defaults.max_geometry_operations
            )),
            max_vertices_per_object=int(os.environ.get(
                "BAA_MAX_VERTICES_PER_OBJECT", defaults.max_vertices_per_object
            )),
            max_faces_per_object=int(os.environ.get(
                "BAA_MAX_FACES_PER_OBJECT", defaults.max_faces_per_object
            )),
            max_total_vertices=int(os.environ.get(
                "BAA_MAX_TOTAL_VERTICES", defaults.max_total_vertices
            )),
            max_total_faces=int(os.environ.get(
                "BAA_MAX_TOTAL_FACES", defaults.max_total_faces
            )),
            max_geometry_path_points=int(os.environ.get(
                "BAA_MAX_GEOMETRY_PATH_POINTS",
                defaults.max_geometry_path_points,
            )),
            max_lathe_profile_points=int(os.environ.get(
                "BAA_MAX_LATHE_PROFILE_POINTS",
                defaults.max_lathe_profile_points,
            )),
            max_subdivision_level=int(os.environ.get(
                "BAA_MAX_SUBDIVISION_LEVEL", defaults.max_subdivision_level
            )),
            max_join_inputs=0,
            max_boolean_inputs=0,
            geometry_execution_timeout=_float(
                "BAA_GEOMETRY_EXECUTION_TIMEOUT",
                defaults.geometry_execution_timeout,
            ),
            animation_min_fps=int(os.environ.get(
                "BAA_ANIMATION_MIN_FPS", defaults.animation_min_fps)),
            animation_max_fps=int(os.environ.get(
                "BAA_ANIMATION_MAX_FPS", defaults.animation_max_fps)),
            animation_max_frames=int(os.environ.get(
                "BAA_ANIMATION_MAX_FRAMES", defaults.animation_max_frames)),
            animation_max_duration=_float(
                "BAA_ANIMATION_MAX_DURATION", defaults.animation_max_duration),
            animation_max_targets=int(os.environ.get(
                "BAA_ANIMATION_MAX_TARGETS", defaults.animation_max_targets)),
            animation_max_lights=int(os.environ.get(
                "BAA_ANIMATION_MAX_LIGHTS", defaults.animation_max_lights)),
            animation_max_channels=int(os.environ.get(
                "BAA_ANIMATION_MAX_CHANNELS", defaults.animation_max_channels)),
            video_render_timeout=_float(
                "BAA_VIDEO_RENDER_TIMEOUT", defaults.video_render_timeout),
            video_output_dir=os.environ.get(
                "BAA_VIDEO_OUTPUT_DIR", defaults.video_output_dir),
            vision_model=os.environ.get(
                "BAA_VISION_MODEL", defaults.vision_model
            ),
            vision_critic_model=os.environ.get(
                "BAA_VISION_CRITIC_MODEL", defaults.vision_critic_model
            ),
            vision_comparator_model=os.environ.get(
                "BAA_VISION_COMPARATOR_MODEL",
                defaults.vision_comparator_model,
            ),
            vision_final_audit_model=os.environ.get(
                "BAA_VISION_FINAL_AUDIT_MODEL",
                defaults.vision_final_audit_model,
            ),
            vision_quality_mode=os.environ.get(
                "BAA_VISION_QUALITY_MODE", defaults.vision_quality_mode
            ).lower(),
            vision_fast_timeout=_float(
                "BAA_VISION_FAST_TIMEOUT", defaults.vision_fast_timeout
            ),
            vision_quality_timeout=_float(
                "BAA_VISION_QUALITY_TIMEOUT", defaults.vision_quality_timeout
            ),
            vision_max_queue_wait=_float(
                "BAA_VISION_MAX_QUEUE_WAIT", defaults.vision_max_queue_wait
            ),
            vision_web_latency_budget=_float(
                "BAA_VISION_WEB_LATENCY_BUDGET",
                defaults.vision_web_latency_budget,
            ),
            vision_timeout=_float(
                "BAA_VISION_TIMEOUT", defaults.vision_timeout
            ),
            vision_connect_timeout=_float(
                "BAA_VISION_CONNECT_TIMEOUT", defaults.vision_connect_timeout
            ),
            vision_inference_timeout=_float(
                "BAA_VISION_INFERENCE_TIMEOUT",
                defaults.vision_inference_timeout,
            ),
            vision_total_timeout=_float(
                "BAA_VISION_TOTAL_TIMEOUT", defaults.vision_total_timeout
            ),
            vision_max_iterations=int(os.environ.get(
                "BAA_VISION_MAX_ITERATIONS", defaults.vision_max_iterations
            )),
            vision_improvement_threshold=_float(
                "BAA_VISION_IMPROVEMENT_THRESHOLD",
                defaults.vision_improvement_threshold,
            ),
        )
