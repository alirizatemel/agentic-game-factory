# Step 11 — character style research and selection

Status: owner selected A — Cozy Chibi on 2026-12-18; the resulting production
character set awaits visual acceptance. The owner reported that
the current faces improved but still lack the quality of professional pixel art.
Avoid additional face-only tweaks until the overall art direction is chosen.

## What the references suggest

- [Derek Yu, Pixel Art Tutorial: Basics](https://derekyu.com/makegames/pixelart.html)
  explains that very small sprites depend on carefully chosen colored shapes
  and on what is omitted, rather than detailed miniature anatomy.
- [Raymond Schlitter, Pixelblog 22: Top Down Character Sprites](https://www.slynyrd.com/blog/2019/10/21/pixelblog-22-top-down-character-sprites)
  addresses tile-relative size, silhouettes, direction/pose consistency and
  the importance of establishing a base before adding animation details.
- [cure, The Pixel Art Tutorial](https://pixeljoint.com/forum/forum_posts.asp?TID=11299)
  describes meaningful connected color clusters, and how unrelated pixels,
  parallel contour bands and inappropriate shading can damage readability.
- [AdamCYounis, Isometric Character Basics](https://www.youtube.com/watch?v=45gueF62t1Q)
  covers pose, faces and shading in isometric sprite design. The chapter
  outline was consulted; the video itself was not viewed.

Apply these principles to an original design, not to reproduce any existing
game sprites or characters. The current sprite has a near-front-facing face
on a nominal diagonal character, a rigid body, heavy outlines and a limited
silhouette. Improving only facial details will not solve those issues.

## Research candidates

Original ImageGen visual study: two fictional studio roles, three directions.
The archived concept is an indexed half-resolution copy of the original
generated concept artwork. The generator extracts the six connected figures,
samples them to a true 32 × 48 frame with hard alpha and 24-color maximum,
and aligns feet to the existing (16, 46) pivot. No paid API key or runtime
image-generation service. The candidates are rough technical conversions,
not final hand-polished sprites and not four-direction animation sets.

| Direction | Strength | Trade-off |
| --- | --- | --- |
| A — Cozy chibi | Larger face stays readable, expressive silhouette | Large hair/head compared with body |
| B — Classic pixel RPG | More adult proportions and natural silhouette | Tiny face loses expression at native size |
| C — Studio miniature | More balanced stance and proportions | Smaller visible face than A |

Recommendation: A or an A/C hybrid with head proportions slightly smaller
than A and a larger face plane than C. Approval should be based on the 1×
view, not only the enlarged concept. Before production: redraw/clean individual
pixels, create eight distinct role bases and matching four directional poses,
validate native pivots and visual perspective, and test in the actual studio.

Open Control Center → Material preview → Character study to compare the
current two role sprites against six candidates at native and 5× size.
The original study remains separate. The selected A direction has since been
implemented in the production atlas; the H-shaped geometry and all runtime
placements remain unchanged. Do not close Step 11 until the owner approves
the new eight-character set.

## Local regeneration

```sh
python assets/factory/art/studies/generate_character_study.py
python assets/factory/art/studies/generate_character_study.py --check
```

Input: `assets/factory/art/studies/character-concept.png`. Output:
`character-study.png` and `character-study.json`. Original research concept
generated with the built-in ImageGen tool, prompt: three original isometric
32×48 adult studio lead/concept artist style variants, compact chibi,
classic miniature RPG, boutique management miniature, solid midnight navy
background, warm limited pixel palette, 3/4 pose, no existing franchise.
These review-only files never enter the production Phaser atlas.


## Selected A production pass

Two original ImageGen sheets provide four roles each in SW front and NE rear
three-quarter poses. The archived, transparent indexed source sheets are
`assets/factory/art/characters/cozy-sheet-a.png` and `cozy-sheet-b.png`.
They are half-resolution indexed copies of the two full-size generated
illustrations (opaque color quantization and transparent background preserved).
The crop bounds and visually selected sampling phases are recorded in
`cozy-crops.json`. `generate_cozy.py` samples the silhouettes into exact
32 × 48 hard-alpha frames, limits the palette to 32 colors per pose, aligns
the feet at y=46, and performs small smile-cluster cleanup using existing
colors. The complementary SE/NW views are horizontal mirrors of SW/NE,
not independently rendered turns; asymmetrical details and shading mirror
too. The sole exception is the studio lead SE mouth: two pixels were
softened after reflection at the owner’s request, leaving SW untouched.
These are idle poses, not movement animation.

Prompt set (built-in ImageGen with reference `character-concept.png`):
use only the left A style, four evenly spaced columns, two rows, original
isometric 32×48-level Cozy Chibi adults, oversized rounded head, short
torso and legs, natural eyes/small smile, distinct hair silhouette, matching
identity and clothing across front-down-left and rear-up-right viewpoints,
transparent padding and no labels. Sheet A roles: studio lead, dark-haired
coder with glasses, auburn-bob designer, silver-haired producer with glasses.
Sheet B roles: headphone sound designer, curly-haired QA, bun-haired concept
artist, cap-and-beard build specialist. Both use the original studio palette
of navy, teal, olive, ochre, warm brown and cream rather than existing game
characters. Source illustrations were generated with the built-in tool, not
a billed external API. Output is `cozy-characters.png` and
`cozy-characters.json`, consumed by the existing material generator.

```sh
python assets/factory/art/characters/generate_cozy.py --check
python assets/factory/art/generate_materials.py --check
```

Review all 32 production poses at Material preview → Character base (1× and
5×), then Studio scene with labels hidden and zoomed. The other 42 original
sprites, their coordinates/pivots and the canonical Tiled plan are unchanged.
