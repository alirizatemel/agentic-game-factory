# Control Center — Step 13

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
point. Eight doors start open and eight closed, preserving the approved initial scene. Step 13 makes all 16 interactive.
Offline mock character poses are muted; they do not signal actual presence.

Click an office, its label, or a directory item to inspect it and highlight
the corresponding room. Director Review and Infrastructure are selectable
shared rooms rather than agent roles. Click the visible pixels of a door
to toggle its state, or use the **Open door / Close door** button in the room
panel. The same local state updates both scene and controls. Doors have no
relationship to actual activity, and reload restores the original states.
Step 12 camera controls:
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
category filters and eight grouped character bases. The review-only **Character study** filter compares three original alternative styles to two existing roles at 1× and 5×; the selected A style is integrated and approved. Step 13 adds a tested logical navigation graph; no moving agents, runtime
walking collision, lighting/weather or live backend integration yet. No provider calls or hosted CI.

Step 07: owner ran tests (3 passed), typecheck and production build on Windows;
lockfile is on main. Step 08: owner accepted the local visual check.
Step 09: owner accepted the local visual check. Step 10: owner approved revision 4; Step 11: owner approved the furnished scene and Cozy Chibi A set after the final Studio lead SE smile refinement. Step 12: owner approved camera navigation on 2026-12-19. Step 13 awaits owner acceptance.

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

### Room and door acceptance checklist (Step 13)

- Open and close a door by clicking its visible leaf or frame. Inspect at
  a larger camera zoom if necessary. An open aperture is transparent and
  does not behave as an invisible button; foreground opaque objects win.
- Select any office or either shared room from the map or directory. Toggle
  its corridor door in the panel with the mouse or keyboard. The scene
  immediately swaps the approved atlas frame at the exact original pivot.
- Drag from a door or pinch around it; no state change or room selection.
  Switch to Material preview and back; local door state remains. Reload
  restores the approved eight-open/eight-closed initial state.
- No role, job status, room geometry, sprite image, or agent position is
  changed by the door interaction. The panel is read-only except local door
  state. There is no persistence, animation, autonomous action, or cost.

`scene/navigation.ts` exposes deterministic four-neighbor route planning
from the Tiled walkability layer, canonical inside/outside portal pairs,
current door states, and the one-cell furniture footprints. Closed or
unknown doors block crossing in both directions; adjacent office walls,
garden cells, gaps, and occupied furniture cells are never shortcuts.
All 16 walk anchors can reach one another when doors are open. The planner
is an independently tested foundation for Step 14, not yet a moving-agent
controller; agents themselves are not collision obstacles.

Verified in headless Chromium: all 16 directory panels and reversible door
controls, a direct closed-leaf/open-jamb click with frame swap, drag
suppression, room floor selection, Escape, zoom and view switching. A
mobile emulation additionally verified pinch without toggling a door,
room/door touch controls and fit reset. No page errors. Owner Windows
visual acceptance remains pending.
