# Step 11 — character style research and selection

Status: review-only, no production sprite replacement. The owner reported that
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
The production atlas, H-shaped geometry and all runtime placements remain
unchanged. Do not close Step 11 until the owner approves the new design.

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
