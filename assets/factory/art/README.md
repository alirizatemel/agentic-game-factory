# Studio materials — Step 11 Cozy Chibi A

Original native-resolution pixel-art atlas, approved by the product owner
on 2026-12-18 (revision 4 for floors, walls, furniture). The owner selected
Cozy Chibi A; the owner approved the full character set on 2026-12-18. Environment
art uses original drawing code; characters use original ImageGen concept
sheets normalized to native pixel sprites. No third-party artwork or paid image API.
The repository MIT license covers the source code and output; the manifest
records license, provenance, frame rectangles, native pivots and checksums.

## Review and integration

- `studio-materials.png`: transparent RGBA 512 × 636 atlas, 74 isolated sprites.
- `studio-materials.json`: review manifest, asset IDs, groups, footprint,
  orientation, native pixel pivots and SHA-256 checksums.
- `studio-materials.phaser.json`: Phaser JSON-hash atlas with matching frame
  coordinates and normalized pivots; preloaded in Step 10 for compatibility.
- `generate_materials.py`: original drawing source.

The control center **Material preview** view shows every sprite at native 1×
or exact nearest-neighbor 2×/3× scale (5× in the Character base filter), with optional checkerboard transparency.
The original Tiled geometry is unchanged. Step 11 places these approved
materials in the static studio scene.

Thirteen 64×32 floors (office, hall, review, infrastructure, grass, gravel,
parquet, checker ceramic, carpet, concrete, paver, pool and flower bed);
two orientations each of full walls, open and closed doors, window walls
and matching white window-effect masks; nineteen furniture/equipment sprites;
eight distinct character bases, each with four directional poses (32×48,
feet anchored; 32 character sprites in total). The masks are
white by design: their alpha will clip weather/exterior effects in a later
step. Character bases are reusable sprites, not animations or final agent assignments.

Revision 2 retains every original floor/furniture pixel hash and adds seven
floor types and eleven equipment/garden props. Front-facing characters have
distinct brows, sclera, pupils, noses and mouths; NE/NW remain rear-facing.
The X/Y wall assets have a common 64px wall height, shared 72×88 canvas and
matching pivots within each orientation. A 90-degree open leaf projects beyond
the jamb; the aperture is clear, and the frame/lintel renders in front. Door portal geometry and room footprints remain governed by
the approved Tiled map, not the art's visible silhouette. No collision, room
composition, animation, depth/occlusion or atmosphere changes are included.

Revision 3 retains all 13 floor and 10 wall/door/window sprites and the
original neutral character pixels. Seven additional character bases use
different hairstyles, skin palettes, clothing and accessories. All bases
share the same anchor and frame dimensions. In the equipment set, the
chair has caster supports, the desk/board/shelf/server frames have enough
headroom, the lamp has a tapered shade, the sofa has a cushion, and audio,
coffee and drafting stations have clearer controls and physical support.
Five tall props use 64×72 canvases with (32,56) base pivots instead of
64×64/(32,48); their logical footprints remain unchanged. The material
review allows filtering categories and groups the four poses per base.

Revision 4 refines exactly 21 sprites: the 16 front-facing poses have
softer brows, smaller eyes with a warm catchlight and gently curved smiles;
the four open/closed door views use a shared oak leaf with smoked glass,
brass hardware, a raised casing and a matching threshold. The audio
workstation now has a DAW waveform display, stereo nearfield monitors and
a six-channel mixer with knobs and faders. Its 64×72 canvas has a (32,56)
pivot; its logical footprint is unchanged. The remaining 53 sprite pixel
hashes match revision 3. Rear views are unchanged, and the studio layout
and runtime state remain untouched.

Step 11 face-only revision replaces the facial pixels in the eight SE/SW
character pairs with a continuous face plane, two aligned dark eyes, a small
closed smile, simpler shadow clusters and lighter geometry for glasses and
beard. The other 58 frame hashes, including 16 rear poses and all architecture,
floors and equipment, exactly match the approved revision 4. Frame dimensions,
pivots, character roles, clothing/body and the H-shaped composition are unchanged.
The 16 front-facing poses from the earlier face-only revision were superseded
by the subsequently approved Cozy Chibi A set.

Step 11 Cozy Chibi A supersedes the earlier face-only revision. All 32
character sprites are replaced while the other 42 sprites match the
owner-approved pixels. Front/rear sources are independently generated,
with horizontal reflections for the complementary diagonals (studio lead SE
has a two-pixel mouth-only refinement; SW is unchanged). The exact
32×48 frame dimensions, IDs, feet anchors and room placements are unchanged.
See [character style research and provenance](../../../docs/design/character-style-study.md).
The old research alternatives remain visible for comparison only.

## Regeneration (optional)

Normal application operation and npm tests do not require Python/Pillow.
The art source can be regenerated in Python 3.11+ with Pillow 13.0.0
(the authoring version; install into an isolated virtual environment):

```sh
python -m pip install Pillow==13.0.0
python assets/factory/art/characters/generate_cozy.py --check
python assets/factory/art/generate_materials.py
python assets/factory/art/generate_materials.py --check
```

Node tests decode the RGBA PNG, verify hard alpha, 2px transparent gutters,
non-overlapping frames, per-frame and sheet hashes, and compatible door/wall
pivots. Regression tests also check retained artwork hashes, clear door
apertures, unchanged lintels, front-facing eye and smile pixels, distinct character
profiles and unclipped furniture silhouettes. The source generator
has no external inputs.

## Step 14 motion atlas

`characters/generate_motion.py` uses the approved native Cozy Chibi bases
to produce separate `cozy-motion.png`, `cozy-motion.json` and
`cozy-motion.phaser.json`. Original atlas artwork/coordinates are untouched.
416 32×48 cels: eight roles × four orientations × (2 idle + 3 work + 8 walk).
The revised walk uses the authored native-pixel `walk_rig.py` hip, knee, and
ankle paths (contact, down, passing and up for each leg), rigid shoe shapes,
restrained opposing sleeves, wider pant/shoe clusters and a compact stride.
The head and shoulders remain anchored in all walking cels; the feet pivot
remains (16,46). Original
160 idle/work cels are unchanged.
Idle breath is a one-pixel upper-body shift; work uses small outer sleeve
gestures. No anti-aliasing, new palette colors, independent face drawings,
paid calls, or runtime image synthesis. Existing SW/NW reflected source
poses retain their established asymmetry policy.

```sh
python assets/factory/art/characters/generate_motion.py
python assets/factory/art/characters/generate_motion.py --check
```
