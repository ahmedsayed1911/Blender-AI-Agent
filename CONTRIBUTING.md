# Contributing

Thanks for your interest in Blender AI Agent.

## Development principles

- Preserve the controlled tool boundary around Blender mutation.
- Prefer reusable semantic systems over noun-specific generators.
- Keep Vision read-only.
- Add deterministic validation for new geometry or motion behavior.
- Do not introduce arbitrary model-generated Python, unrestricted `bpy`, arbitrary paths, or unbounded media-processing arguments.
- Keep generated artifacts, model weights, caches, and local runtime databases out of Git.

## Before opening a change

Run:

```powershell
python -m pytest -q
python -m unittest discover -s tests -v
```

For Web Studio changes:

```powershell
cd web_studio
npm.cmd run test
npm.cmd run build
```

Run relevant Blender validators for Blender-side behavior.
