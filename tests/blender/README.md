# Blender integration tests

These tests must run with Blender's bundled Python. They are intentionally
excluded from normal pytest discovery.

```powershell
& "<BLENDER_EXECUTABLE>" --background --factory-startup --python "tests/blender/validate_read_only.py"
```

The validator imports the add-on, exercises `register()` / `unregister()`,
builds the composition root, inspects the factory scene through the typed tool
and `LocalBridge`, validates the payload, and verifies that scene state did not
change. It neither saves a `.blend` file nor changes Blender preferences.
