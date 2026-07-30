"""Strict Ollama adapter with validated JSON tool-selection fallback."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from core.config import RuntimeConfig
from mcp_client.client import MCPClientError


class ToolClient(Protocol):
    async def list_tools(self) -> list[dict[str, Any]]: ...
    async def call_tool(
        self, name: str, arguments: dict[str, Any]
    ) -> dict[str, Any]: ...


class OllamaError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class ToolRequest:
    name: str
    arguments: dict[str, Any]


class OllamaAdapter:
    def __init__(
        self,
        config: RuntimeConfig | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.config = config or RuntimeConfig.from_env()
        self._http = http_client

    async def verify(self) -> dict[str, Any]:
        try:
            async with self._client() as client:
                version = (await client.get("/api/version")).json()
                tags = (await client.get("/api/tags")).json()
        except (httpx.HTTPError, ValueError) as exc:
            raise OllamaError(
                f"Ollama unavailable at {self.config.ollama_base_url}: {exc}. "
                "Start Ollama and check BAA_OLLAMA_BASE_URL."
            ) from exc
        models = {item.get("name") for item in tags.get("models", [])}
        if self.config.ollama_model not in models:
            raise OllamaError(
                f"Ollama model missing: {self.config.ollama_model}. "
                f"Run: ollama pull {self.config.ollama_model}"
            )
        return {"version": version.get("version"), "model": self.config.ollama_model}

    async def run(self, prompt: str, mcp: ToolClient) -> str:
        await self.verify()
        tools = await mcp.list_tools()
        selection_prompt = self._selection_prompt(prompt, tools)
        selection_text = await self._chat(selection_prompt, json_mode=True)
        request = self.parse_tool_request(selection_text, tools)
        result = await mcp.call_tool(request.name, request.arguments)
        final_prompt = (
            "Answer the user's question using only the trusted MCP result. "
            "Do not mention internal protocols.\n"
            f"User question: {prompt}\n"
            f"Tool: {request.name}\n"
            f"Structured result: {json.dumps(result, ensure_ascii=False)}"
        )
        return (await self._chat(final_prompt, json_mode=False)).strip()

    async def generate_design_plan(
        self, prompt: str, tools: list[dict[str, Any]], *, visual_mode: bool = False
    ) -> str:
        """Ask Qwen for data-only DesignPlan JSON; never source code."""
        await self.verify()
        writable = [
            {
                "name": tool["name"],
                "description": tool.get("description", ""),
                "input_schema": tool.get("inputSchema", {}),
            }
            for tool in tools
            if (tool.get("metadata") or {}).get("permission_level") == "write"
        ]
        visual_guidance = (
            "For this polished preview, organize Architecture, Furniture, "
            "Lighting, and Cameras collections; add controlled bevels and "
            "smooth shading to furniture; create explicit KeyLight, FillLight, "
            "and RimLight steps; create SceneCamera with create_if_missing=true; "
            "frame all designed room objects with frame_camera_on_objects; configure "
            "Eevee; and render exactly one safe PNG preview. "
            if visual_mode else
            "Do not configure or render a preview unless explicitly requested. "
        )
        planning_prompt = (
            "You are a safe Blender design planner. Return one JSON object only. "
            "Never emit Python, bpy, scripts, expressions, comments, markdown, "
            "or any tool not listed below. Shape: "
            '{"plan_id":"letters-numbers-hyphens","title":"title","steps":['
            '{"step_id":"unique-id","tool_name":"registered tool",'
            '"arguments":{},"description":"short action",'
            '"dependencies":["earlier-step-id"]}]}. '
            "Use degrees for rotations. Use create_primitive only for cube, "
            "plane, cylinder, or sphere. Build primitive-only forms. Every "
            "dependency must refer to an earlier step. assign_material changes "
            "one object only, so emit a separate assignment step for every "
            "object that should receive a material. When creating a newly "
            "named camera, set create_if_missing to true. Tool catalog: "
            f"{visual_guidance}"
            f"{json.dumps(writable, ensure_ascii=False)}\n"
            f"User design request: {prompt}"
        )
        plan_schema = {
            "type": "object",
            "required": ["plan_id", "title", "steps"],
            "additionalProperties": False,
            "properties": {
                "plan_id": {"type": "string", "pattern": "^[A-Za-z0-9_-]{1,64}$"},
                "title": {"type": "string", "minLength": 1},
                "steps": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "required": [
                            "step_id", "tool_name", "arguments",
                            "description", "dependencies",
                        ],
                        "additionalProperties": False,
                        "properties": {
                            "step_id": {
                                "type": "string",
                                "pattern": "^[A-Za-z0-9_-]{1,64}$",
                            },
                            "tool_name": {"type": "string"},
                            "arguments": {"type": "object"},
                            "description": {"type": "string"},
                            "dependencies": {
                                "type": "array",
                                "items": {"type": "string"},
                            },
                        },
                    },
                },
            },
        }
        return await self._chat(
            planning_prompt,
            json_mode=True,
            model=self.config.planning_model or self.config.ollama_model,
            json_schema=plan_schema,
        )

    async def extract_design_intent(self, prompt: str) -> str:
        """Extract only validated semantic intent; never Blender operations."""
        from design_intelligence.intent import INTENT_SCHEMA
        from design_intelligence.models import COMPONENT_TYPES, ROOM_TYPES, STYLES

        await self.verify()
        extraction_prompt = (
            "Extract strict interior DesignIntent JSON only. Never emit tools, "
            "coordinates, Python, bpy, code, or markdown. Apply safe defaults "
            "when underspecified and list each default in assumptions. "
            f"Room types: {list(ROOM_TYPES)}. Styles: {list(STYLES)}. "
            f"Components: {list(COMPONENT_TYPES)}. Request: {prompt}"
        )
        return await self._chat(
            extraction_prompt, json_mode=True,
            model=self.config.planning_model or self.config.ollama_model,
            json_schema=INTENT_SCHEMA,
        )

    async def extract_generation_intent(self, prompt: str) -> str:
        """Extract domain intent only; never source code or Blender operations."""
        await self.verify()
        schema = {
            "type": "object",
            "additionalProperties": False,
            "required": [
                "domain", "category", "style", "purpose", "assumptions",
            ],
            "properties": {
                "domain": {"enum": [
                    "interior_environment", "hard_surface_product",
                    "stylized_creature",
                ]},
                "category": {"type": "string"},
                "style": {"type": "string"},
                "purpose": {"type": "string"},
                "requested_features": {
                    "type": "array", "items": {"type": "string"},
                },
                "materials": {
                    "type": "array", "items": {"type": "string"},
                },
                "colors": {
                    "type": "array", "items": {"type": "string"},
                },
                "symmetry": {"enum": ["none", "bilateral_x"]},
                "pose": {"type": "string"},
                "detail_level": {"enum": ["low", "medium"]},
                "render_intent": {"type": "string"},
                "exclusions": {
                    "type": "array", "items": {"type": "string"},
                },
                "assumptions": {
                    "type": "array", "items": {"type": "string"},
                },
            },
        }
        extraction_prompt = (
            "Classify this request into strict GenerationIntent JSON. Never "
            "emit tools, coordinates, Python, bpy, imports, code, or markdown. "
            "Supported: hard_surface_product/desk_lamp and "
            "stylized_creature/quadruped_creature. Interior requests map to "
            "interior_environment. Creature styles are game_stylized or "
            "dark_fantasy_blockout. Request: " + prompt
        )
        return await self._chat(
            extraction_prompt, json_mode=True,
            model=self.config.planning_model or self.config.ollama_model,
            json_schema=schema,
        )

    async def propose_object_structure(self, prompt: str) -> str:
        """Ask Qwen for a semantic structure plan only; never geometry code."""
        from general_3d_engine.planner import (
            STRUCTURE_SCHEMA, build_planner_prompt,
        )

        await self.verify()
        return await self._chat(
            build_planner_prompt(prompt), json_mode=True,
            model=self.config.planning_model or self.config.ollama_model,
            json_schema=STRUCTURE_SCHEMA,
        )

    async def summarize_design(
        self,
        prompt: str,
        execution: dict[str, Any],
        validation: dict[str, Any],
    ) -> str:
        """Return a human summary from trusted execution results."""
        summary_prompt = (
            "Briefly summarize this completed Blender design. Use only these "
            "trusted structured results and do not mention protocols or code.\n"
            f"Request: {prompt}\n"
            f"Execution: {json.dumps(execution, ensure_ascii=False)}\n"
            f"Validation: {json.dumps(validation, ensure_ascii=False)}"
        )
        return (await self._chat(summary_prompt, json_mode=False)).strip()

    async def generate_visual_repair_plan(
        self, *, context: dict[str, Any], tools: list[dict[str, Any]],
        maximum_steps: int = 8,
    ) -> str:
        """Generate data-only repairs constrained to existing safe MCP Tools."""
        allowed_names = {
            "transform_object", "frame_camera_on_objects", "aim_camera_at",
            "create_light", "configure_render", "render_preview",
        }
        catalog = [{
            "name": tool["name"],
            "input_schema": tool.get("inputSchema", {}),
        } for tool in tools if tool["name"] in allowed_names]
        schema = {
            "type": "object", "additionalProperties": False,
            "required": ["plan_id", "title", "steps"],
            "properties": {
                "plan_id": {"type": "string", "pattern": "^[A-Za-z0-9_-]{1,64}$"},
                "title": {"type": "string", "minLength": 1},
                "steps": {"type": "array", "minItems": 1,
                    "maxItems": maximum_steps, "items": {
                        "type": "object", "additionalProperties": False,
                        "required": ["step_id", "tool_name", "arguments",
                                     "description", "dependencies"],
                        "properties": {
                            "step_id": {"type": "string",
                                "pattern": "^[A-Za-z0-9_-]{1,64}$"},
                            "tool_name": {"type": "string",
                                "enum": sorted(allowed_names)},
                            "arguments": {"type": "object"},
                            "description": {"type": "string"},
                            "dependencies": {"type": "array",
                                "items": {"type": "string"}},
                        },
                    }},
            },
        }
        prompt = (
            "Create one strict JSON RepairPlan, never code/Python/bpy/MCP prose. "
            "Select at most 3 issues and use at most "
            f"{maximum_steps} steps. Every object target must be in owned_objects. "
            "Prioritize confirmed evidence. Include a final render_preview step "
            "with output_name dark-fantasy-horned-creature-after and overwrite "
            "true. A transform_object step MUST have one object_name and cannot "
            "use targets, object_names, or arguments_per_target; emit one step "
            "per object. Copy candidate arguments exactly rather than inventing "
            "argument shapes. Valid example: "
            '{"object_name":"OwnedMesh","scale":[1.0,1.0,0.9]}. '
            "An object_name alone is invalid. Omit unused optional fields; never "
            "send null, empty strings, or empty arrays. Do not create new subject "
            "objects. Tool catalog: "
            f"{json.dumps(catalog, ensure_ascii=False)}\nTrusted context: "
            f"{json.dumps(context, ensure_ascii=False)}"
        )
        return await self._chat(
            prompt, json_mode=True,
            model=self.config.planning_model or self.config.ollama_model,
            json_schema=schema,
        )

    def _selection_prompt(
        self, prompt: str, tools: list[dict[str, Any]]
    ) -> str:
        catalog = [
            {
                "name": tool["name"],
                "description": tool.get("description", ""),
                "parameters": tool.get("inputSchema", {}),
            }
            for tool in tools
        ]
        return (
            "Select exactly one available tool for the user request. "
            "Return JSON only in this exact shape: "
            '{"tool":"tool_name","arguments":{}}. '
            "Never return Python or bpy code. Available tools: "
            f"{json.dumps(catalog)}\nUser request: {prompt}"
        )

    @staticmethod
    def parse_tool_request(
        text: str, tools: list[dict[str, Any]]
    ) -> ToolRequest:
        try:
            raw = json.loads(text)
        except json.JSONDecodeError as exc:
            raise OllamaError(f"Malformed LLM tool request: {exc}") from exc
        if not isinstance(raw, dict) or set(raw) != {"tool", "arguments"}:
            raise OllamaError(
                "Malformed LLM tool request: expected only tool and arguments"
            )
        name, arguments = raw["tool"], raw["arguments"]
        if not isinstance(name, str) or not isinstance(arguments, dict):
            raise OllamaError("Malformed LLM tool request types")
        catalog = {tool["name"]: tool for tool in tools}
        if name not in catalog:
            raise OllamaError(f"LLM requested unknown tool: {name}")
        try:
            from mcp_client.client import MCPClient

            MCPClient.validate_arguments(
                catalog[name].get("inputSchema", {}), arguments
            )
        except MCPClientError as exc:
            raise OllamaError(f"Invalid LLM tool arguments: {exc}") from exc
        return ToolRequest(name, arguments)

    async def _chat(
        self, prompt: str, *, json_mode: bool, model: str | None = None,
        json_schema: dict[str, Any] | None = None,
    ) -> str:
        payload: dict[str, Any] = {
            "model": model or self.config.ollama_model,
            "stream": False,
            "messages": [{"role": "user", "content": prompt}],
        }
        if json_mode:
            payload["format"] = json_schema or "json"
        try:
            async with self._client() as client:
                response = await client.post("/api/chat", json=payload)
                response.raise_for_status()
                return str(response.json()["message"]["content"])
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            raise OllamaError(f"Ollama request failed: {exc}") from exc

    def _client(self):
        if self._http is not None:
            return _BorrowedClient(self._http)
        return httpx.AsyncClient(
            base_url=self.config.ollama_base_url,
            timeout=self.config.ollama_timeout,
        )


class _BorrowedClient:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self.client = client

    async def __aenter__(self) -> httpx.AsyncClient:
        return self.client

    async def __aexit__(self, *_args: Any) -> None:
        return None
