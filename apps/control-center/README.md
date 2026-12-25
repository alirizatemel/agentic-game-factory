# Control Center — Step 17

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

Step 11 uses role-specific desks/equipment, approved character bases, a Zen
gravel/pool garden, and a green garden with a paved path and flower borders.
Back walls and full-height door/window sprites use the atlas; shared and
foreground solid walls are 12px cutaways, so the rooms stay readable. One
physical segment per boundary; sprites are sorted by their ground-contact
point. Eight doors start open and eight closed, preserving the approved initial scene. Step 13 makes all 16 interactive.
Offline mock character poses are muted and static (except when explicitly chosen for the local walking demo); they do not signal actual presence.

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
category filters and eight grouped character bases. The review-only **Character study** filter compares three original alternative styles to two existing roles at 1× and 5×; the selected A style is integrated and approved. Step 14 adds local character animation and a single-agent demo walker over the tested logical navigation graph; no real agent movement or live backend integration yet. Step 15 adds local-clock and fixture lighting. Step 16 adds optional city weather and offline atmospheric previews. No paid provider calls or hosted CI.

Step 07: owner ran tests (3 passed), typecheck and production build on Windows;
lockfile is on main. Step 08: owner accepted the local visual check.
Step 09: owner accepted the local visual check. Step 10: owner approved revision 4; Step 11: owner approved the furnished scene and Cozy Chibi A set after the final Studio lead SE smile refinement. Step 12: owner approved camera navigation on 2026-12-19. Step 13: owner approved room and door interactions on 2026-12-19. Step 14: owner approved the compact walk revision on 2026-12-19. Step 15: owner approved local-clock and local fixture lighting on 2026-12-19. Step 16: owner approved outdoor snow and anchored storm effects on 2026-12-19. Step 17: owner approved production, success and risk effects on 2026-12-25. Phase 2 is complete.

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
All 16 walk anchors can reach one another when doors are open. The planner is used by Step 14 for the explicitly triggered local walking demo; the other stationary agent cells are blocked for that route.

Verified in headless Chromium: all 16 directory panels and reversible door
controls, a direct closed-leaf/open-jamb click with frame swap, drag
suppression, room floor selection, Escape, zoom and view switching. A
mobile emulation additionally verified pinch without toggling a door,
room/door touch controls and fit reset. No page errors. Owner Windows
visual acceptance recorded for Step 13.

### Character animation and walking demo (Step 14)

- **Material preview → Character animation** lets you inspect all eight
  characters, four directions and idle/work/walk cels at 5×; pause or pick
  any individual frame. The separate 32×48 motion atlas contains 416 cels
  (2 idle, 3 work, 8 walk per direction). Approved source cels, face pixels
  and material atlas are unchanged. Work gestures are restrained standing
  poses, not detailed seated typing or hand/tool interaction.
- The scene animates mock working agents facing their workstation, other
  non-offline agents idle, and keeps offline poses still. Use **Animation**
  to disable motion. Initial state respects browser/OS reduced-motion
  preference; the user may explicitly enable it. Motion pauses when the
  material gallery is visible.
- Choose an agent office → **Demo walk to review & back**. Open its door
  and the Director Review door first if needed. The agent walks from its
  exact approved home cell to the review walk anchor, pauses, and returns.
  The demo is manual, not a simulated job or approval. It reserves both
  portal doors until completion, ignores attempted closure, and avoids
  other stationary agent cells, all furniture, walls, and gardens.
- One demo at a time; **Stop demo** or disabling Animation resets the
  agent to the approved home position and releases doors. The normal
  camera remains user-controlled. No automatic walking for job statuses.
- Direction and depth follow the logical foot position each step;
  transparent-pixel room/character/door hit testing follows the moving
  sprite. No multi-agent dynamic collision, live handoffs, or persistent
  activity. Walks are grid-based, not continuous physics.

Run `npm test` and `npm run build`. The motion Cels are reproducible with
`python assets/factory/art/characters/generate_motion.py --check` from the repo
root (Pillow authoring tool only; ordinary app users do not need it).

Headless Chromium verification passed: reduced-motion default, blocked closed
door, opened door and full walking round trip, reserved door controls,
stop/reset, animation gallery direction/mode/play/pause/frame selection, and
no browser page errors. Owner approved the final compact, stable eight-cel walk (Step 14).

#### Walk revision — articulated knees

Owner rejected the first four-cel walk because the knees stayed rigid.
The replacement eight-cel gait uses separately posed hip, knee and ankle
joints, contact/down/passing/up phases for each leg, opposing sleeve
motion. After feedback on jitter and narrow, widely splayed legs, the head
and shoulders now stay at identical pixel coordinates throughout the walk,
with less sleeve travel, wider trousers/shoes, and a compact 15-pixel
maximum lower-body silhouette. The original idle and work cels are byte-identical.
The preview includes half-speed playback and individual gait-phase labels.
Each 80 ms contact phase moves the character 1 native horizontal pixel
(0.5 vertical pixel), matching the compact planted-leg arc. A tile takes
2.56 seconds. World-space position is interpolated without pre-rounding;
Phaser retains nearest-neighbor rendering and integer-zoom pixel snapping.

### Local-clock lighting (Step 15)

Studio lighting follows the browser/device's **local clock**, including its
timezone and daylight-saving setting. No location permission, weather
request, network service, or provider fee is involved. The clock is checked
every 15 seconds and again on window focus or visibility changes; lighting
works independently of the animation toggle.

Use **Studio scene → Lighting** to choose automatic local time, four
presets (06:30 dawn, 12:00 day, 18:00 dusk, 23:00 night), or a custom HH:MM.
Preview time is intentionally distinct from actual local time. Select
**Local time (automatic)** to resume the clock. Lighting is visual only and
does not imply agent work or any operational event.

The fixed artistic landmarks are 04:45 night, 06:30 dawn, 09:00 day,
15:30 day, 18:00 dusk, 20:30 night. Smoothstep interpolation across the
24-hour cycle makes changes gradual, including midnight. These are not
astronomically calculated sunrise/sunset times; geographical weather and
window effects are implemented in Step 16.

The scene uses five bounded palette groups (office, corridor, garden,
architecture, light fixtures). Runtime native-pixel atlas copies preserve
alpha and approved frame coordinates in both WebGL and Canvas, without
changing the original assets or material preview. Amber floor light pools
sit behind the room props, walls and sprites; garden colors become cooler
after dark. The walker takes the light of the room/corridor it occupies.
The UI and room labels remain unaffected, and hit tests always use the
original atlas pixels. No layout, character, navigation or animation changes.

Acceptance: switch between all four presets with room labels off; zoom in
to compare the office lighting and gardens. Set a custom time and return to
automatic. Check the door controls and walking demo both by day and night.
The local 54-test suite and production build pass. Browser smoke verifies
palette changes on actual rendered garden pixels, the clock/preview
controls, door toggles, demo start/stop and untouched animation gallery.
Owner visual acceptance remains pending.

#### Local lamp illumination (Step 15 revision)

The five approved floor lamps and four garden lanterns now emit light
from their actual shade/glass pixels, with native amber halos and distinct
ground pools centered at their positions. Ground pools are clipped to the
containing room or garden and painted below furniture and walls. Emitter
glows are depth ordered with the fixture and do not participate in hit
tests. Daylight (09:00–15:30) keeps the prior scene exactly unchanged;
fixture intensity smoothly interpolates from zero to 65% at dawn, 82%
at dusk, and 100% at night. The source atlas remains unchanged and the
effects are independent of the animation toggle. This is a stylized local
glow, not dynamic ray-traced lighting or shadows.

### Weather and window effects (Step 16)

**Studio scene → Weather** defaults to **Clear (offline)**. Cloudy, Rain,
Snow, Fog, and Storm previews need no network. Weather combines with the
existing local-clock palette; clear returns to the previously approved
lighting, and lamp intensity still follows the clock. Snow and rain fall
only over the two projected garden footprints, with native-pixel snow
cover, wet paving, ripples, and pond treatment. Fog is a localized soft
mist; cloud and storm palettes darken exterior light. Storm has heavier
rain, deliberately no flashing lightning. Snow caps coat exposed surfaces
of all 24 garden props (plants, benches, stones, lanterns), excluding indoor
furniture. Storm gusts bend foliage above completely stationary pots and
flex lanterns slightly above their fixed pedestals using native-pixel rows.
Benches and stones retain subtle sway. Lantern halos and cores follow
the motion while floor light stays anchored. Existing window-mask sprites
confine rain trails, condensation and frost to the glass. Weather is
visual only, does not affect room selection/doors/navigation, and pauses
with the Animation toggle (including reduced-motion default). Weather
effects are stylized; no physics or simulation of accumulated weather.

**Live city weather** is optional, disabled on reload, and intended only
for non-commercial use. Choose it, type a city, press **Search**, select the location, and
press **Use city**. Only that explicit search and the selected city's
rounded (~1 km) coordinates are sent to Open-Meteo; device geolocation
is never requested. No API key, authentication, billing account or
persistent location storage. The city search uses the
[Open-Meteo geocoding API](https://open-meteo.com/en/docs/geocoding-api);
current WMO weather codes come from the
[forecast API](https://open-meteo.com/en/docs). Location data are based on
[GeoNames](https://www.geonames.org/), weather data by
[Open-Meteo](https://open-meteo.com/) (CC BY 4.0, free endpoint for
non-commercial prototyping only; see [terms](https://open-meteo.com/en/terms)).
Current weather is requested once when enabled and every 15 minutes
while active (96 maximum scheduled calls/day for a single session, plus
explicit city changes). An eight-second timeout or provider failure
returns to Clear fallback with a visible message; choosing any offline
mode cancels the request and scheduled updates. The user's computer clock
continues to control lighting independently of the selected city's weather.

Acceptance: inspect all six conditions at Day and Night; zoom in to see
the effects on the panes; toggle Animation; return to Clear. Choose live
city mode and try a city search (e.g. Izmir); turn it off again. The 62-test
suite covers WMO mapping, the exact approved pane masks, garden footprints,
provider parsing and request contracts. Browser smoke uses intercepted
provider responses to verify success/failure without a real weather
request or location disclosure. Real provider availability on the owner's
network is not verified in the sandbox.


### Office production, success and risk effects (Step 17)

All effects derive from the current mock snapshot, not elapsed task time.
**Mock scenario** selects Mixed overview, Production, Completed work or
Risk & blocked work. No simulated task progresses automatically. The
Completed count is a count of completed agents in the current example,
not a cumulative XP/score. Initial mixed state includes a quiet success
marker; switch from Production to Completed work to see the one-shot
1.6-second pixel sparkle burst. Re-selecting an office does not replay it.
Amber cycling dots show activity, not completion percentage. A persistent
mint check means success; a red exclamation means failure; a copper lock
means budget blocked; violet paper means review; blue hourglass means
waiting; grey pause means paused. Idle/offline offices have no signal.
Signals are anchored to the office workstation, independent of the local
walking demonstration and rendered independently of day/night or weather.
No real backend events, approved artifacts or provider executions are
asserted; these examples do not authorize anything.
**Status signals** hides the office overlays independently of Room labels.
The directory, room details and summary remain accessible textual state
views. Disabling Animation cancels bursts and keeps static symbols, including
on future scenario changes. Original atlas, geometry, doors and weather
remain unchanged. Real handoff/success events must be wired to the backend
contract later; there is no automatic handoff or live task transition.
