# Turntable and Camera Orbit

`turntable_360` rotates only revision-owned subject objects around their
validated combined pivot. `camera_orbit` and `product_reveal` instead move the
approved active camera around owned subject bounds and keep a stable target.
The selected preset is compiled into strict MCP calls; callers cannot provide
keyframes, data paths, interpolation expressions, or Blender operations.

Duration, FPS, frame count, target count, orbit radius, elevation, and angle
are bounded by configuration. First and final poses are compatible for looping,
and the Blender validator samples the start, middle, and final transforms.
Factory and unrelated objects are never animation targets.

Request `mp4_turntable` with `animation_preset=turntable_360`,
`camera_orbit`, or `product_reveal`. Video output still requires the normal job
confirmation unless explicit auto-confirm was selected.
