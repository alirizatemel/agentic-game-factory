# Control Center — Step 10

Vue 3 + TypeScript + Vite and Phaser 4.3.0. Node 22.12+ and npm.
From this directory:

```sh
npm ci
npm test
npm run typecheck
npm run build
npm run dev
```

Open the localhost URL printed by Vite. The interactive schematic loads the
[generated Tiled map](../../assets/factory/factory-studio.tmj) in Phaser,
from the canonical [35 × 23 fixed planning map](../../assets/factory/factory-floor-plan.json):
16 rooms (14 agent offices, review and infrastructure), 16 door markers, two
gardens and connected hallways. Amber lines mark doors; blue lines mark windows.
The scene consumes the same read-only mock snapshot as the Vue directory.
Click an agent office to open its Vue detail panel; directory selection highlights
its office. Drag or focus the map and use arrow keys to pan when zoomed; the
camera buttons zoom and restore the fitted view. Resizing refits the map.

The scene is a geometry/rendering spike, not the final pixel-art studio.
Tiled floor tiles and object layers are active. Step 10 preloads the original
candidate sprite atlas and adds a **Material preview** view for 1×/2×/3× inspection,
with a transparency grid, category filters and eight grouped character bases. Placement of cutaway walls, furniture, characters,
animation, portal-aware routing, weather, lighting and live backend integration
remain deferred. Mock status dots do not imply
real work. No provider calls or hosted CI.

Step 07: owner ran tests (3 passed), typecheck and production build on Windows;
lockfile is on main. Step 08: owner accepted the local visual check.
Step 09: owner accepted the local visual check. Step 10: see the step issue
for test evidence and owner acceptance.
The final acceptance check is local Windows browser verification.

See [map generation and layers](../../assets/factory/README.md).

See [material atlas and provenance](../../assets/factory/art/README.md).
