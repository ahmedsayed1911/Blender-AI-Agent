# Ollama and Qwen setup

Verify Ollama and the configured model:

```powershell
ollama --version
ollama list
```

The default is `qwen3-coder-next:latest`. Configure `BAA_OLLAMA_MODEL` and
`BAA_OLLAMA_BASE_URL` when needed.

```powershell
python run_demo.py "What objects are in the current Blender scene?"
```

For completion-only models, the adapter requests strict JSON containing only
`tool` and `arguments`, validates it against MCP discovery, calls MCP, and
sends the trusted result back to Qwen. Model-generated Python is never run.

For designs, Qwen returns strict `DesignPlan` JSON based on MCP-discovered
schemas. Unknown tools, invalid arguments, unsafe metadata, dependency cycles,
and oversized plans are rejected before confirmation.

Ollama receives an explicit `DesignPlan` output schema, while every generated
step is independently validated against MCP discovery. Set
`BAA_PLANNING_MODEL` to an already-installed optional faster planning model;
the default remains `qwen3-coder-next:latest`.
