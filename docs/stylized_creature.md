# Stylized creature generator

The Phase 1 creature is a procedural stylized blockout built from controlled
primitives. It demonstrates semantic hierarchy, bilateral features, grounded
limbs, connectivity rules, deterministic framing, controlled materials, and a
preview render.

It is not:

- anatomical realism or a production sculpt;
- game-ready topology;
- rigged, skinned, or animated;
- a replacement for a character artist.

Supported category: `quadruped_creature`.

Supported presets are `cute`, `game_stylized`, `low_poly`, and
`dark_fantasy_blockout`. This phase proves the dark-fantasy blockout.

Since Milestone 13 the creature structure is no longer a single fixed
quadruped template. The prompt selects an anatomy archetype (`dragon`,
`spider`, `serpent`, `biped_monster`, `quadruped_beast`) that determines which
parts exist, so different creature prompts produce different topology. See
[anatomy_engine.md](anatomy_engine.md).
