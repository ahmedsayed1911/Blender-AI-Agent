"""Hard safety limits for general composition.

Every limit is enforced before any Blender mutation. They sit below the
existing blueprint (64 nodes), object (80), and geometry operation (160)
ceilings so a general object can never outgrow the controlled pipeline.
"""

MAX_COMPONENTS = 56
MAX_DEPTH = 6
MAX_REPEAT = 12
MAX_CHAIN_SEGMENTS = 8
MAX_STACK_SECTIONS = 6
MAX_RADIAL_COUNT = 12
MAX_SYMMETRY_EXPANSIONS = 16
MAX_PATTERN_REQUESTS = 24
MAX_GEOMETRY_OPERATIONS = 120
MAX_ESTIMATED_VERTICES = 200_000
MAX_ESTIMATED_FACES = 200_000
MAX_RELATIVE_DIMENSION = 4.0
MIN_RELATIVE_DIMENSION = 0.004
