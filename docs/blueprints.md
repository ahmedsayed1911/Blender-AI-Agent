# Blueprints and component graphs

`GenerationBlueprint` describes semantic content without Blender operations.
Its directed `ComponentGraph` has exactly one root, unique deterministic IDs,
valid parents, no cycles, bounded nodes/objects, finite positive dimensions,
and allowlisted construction strategies.

Attachment, grounding, bilateral proportions, required semantic parts, and
generated-name ownership are validated before compilation.

The desk-lamp graph is:

```text
base
|-- lower_arm
|   `-- joint
|       `-- upper_arm
|           `-- shade
|               `-- bulb_housing
`-- cable_hint
```

The creature graph roots at `torso` and includes neck/head/jaw, four paired
legs, tail, paired eyes and horns, and dorsal spines.
