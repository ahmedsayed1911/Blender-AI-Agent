# Deterministic Layout Rules

Layouts use a two-dimensional floor footprint before Blender execution.
Room-type strategies place a primary component first and secondary components
relative to it:

- living room: sofa at the main wall, table in front, rug beneath the zone
- bedroom: bed at the main wall, nightstand beside it
- office: desk near the wall, chair in front, bookshelf on a side wall
- coffee shop: counter along a wall, table/chair zone, open service path

Validation checks usable room bounds, physical overlap, entrance/open-floor
space, requested-component coverage, material-role availability, and a
configurable primary walkway (0.8 m by default). Rugs, lights, walls, and the
floor use separate semantic layers and are not treated as furniture
collisions.

The explainable score averages:

- fit
- overlap
- clearance
- style-role consistency
- requested-component coverage
- composition readiness

It is called a layout-quality or design-rule-compliance score. It is not an
opaque ML score and does not claim artistic or regulatory quality.

## Proportion and composition thresholds

Living-room tables are repaired to 45–75% of sofa width, no more than 60% of
sofa depth, and no higher than 0.46 m. A desk may use at most 12% of usable
room area. Individual physical components may use at most 18%, the combined
furniture zone at most 45%, and the default primary walkway remains 0.8 m.

Camera candidates include centered, left/right three-quarter, and elevated
left/right views from the open side. Pure pinhole projection scores primary
coverage, projected overlap, foreground dominance, screen balance, and
occlusion. Living-room and office candidates require at least 75 points.
Failed ratios and placement rules receive bounded deterministic repair attempts
before any MCP mutation and every repair is included in the quality report.

Relevant environment controls include `BAA_MINIMUM_WALKWAY`,
`BAA_LAYOUT_TOLERANCE`, `BAA_MAX_COMPONENTS`, and
`BAA_MAX_GENERATED_OBJECTS`. The current ratio/occupancy ceilings are safe
built-in policy constants; future configuration must remain bounded.
