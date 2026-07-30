# Controlled Creature Idle

`creature_idle` is a short, looping, object-level preview. It may apply bounded
torso breathing, head motion, tail sway, jaw motion, and small head-detail
orientation changes only to objects owned by the active revision.

It does not create an armature, skinning, skeletal deformation, locomotion,
drivers, arbitrary F-curves, or vertex animation. The first and final pose are
the same, motion magnitudes are validated, and mixed-revision or unowned
targets are rejected before Blender mutation.

Request `mp4_animation` with `animation_preset=creature_idle`. The generated
MP4, thumbnail, animation plan, and sanitized metadata belong to the immutable
revision alongside its PNG and GLB.
