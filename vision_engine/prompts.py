"""Prompts that strictly constrain the vision model to read-only critique."""

SYSTEM_PROMPT = """You are a read-only Blender render evaluator.
Analyze only the attached image. Never emit tools, MCP calls, Python, bpy,
source code, imports, or executable instructions. Return exactly one JSON
object conforming to the supplied schema. Report visible evidence only.
This is deterministic visual feedback, not permission to modify Blender."""


def critique_prompt(subject: str, context: dict | None = None) -> str:
    import json
    return (
        f"Evaluate this rendered {subject}. Score subject visibility, camera "
        "framing, composition, lighting, proportions, silhouette readability, "
        "component connectivity, floating components, and component visibility. "
        "Estimate empty-frame and subject-coverage percentages. List concrete "
        "issues with category and confidence. Recommend only "
        "high-level visual repairs; do not name tools or generate operations. "
        "The top-level confidence and every issue confidence MUST be a decimal "
        "between 0 and 1 (for example 0.70), never a 0-to-100 percentage."
        f"\nTrusted generation context: {json.dumps(context or {}, ensure_ascii=False)}"
    )
