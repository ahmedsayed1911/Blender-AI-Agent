"""
Project-wide constants for Blender AI Agent.

Keep identifiers stable: the Blender add-on, MCP tool names, and
documentation all reference these values.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Project identity
# ---------------------------------------------------------------------------

PROJECT_NAME: str = "Blender AI Agent"
PROJECT_SLUG: str = "blender-ai-agent"
PROJECT_VERSION: str = "0.1.0"
PROJECT_DESCRIPTION: str = (
    "Local LLM control of Blender via the Model Context Protocol (MCP)."
)

# ---------------------------------------------------------------------------
# Blender add-on identity
# ---------------------------------------------------------------------------

ADDON_NAME: str = "AI Agent"
ADDON_BL_IDNAME: str = "blender_ai_agent"
ADDON_CATEGORY: str = "AI Agent"
ADDON_PANEL_LABEL: str = "AI Agent"

# Blender operator / panel bl_idname prefixes (must stay unique in bpy)
OPERATOR_PREFIX: str = "ai_agent"
PANEL_PREFIX: str = "AI_AGENT_PT"

# ---------------------------------------------------------------------------
# Tool identifiers (MCP + local tool registry share these names)
# ---------------------------------------------------------------------------

TOOL_GET_SCENE_INFO: str = "get_scene_info"
TOOL_SCENE_INFO: str = "scene_info"

# ---------------------------------------------------------------------------
# Defaults for future MCP / Ollama integration (not used in milestone 1)
# ---------------------------------------------------------------------------

DEFAULT_MCP_HOST: str = "127.0.0.1"
DEFAULT_MCP_PORT: int = 8765
DEFAULT_OLLAMA_HOST: str = "http://127.0.0.1:11434"
DEFAULT_OLLAMA_MODEL: str = "qwen3-coder-next:80b"

# ---------------------------------------------------------------------------
# JSON / serialization
# ---------------------------------------------------------------------------

JSON_INDENT: int = 2
JSON_ENSURE_ASCII: bool = False
