# Control Center — Step 12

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
selected office is highlighted. Step 12 camera controls:
- Mouse wheel over the map zooms toward the pointer; drag to pan.
- Touch: drag with one finger, pinch with two to zoom around their midpoint.
- Buttons **− / +** zoom about the viewport center; **Fit view** restores the
  whole studio. The percentage is native sprite scale (100% = 1:1).
- Focus the map and use arrow keys to pan, +/− to zoom, Home or 0 to fit.
  Browser Ctrl/Meta zoom shortcuts remain available.
- Zoom is bounded between fit and 200%; panning is limited to the studio.
  Fit follows viewport resizing, and a zoomed view preserves its native
  scale and center where bounds allow. A drag or pinch never selects an office.
- Toggle **Room labels** for an unobstructed art inspection.

**Material preview** remains available at 1×/2×/3× (5× in the character filter), with transparency grid,
category filters and eight grouped character bases. The review-only **Character study** filter compares three original alternative styles to two existing roles at 1× and 5×; the selected A style is integrated and approved. No animation, actual
furniture collision, portal-aware routing, lighting/weather or live backend
integration yet. No provider calls or hosted CI.

Step 07: owner ran tests (3 passed), typecheck and production build on Windows;
lockfile is on main. Step 08: owner accepted the local visual check.
Step 09: owner accepted the local visual check. Step 10: owner approved revision 4; Step 11: owner approved the furnished scene and Cozy Chibi A set after the final Studio lead SE smile refinement. Step 12 awaits owner acceptance.

See [map generation and layers](../../assets/factory/README.md).

See [material atlas and provenance](../../assets/factory/art/README.md).

### Camera acceptance checklist (Step 12)

1. Fit the whole studio, zoom in/out with buttons and wheel, and check the
   zoom level and the min/max button states.
2. Zoom around a room with the pointer, drag across the studio (also release
   outside the canvas), then click an office to open details. Dragging must
   not open details. At the edges, the view clamps to the map.
3. Focus the map and try arrow keys, +, − and Home/0. Resize while fitted and
   while zoomed; the latter should keep its view when possible.
4. On a touch device, pinch to zoom and drag; neither should select a room.
   Tap a room to inspect it. Fit view restores the entire layout.
5. Switch to Material preview and back; check the scene and approved
   character images are unchanged. Run the local tests and production build.

Camera transforms and gesture state are independent of Phaser and exercised
by `tests/camera.test.mjs`. The actual Chromium scene was also smoke-tested
with mouse, keyboard, responsive resize, selection, view switching and
emulated two-finger touch. Physical-device and Windows visual acceptance
remain with the owner.
