# Generator plugin guide

A generator is an injected object registered with `GeneratorRegistry`. It
declares its domain, version, supported categories/styles/features,
limitations, required safe Tools, and maximum complexity.

It implements:

- `build_blueprint(intent)`
- `validate_blueprint(blueprint)`
- `compile_plan(blueprint)`

Duplicate domains are rejected. Plugins are not global singletons. Compilation
must return the existing typed `DesignPlan` and may reference only discovered,
confirmed Tools. Construction strategies are allowlisted data values:
`cube`, `sphere`, and `cylinder`.

Adding arbitrary callables, imports, source text, Blender operators, shader
graphs, or Geometry Nodes is prohibited.
