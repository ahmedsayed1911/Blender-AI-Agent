# Component Library

The local component library defines semantic components in Blender meters:

- architecture: floor, wall
- living: sofa, coffee table, side table, rug, floor lamp
- bedroom: bed, nightstand
- office: desk, chair, bookshelf
- coffee shop: counter, cafe table
- shared: ceiling light, camera rig

Each definition contains default and allowed dimensions, anchoring policy,
semantic material roles, generated object roles, collection, style support,
and a controlled bevel recommendation. Components compile into allow-listed
MCP calls such as `create_primitive`, `assign_material`,
`add_bevel_modifier`, and `move_to_collection`.

There is no public “execute component code” Tool. Components contain no
scripts, dynamic imports, arbitrary node graphs, or raw `bpy`. No external
assets are downloaded.

Names are deterministic, for example `Livingroom_Sofa_Base` and
`Office_Desk_Top`. Duplicate generated names are rejected before Blender can
create `.001` suffixes. Shared palette roles produce shared materials instead
of one material per primitive.
