# Integration tests

Cross-layer tests that do not require Blender belong here. They run with the
normal Python interpreter and use injected/fake backends rather than `bpy`.

The existing bridge, dependency-injection, and MCP service tests remain in
`tests/` so current `unittest` and pytest discovery commands keep working.
