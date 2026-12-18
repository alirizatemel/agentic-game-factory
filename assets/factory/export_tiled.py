"""Generate the editable Tiled geometry spike from the approved planning map."""
import argparse
import json
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PALETTE = (
    (0x27, 0x35, 0x4B),  # agent floor
    (0x30, 0x3B, 0x48),  # support floor
    (0x36, 0x43, 0x53),  # corridor
    (0x23, 0x3E, 0x37),  # garden
    (0x54, 0xA2, 0x7D),  # navigation overlay (hidden in editor)
)
NAMES = ("agent-floor", "support-floor", "corridor", "garden", "walkable")


def tile_png(w, h):
    """Diagnostic diamond tiles, not final production art."""
    rows = []
    for y in range(h):
        row = bytearray()
        for fill in PALETTE:
            for x in range(w):
                d = abs((x + 0.5 - w / 2) / (w / 2)) + abs((y + 0.5 - h / 2) / (h / 2))
                if d > 1:
                    row.extend((0, 0, 0, 0))
                else:
                    rgb = tuple(min(255, c + 16) for c in fill) if d > 0.91 else fill
                    row.extend((*rgb, 255))
        rows.append(b"\x00" + row)
    def chunk(name, data):
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))
    # Uncompressed DEFLATE keeps the checked-in bytes reproducible across zlib versions.
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", w * len(PALETTE), h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"".join(rows), level=0))
            + chunk(b"IEND", b""))


def prop(name, value):
    return {"name": name, "type": "int" if isinstance(value, int) else "string", "value": value}


def build(plan):
    width, height = plan["width"], plan["height"]
    tw, th = plan["tile"]["width"], plan["tile"]["height"]
    floors, navigation = [0] * (width * height), [0] * (width * height)

    def paint(bounds, gid, walkable):
        for y in range(bounds["y"], bounds["y"] + bounds["height"]):
            for x in range(bounds["x"], bounds["x"] + bounds["width"]):
                if not (0 <= x < width and 0 <= y < height):
                    raise ValueError("Cell outside map")
                i = y * width + x
                if floors[i]:
                    raise ValueError("Overlapping geometry")
                floors[i] = gid
                navigation[i] = 5 if walkable else 0

    layers = []
    object_id = 1

    def tile_layer(name, data, visible=True):
        layers.append({"id": len(layers) + 1, "name": name, "type": "tilelayer", "width": width,
                       "height": height, "x": 0, "y": 0, "opacity": 1, "visible": visible, "data": data})

    def obj(name, kind, x, y, w=0, h=0, properties=(), point=False, polyline=None):
        nonlocal object_id
        result = {"id": object_id, "name": name, "type": kind, "x": x * th, "y": y * th,
                  "width": w * th, "height": h * th, "rotation": 0, "visible": True,
                  "properties": [prop(k, v) for k, v in properties]}
        if point:
            result["point"] = True
        if polyline:
            result["polyline"] = [{"x": px * th, "y": py * th} for px, py in polyline]
        object_id += 1
        return result

    def rect(name, kind, bounds, properties=()):
        return obj(name, kind, bounds["x"], bounds["y"], bounds["width"], bounds["height"], properties)

    def object_layer(name, objects, color):
        layers.append({"id": len(layers) + 1, "name": name, "type": "objectgroup", "draworder": "topdown",
                       "x": 0, "y": 0, "opacity": 1, "visible": True, "color": color, "objects": objects})

    for corridor in plan["corridors"]:
        paint(corridor, 3, True)
    for garden in plan["gardens"]:
        paint(garden, 4, False)
    for room in plan["rooms"]:
        paint(room["bounds"], 1 if room["kind"] == "agent" else 2, True)
    tile_layer("floor", floors)
    tile_layer("walkability", navigation, False)
    object_layer("rooms", [rect(r["id"], r["kind"], r["bounds"]) for r in plan["rooms"]], "#7890a6")
    object_layer("corridors", [rect(f"corridor-{i+1}", "corridor", c) for i, c in enumerate(plan["corridors"])], "#647d97")
    object_layer("gardens", [rect(g["id"], "garden", g, [("theme", g["theme"])]) for g in plan["gardens"]], "#5ed3a5")
    doors, windows, anchors = [], [], []
    for room in plan["rooms"]:
        rid, b, d, w = room["id"], room["bounds"], room["door"], room["window"]
        ix, iy = d["inside"]
        ox, oy = d["outside"]
        doors.append(obj(d["id"], "door", (ix + ox + 1) / 2, (iy + oy + 1) / 2,
                         properties=[("roomId", rid), ("edge", d["edge"]), ("insideX", ix),
                                     ("insideY", iy), ("outsideX", ox), ("outsideY", oy)], point=True))
        vertical = w["edge"] in ("east", "west")
        fixed = (b["x"] + (b["width"] if w["edge"] == "east" else 0) if vertical
                 else b["y"] + (b["height"] if w["edge"] == "south" else 0))
        x, y = (fixed, w["start"]) if vertical else (w["start"], fixed)
        length = w["end"] + 1 - w["start"]
        windows.append(obj(f"window-{rid}", "window", x, y, properties=[
            ("roomId", rid), ("edge", w["edge"]), ("start", w["start"]), ("end", w["end"])],
            polyline=[(0, 0), (0, length) if vertical else (length, 0)]))
        for kind, key in (("walk", "walkAnchor"), ("desk", "deskAnchor")):
            ax, ay = room[key]
            anchors.append(obj(f"{rid}-{kind}", kind, ax + 0.5, ay + 0.5,
                               properties=[("roomId", rid)], point=True))
    object_layer("doors", doors, "#e7a34d")
    object_layer("windows", windows, "#70b7f4")
    object_layer("anchors", anchors, "#b9a1ff")
    return {"type": "map", "version": "1.10", "tiledversion": "1.10.2", "orientation": "isometric",
            "renderorder": "right-down", "infinite": False, "width": width, "height": height,
            "tilewidth": tw, "tileheight": th, "nextlayerid": len(layers) + 1, "nextobjectid": object_id,
            "layers": layers, "tilesets": [{"firstgid": 1, "name": "factory-diagnostic", "tilewidth": tw,
                "tileheight": th, "tilecount": len(PALETTE), "columns": len(PALETTE), "margin": 0,
                "spacing": 0, "image": "factory-diagnostic.png", "imagewidth": tw * len(PALETTE),
                "imageheight": th, "tiles": [{"id": i, "type": name} for i, name in enumerate(NAMES)]}]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="fail if outputs differ from the canonical plan")
    args = parser.parse_args()
    plan = json.loads((ROOT / "factory-floor-plan.json").read_text(encoding="utf-8"))
    generated = {
        "factory-studio.tmj": (json.dumps(build(plan), indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
        "factory-diagnostic.png": tile_png(plan["tile"]["width"], plan["tile"]["height"]),
    }
    for name, data in generated.items():
        path = ROOT / name
        if args.check:
            if not path.exists() or path.read_bytes() != data:
                raise SystemExit(f"{name} is stale; run export_tiled.py")
        else:
            path.write_bytes(data)
    print("Tiled export verified" if args.check else "Tiled export generated")


if __name__ == "__main__":
    main()
