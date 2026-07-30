# Installation — Blender AI Agent

## Requirements

- **Blender** 4.2+ (designed for Blender 5.x; uses stable `bpy` APIs)
- **Python 3.11+** for monorepo unit tests / MCP host outside Blender

The add-on uses Blender’s bundled Python for UI + `bpy`. Milestone UI
does not need `pip install` inside Blender.

## Layout required by the architecture

Canonical code lives in `core/`. The add-on bootstraps `sys.path` so
sibling `core` is importable:

```
Blender-AI-Agent/          (or any parent folder)
├── blender_addon/         ← Blender add-on package
└── core/                  ← required sibling package
```

### Option A — Development (recommended)

1. Keep the monorepo as cloned.
2. In Blender: **Edit → Preferences → Add-ons → Install from Disk**
3. Select the **`blender_addon`** folder.
4. Ensure Blender can see the parent (bootstrap inserts the monorepo root
   when `core/` sits next to `blender_addon/`).

If Blender copies the add-on into its user addons directory **without**
`core`, either:

- Install a junction/symlink of the whole repo, or
- Copy **both** `blender_addon` and `core` so they remain siblings under
  a parent that bootstrap can find, or
- Add the monorepo root to Blender’s scripts path.

### Option B — Zip install

Zip a parent folder that contains **both** packages:

```
blender_ai_agent_bundle/
  blender_addon/
  core/
```

Install `blender_addon` from that tree (or point Blender at the bundle
root scripts path). Bootstrap resolves `../core`.

## Use Get Scene Info

1. Open a **3D Viewport**.
2. Press **N** → tab **AI Agent**.
3. Click **Get Scene Info**.
4. Read JSON via **Window → Toggle System Console** (Windows) or a
   terminal-started Blender (macOS/Linux).

## Monorepo tests

```bash
cd Blender-AI-Agent
pip install -r requirements.txt   # optional; stdlib unittest works
python -m unittest discover -s tests -v
```

## Milestone 2 runtime

Install dependencies only in the external normal-Python environment:

```powershell
python -m pip install -r requirements.txt
```

Enable the Blender add-on, then run:

```powershell
python -m mcp_client.smoke --tool scene_info
python run_demo.py "What objects are in the current Blender scene?"
```

Factory-startup bridge validation:

```powershell
& "<BLENDER_EXE>" --background --factory-startup --python "tests/blender/run_bridge_runtime.py"
```

To develop the optional local model viewer:

```powershell
cd web_viewer
npm install
npm run dev
```

No JavaScript dependency is loaded inside Blender.

The complete Studio uses a separate port:

```powershell
cd web_studio
npm install
npm run dev
```

Open `http://127.0.0.1:5174`.

## MCP server status CLI

```bash
python -m mcp_server.server
```

Prints discovered tools (from `ToolRegistry` metadata) and exits.

## Safe design runtime

The external environment owns FastMCP, Ollama, `httpx`, and `jsonschema`;
Blender's bundled Python needs none of them. After enabling the add-on:

```powershell
python -m mcp_client.smoke --tool scene_info
python run_design_demo.py "Create a simple modern room"
python run_design_demo.py "Create and render a polished room" --yes --render-preview
```

Preview output defaults to `artifacts/previews/`. Configure only a
project-relative directory with `BAA_PREVIEW_OUTPUT_DIR`.
Networking remains disabled unless `BLENDER_AI_AGENT_MCP=1` is set and
FastMCP is installed — still no live Blender link until a later milestone.
# Milestone 4

No Blender-side dependency was added. Design intelligence runs in the normal
Python process and uses only the existing Ollama, MCP, and socket bridge
runtime. Start Blender and the MCP path exactly as before, then add
`--intelligent` to `run_design_demo.py`.
