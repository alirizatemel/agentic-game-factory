# Step 10 — candidate studio materials

Original native-resolution pixel-art atlas, awaiting product-owner visual
approval. It is generated from original drawing code (AI-assisted) rather than
downsampling a concept illustration. No third-party artwork or paid image API.
The repository MIT license covers the source code and output; the manifest
records license, provenance, frame rectangles, native pivots and checksums.

## Review and integration

- `studio-materials.png`: transparent RGBA 512 × 304 atlas, 28 isolated sprites.
- `studio-materials.json`: review manifest, asset IDs, groups, footprint,
  orientation, native pixel pivots and SHA-256 checksums.
- `studio-materials.phaser.json`: Phaser JSON-hash atlas with matching frame
  coordinates and normalized pivots; preloaded in Step 10 for compatibility.
- `generate_materials.py`: original drawing source.

The control center **Material preview** view shows every sprite at native 1×
or exact nearest-neighbor 2× scale, with optional checkerboard transparency.
The existing H-shaped Tiled schematic stays unchanged until the composition
step; the atlas is not yet placed in the studio.

Six 64×32 floors (office, hall, review, infrastructure, grass, gravel);
two orientations each of full walls, open and closed doors, window walls
and matching white window-effect masks; eight furniture/equipment sprites;
four directional base character poses (32×48, feet anchored). The masks are
white by design: their alpha will clip weather/exterior effects in a later
step. The character poses are not animation frames or individual agent art.

The X/Y wall assets have a common 64px wall height and matching pivots within
each orientation. Door portal geometry and room footprints remain governed by
the approved Tiled map, not the art's visible silhouette. No collision, room
composition, animation, depth/occlusion or atmosphere changes are included.

## Regeneration (optional)

Normal application operation and npm tests do not require Python/Pillow.
The art source can be regenerated in Python 3.11+ with Pillow 13.0.0
(the authoring version; install into an isolated virtual environment):

```sh
python -m pip install Pillow==13.0.0
python assets/factory/art/generate_materials.py
python assets/factory/art/generate_materials.py --check
```

Node tests decode the RGBA PNG, verify hard alpha, 2px transparent gutters,
non-overlapping frames, per-frame and sheet hashes, and compatible door/wall
pivots. The source generator has no external inputs.
