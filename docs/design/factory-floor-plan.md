# Fixed factory floor plan — Phase 1 / Step 05

Status: proposed; owner approval pending. One permanent floor, 14 agent offices, one director review room and one infrastructure room. All rooms exist from the beginning, including offline agents. No expansion or unlocks.

## Layout (logical top view, not final art)

```text
EXTERIOR WINDOWS — NORTH
| ORCH | GAME | DEV  | INT  | QA   | BUILD| COST | REVIEW |
|  D   |  D   |  D   |  D   |  D   |  D   |  D   |   D    |
+========================================================+
|                 SHARED HALLWAY                         |
+========================================================+
|  D   |  D   |  D   |  D   |  D   |  D   |  D   |   D    |
| DOC  | NARR | ART  | ENV  | 3D   | MAT  | SOUND| SERVER |
EXTERIOR WINDOWS — SOUTH
```

North row groups control, gameplay engineering and delivery. South row groups documentation, narrative and content production. Developer faces Concept Artist; QA faces 3D Asset; Build faces Material & Texture. Review is beside Cost Control; Server is opposite Review. These are proposed adjacencies, not additional workflow dependencies.

## Geometry

40 × 13 logical tiles. Each room is 5 × 5 tiles; hallway is 40 × 3. North offices occupy y=0..4, hallway y=5..7, south offices y=8..12. Eight columns at x=0,5,...35. Walls lie on cell edges. Each room has a centered door portal into the hallway, an exterior window anchor, walk anchor and desk anchor. No room-to-room shortcut. Hallway is clear of permanent furniture. Physical door opening and interaction bounds are separate from authorization. All windows have clipped exterior effect layers; cutaway foreground walls must preserve window legibility using low walls or separately visible window frames. Final wall occlusion is a concept/implementation check.

The canonical planning coordinates are in [factory-floor-plan.json](../../assets/factory/factory-floor-plan.json). 64×32 diamond projection yields a nominal ground bounding box of 1696×848 native pixels before walls and padding. Initial fit view and zoom/pan are required; no camera rotation. The broad layout favors an overview on desktop with details on selection, not all labels simultaneously legible at fit zoom.

## Navigation and activity

Use four-neighbor logical grid traversal through explicit door portals; reserve the hallway and walk anchors. On real handoff, route from source office to corridor and destination office, opening doors as necessary; return when presentation completes. No fake movement. Multiple simultaneous agents may share logical path cells; visual avoidance may be added later without blocking workflows. No animated movement for offline agents. Door state is visual and never grants permissions. Room-specific furniture footprints, precise paths around them and sprite depth masks will be defined before runtime map acceptance.

## Room equipment

Orchestrator: task board and dispatch desk. Game Designer: design board. Developer: monitors and code desk. Integration: integration terminal. QA: testing screens. Build: render racks. Cost Control: ledger display. Review: director desk and artifact previews. Documentation: archive shelves. Narrative: writing desk and books. Concept Artist: drawing tablet and moodboard. Environment Artist: map desk. 3D Asset: model workstation. Material & Texture: swatch board. Sound Designer: audio workstation. Infrastructure: server racks. Every room retains the same fixed shell and access geometry.

## Validation

Computed against the planning data: 16 rooms, 14 agent offices, 16 distinct door portals, no overlapping room cells, every door connects adjacent room/hallway cells, all 120 hallway cells reachable, all 16 exterior door endpoints reachable from a shared corridor cell. Furniture collision, final Tiled import, projected occlusion, window effects and rendering are not tested yet. This is not an implemented game map. No paid services or Actions runs requested.

Step 06 will turn the approved layout into a pixel-art concept without modifying room positions. Exact asset footprints and production Tiled map follow later.
