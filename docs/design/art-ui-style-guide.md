# Factory Art & UI Style Guide — v1

Phase 1 / Step 04. Status: proposed, awaiting owner approval.
This document defines production standards, not final artwork or a floor plan.

## 1. Art direction

Canonical brief: isometric pixel art, 16-bit management game, cutaway studio, shared hallway, open and closed doors, chibi agent sprites, midnight navy palette, warm amber lighting.

A calm, professional game-development studio, not a haunted house and not a childish game. Use restrained detail, readable silhouettes, crisp pixel edges, limited ramps and warm pools of light against cool architecture. No photorealism, smooth 3D rendering, excessive bloom, neon cyberpunk or random decorative activity. Fixed building and room assignments; no XP, levels, unlocks, expansion or furniture upgrades. Operational changes may affect doors, characters, screens and lighting only.

## 2. Palette and semantic tokens

| Token | Hex | Role |
|---|---|---|
| navy-950 | #0B1220 | outer canvas |
| navy-900 | #111C30 | panels, shadow |
| navy-800 | #1B2B43 | walls, panel surfaces |
| slate-700 | #31445D | floor shadow, dividers |
| slate-500 | #647D97 | neutral highlights |
| ivory-100 | #E8EDF4 | primary UI text |
| muted-300 | #AABBD0 | secondary text |
| amber-500 | #E7A34D | warm lamps, working accent |
| amber-200 | #FFD89A | lamp highlights |
| teal-400 | #5ED3A5 | verified success |
| red-400 | #FF737D | failure, risk |
| violet-400 | #B9A1FF | review required |
| blue-400 | #70B7F4 | information/handoff |

These are base tokens, not an exclusive palette. Use 3–5 shade ramps per material, with cooler shadows and warmer lit faces. Keep status labels, icons and borders readable without relying on hue. Text contrast target WCAG AA: 4.5:1 normal text, 3:1 large text and essential controls; verify actual rendered combinations in implementation. Status colors remain unchanged across ambience profiles.

## 3. Isometric geometry and raster standard

Use 2:1 diamond tiles, 64×32 native pixels, orthographic 2D projection. For tile coordinates (i,j) and vertical pixel elevation z: screenX = originX + (i-j)*32; screenY = originY + (i+j)*16-z. No perspective vanishing points or camera rotation. Proposed wall height 64 native pixels; door leaf approximately 28–32 pixels wide and 48 pixels high in its projected wall sprite; character frame 32×48 pixels, feet anchored at bottom center. Final opening widths are governed by the map footprint and traversal tests, not sprite width alone.
Use integer native coordinates, nearest-neighbor texture filtering, no smoothing, and integer zoom presets 1×/2×/3× where practical; fit-to-window may use fractional zoom with explicitly tested sharpness. Device-pixel ratio and UI scaling are independent. Native scene size follows the approved map in Step 05, not a fixed screen resolution.
Use fixed cutaway geometry: far walls show the architecture, near walls are low or omitted where they obscure the room. Never omit the actual doorway or imply a door opens into a wall. Keep each office accessible from the shared hallway. Sort movable sprites by projected foot depth; use explicit occlusion layers for walls, desks and doors. Interaction hit areas follow logical objects, not opaque sprite rectangles.

## 4. Environment and characters

Room identity comes from function-specific equipment, door sign, and restrained accent details; common flooring, walls, windows and door frame family provide continuity. Chairs, desks and shelves snap to the map grid; window art reserves a separate masked exterior area. Doors have open and closed frames sharing the same pivot and threshold. A closed door may animate open for a real handoff; it is not a permission control.
Chibi agents use consistent 2–2.5-head proportions, 32×48 transparent frame canvas, four diagonal directions (NE, SE, SW, NW), readable silhouettes and distinctive clothing/equipment. Avoid tiny text inside sprites. Feet align between frames. Initial animation targets: idle 2–4 frames at 2 fps; walk 6 frames at 8 fps; work 4 frames at 4 fps; door 3–4 frames at 8 fps; success 4–6 frames once; risk indicator steady or slow pulse. These are starting art budgets, not mandatory duplicated frames.
Characters move only along valid fixed navigation cells and door portals. A confirmed handoff can animate movement; no fake collaboration or idle wandering. If events arrive faster than animation, coalesce presentation and converge to authoritative state. Never delay a backend operation for animation.

## 5. Operational state mapping

| State/event | Scene treatment | Accessible label |
|---|---|---|
| idle | seated, neutral lamp | Idle |
| working | subtle desk/tool animation | Working |
| waiting | static pose, clock badge | Waiting |
| handoff | bounded walk through corridor when event supplies endpoints | Handoff |
| awaiting_review | violet document badge at door | Review required |
| complete | one-shot teal check, then steady status | Completed |
| failed | steady red warning icon | Failed |
| budget_blocked | red cost badge, optional Cost Control indicator | Budget blocked |
| paused | work animation stops, pause icon | Paused |
| offline | dim office, offline label | Offline |
| stale/disconnected | neutral overlay, last update timestamp | Connection lost |

Task completion differs from successful artifact generation and pending review. A milestone success effect must be tied to a verified milestone event; no building changes or rewards. No flashing alarms or simulated emergencies. Weather and operational state never change each other.

## 6. Dynamic ambience

Client device time is default. Proposed local-hour buckets: morning 06–11, day 11–17, evening 17–21, night 21–06; boundaries are start-inclusive/end-exclusive, with night wrapping midnight. Smooth short transitions; later prefer sunrise/sunset data if available and approved. Preserve midnight navy identity even at noon. Morning uses cool slate and soft amber; day neutral brighter window light; evening golden highlights; night deep navy exterior and warm desk lamps.
MVP weather: clear (clean exterior), cloudy (muted window), rain (masked falling streaks/droplets), storm (rain and dark exterior, no lightning flashes). Later fog, snow and wind. Ambient tint affects environment only; never dim UI text, status icons or hit targets. Windows use clipped effects and a separate exterior layer. Interior lighting can be bright even on a dark day. No weather sound by default.
Location is opt-in; selected city fallback and local-time-only neutral weather if no permission, API failure or stale data. Do not store precise coordinates; use coarse location where supported. Weather provider is undecided; no billed API or automatic permission prompt. Expose dynamic ambience toggle, weather toggle, reduced motion (respect prefers-reduced-motion) and source/last update label. Reduced motion disables particles and nonessential animation, preserving static status. No forced real-time weather query during design work.

## 7. Control center UX

Desktop-first, responsive web shell. Proposed layout: top bar (project, active agents, review count, budget, connection); main Phaser scene; right detail drawer on selection; optional collapsible task/event list. No persistent overlays on the hallway. At narrow widths switch to accessible agent list and details, with optional scene. Vue DOM controls, not rasterized text, for critical actions.
Use system sans-serif UI typography (14–16 CSS px body, 12–14 secondary, 20–24 headings); monospace for hashes/logs, pixel font only for nonessential signage if licensed. 8px spacing grid, 44 CSS px target size where practical, visible keyboard focus, semantic labels and tooltips not required for discovery. Selecting a door or agent opens the same detail view as keyboard-accessible list. Escape closes drawer, no keyboard trap, zoom/pan also available as buttons. Review actions explicitly identify artifact revision/digest, show consequences, and require confirmation for irreversible operations; no fake successful status before server acknowledgement.
Detail view shows agent role/state, current task, queue, latest output, issue/PR links where applicable, event log and permitted actions. Mock mode clearly labeled; missing cost data shown as unknown, not zero. Connection stale state displays last update; do not imply live activity.

## 8. Asset production and provenance

Generate concept references first (Step 06), then isolated production sprites (Step 10). AI output is a draft, not automatically engine-ready. Preserve approved palette, tile geometry, silhouette and pivot across revisions. Separate tile, wall, door, window, furniture, character, icon and effects layers. Prefer transparent PNG, lossless RGBA, no background matte, no embedded captions or watermarks. No upscaling with smoothing. Use explicit atlas frame coordinates, consistent frame sizes and at least 2px transparent gutters where appropriate; verify no texture bleeding. Tiled map uses stable room/door IDs and object layers for walkability, collision, windows and interactions; JSON export is the runtime source, not a flattened reference illustration.
Naming: lowercase kebab-case, e.g. agent-developer-walk-se.png, door-standard-open.png. Keep sources and approved exports distinct. Each asset record includes stable ID, role, dimensions, pivot, frame metadata, source/generator/version if known, license/rights, checksum and approval status. Do not commit private inputs, secrets or unapproved large binaries to public repo. No paid generation without owner approval.

## 9. Acceptance gates

Step 05: fixed map with every office connected to hallway, usable door thresholds, no overlaps, clear camera/occlusion and window anchors. Exact room count and arrangement remain open.
Step 06: owner approves concept against this guide; compare day/night and weather variants without changing layout.
Steps 07–17: validate Phaser/Tiled compatibility, projection, texture filtering, movement and depth, status mapping, reconnect behavior, accessibility and ambience fallback. Test at 1280×720 and 1920×1080, narrow viewport and reduced motion; provisional target 60 fps on a suitable desktop with measured results, degrade effects if needed. No engine compatibility or performance claimed until measured.
Step 10 asset acceptance: inspect native pixels and 2× zoom, alpha edges, dimensions, pivots, frame consistency, provenance and palette. Reject perspective drift, blurred resampling, inconsistent scale and ambiguous doors.
No artwork, runtime code, package installation, weather integration or tests are delivered by Step 04. All numerical art metrics are proposed until owner approval and subject to a documented implementation spike.
