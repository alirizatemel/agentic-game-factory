# Fixed H-shaped studio

Owner-approved layout; planning geometry only. Replaces the linear proposal.

35 × 23 tiles; two 13-tile-wide wings, each with four rows of two 5 × 5 rooms and a 3-tile central corridor. A 3-tile cross corridor connects the wings at y=10–12. Two open-air 9 × 10 gardens occupy the gap above and below that corridor: north Zen Garden, south Green Garden. Glass panels face both gardens. Gardens are decorative, not agent paths in this version.

| Engineering outer | Engineering inner | Creative inner | Creative outer |
|---|---|---|---|
| Orchestrator | Developer | Concept Artist | 3D Asset |
| Game Designer | Integration | Environment Artist | Material & Texture |
| QA | Build | Narrative | Sound Designer |
| Cost Control | Director Review | Documentation | Infrastructure |

All 16 room doors connect directly to their wing corridor, and all corridors connect. Each office has a window facing the exterior or a garden. Geometry validation: 16 rooms, 14 agent offices, no room/garden/corridor overlap, 195 connected corridor cells, all doors reachable. Step 09 generates the Tiled map and verifies its Phaser import, identical room/door/window geometry, tile coverage and walkable cells. Step 11 (owner approved) composes the approved art from this unchanged geometry: static furniture and poses, 16 doors, 16 window runs, two themed gardens, and low solid cutaway partitions. Render order is based on the ground-contact points. Step 13 adds local door interactions and a deterministic grid route planner using canonical portal pairs and furniture occupancy. Step 14 (owner approved) executes a manually triggered local round trip from an agent home cell to Director Review, reserving the two open portals and blocking all other stationary agents. Foot-position depth follows the moving sprite; multi-agent concurrent movement and live handoffs remain deferred. Step 15 (owner approved) adds local-clock palette and floor lighting without changing any coordinate, footprint, hit mask, or material asset. Step 16 visual weather respects the projected garden footprints and the existing glazed window masks; no navigation or layout change. The Tiled desktop editor has not been exercised.

See [planning coordinates](../../assets/factory/factory-floor-plan.json).

Runtime data: [Tiled map](../../assets/factory/factory-studio.tmj) · [generation and layers](../../assets/factory/README.md).
