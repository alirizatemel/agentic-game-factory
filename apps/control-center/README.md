# Control Center — Step 11

Vue 3 + TypeScript + Vite and Phaser 4.3.0. Node 22.12+ and npm.
From this directory:

```sh
npm ci
npm test
npm run typecheck
npm run build
npm run dev
```

Open the localhost URL printed by Vite. The interactive studio composes the approved native-pixel atlas in Phaser
from the [generated Tiled map](../../assets/factory/factory-studio.tmj) and
canonical [35 × 23 fixed planning map](../../assets/factory/factory-floor-plan.json).
16 rooms (14 agent offices, review and infrastructure), the same 16 door
portals, window runs, two gardens and connected hallways. The original
Tiled tile layers remain the authoritative logical geometry, not the visual
texture source. All 775 occupied cells use original floor sprites.

Step 11 uses role-specific desks/equipment, static character poses, a Zen
gravel/pool garden, and a green garden with a paved path and flower borders.
Back walls and full-height door/window sprites use the atlas; shared and
foreground solid walls are 12px cutaways, so the rooms stay readable. One
physical segment per boundary; sprites are sorted by their ground-contact
point. Eight doors are open and eight closed, as static art choices only.
Offline mock character poses are muted; they do not signal actual presence.

Click an agent office or directory item to open its Vue detail panel; the
selected office is highlighted. Drag or use arrow keys to pan when zoomed;
camera buttons zoom and restore the fitted view. Toggle **Room labels** for
an unobstructed art inspection. Resizing refits the map.

**Material preview** remains available at 1×/2×/3× (5× in the character filter), with transparency grid,
category filters and eight grouped character bases. The review-only **Character study** filter compares three original alternative styles to two existing roles at 1× and 5×; the selected A style is integrated in the studio and awaits visual approval of the completed set. No animation, actual
furniture collision, portal-aware routing, lighting/weather or live backend
integration yet. No provider calls or hosted CI.

Step 07: owner ran tests (3 passed), typecheck and production build on Windows;
lockfile is on main. Step 08: owner accepted the local visual check.
Step 09: owner accepted the local visual check. Step 10: owner approved revision 4; Step 11 awaits visual acceptance, including the full Cozy Chibi A character set.
The final acceptance check is local Windows browser verification.

See [map generation and layers](../../assets/factory/README.md).

See [material atlas and provenance](../../assets/factory/art/README.md).
