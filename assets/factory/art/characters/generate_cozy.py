"""Normalize original Cozy Chibi concept sheets to the studio's native sprites.

Sheet columns are stable role identities. The two independent reference
views are SW (front) and NE (rear); reflecting them is the established
mirrored SE/NW convention. No runtime synthesis or external calls.
"""
from pathlib import Path
from PIL import Image
from collections import deque
import json, hashlib, io, argparse

ROOT=Path(__file__).resolve().parent
ROLES={
    "neutral":("Studio lead","cozy-sheet-a.png",0),
    "coder":("Coder","cozy-sheet-a.png",1),
    "designer":("Designer","cozy-sheet-a.png",2),
    "producer":("Producer","cozy-sheet-a.png",3),
    "sound":("Sound designer","cozy-sheet-b.png",0),
    "qa":("QA specialist","cozy-sheet-b.png",1),
    "artist":("Concept artist","cozy-sheet-b.png",2),
    "builder":("Build specialist","cozy-sheet-b.png",3),
}
def isolate(crop):
    """Remove detached alpha specks; preserve the largest complete figure."""
    crop=crop.convert("RGBA")
    w,h=crop.size
    alpha=crop.getchannel("A")
    occupied={y*w+x for y in range(h) for x in range(w) if alpha.getpixel((x,y))>=128}
    if not occupied: raise ValueError("Empty character crop")
    biggest=[]
    while occupied:
        s=occupied.pop(); q=deque([s]); component=[]
        while q:
            n=q.popleft();component.append(n)
            y,x=divmod(n,w)
            for ny,nx in ((y-1,x),(y+1,x),(y,x-1),(y,x+1),(y-1,x-1),(y-1,x+1),(y+1,x-1),(y+1,x+1)):
                p=ny*w+nx
                if 0<=ny<h and 0<=nx<w and p in occupied:
                    occupied.remove(p);q.append(p)
        if len(component)>len(biggest):biggest=component
    mask=Image.new("L",(w,h))
    for n in biggest:
        y,x=divmod(n,w);mask.putpixel((x,y),255)
    crop.putalpha(mask)
    return crop.crop(crop.getbbox())

def native(image, phase=(0,0)):
    """Sample at native size with a common foot pivot and bounded palette."""
    w,h=image.size
    factor=min(30/w,45/h)
    width,height=round(w*factor),round(h*factor)
    # A fractional source-pixel phase is chosen during visual review, to
    # retain the expressive eye cluster rather than a poorly sampled edge.
    # This is still nearest-neighbor sampling on an exact native grid.
    sampled=Image.new("RGBA",(width,height))
    dx,dy=phase
    for y in range(height):
        for x in range(width):
            sx=int((x+.5+dx)*w/width)
            sy=int((y+.5+dy)*h/height)
            if 0<=sx<w and 0<=sy<h:
                sampled.putpixel((x,y),image.getpixel((sx,sy)))
    # Palette reduction is performed only on opaque pixels. No dithering
    # or alpha interpolation; the sprite remains a native hard-edge atlas.
    pixels=[(x,y) for y in range(height) for x in range(width) if sampled.getpixel((x,y))[3]>=128]
    strip=Image.new("RGB",(len(pixels),1))
    strip.putdata([sampled.getpixel(p)[:3] for p in pixels])
    strip=strip.quantize(colors=32,dither=Image.Dither.NONE).convert("RGB")
    frame=Image.new("RGBA",(32,48))
    offset=(32-width)//2,46-max(y for x,y in pixels)
    for i,(x,y) in enumerate(pixels):
        frame.putpixel((x+offset[0],y+offset[1]),(*strip.getpixel((i,0)),255))
    assert frame.getbbox()[3]==47
    return frame

# Tiny, intentional pixel-cluster cleanup after the sampling phase. Each
# replacement uses an existing color from that pose; the original concept
# composition, head outline, eyes and body remain unchanged.
SMILE_PIXELS={
    "neutral": {(10,21):(190,124,92),(14,21):(190,124,92)},
    "coder": {(12,23):(184,122,92),(13,23):(184,122,92)},
    "designer": {(14,21):(165,90,66)},
    "producer": {(10,22):(137,100,88),(11,23):(137,100,88),(13,23):(137,100,88),(14,22):(137,100,88),(15,22):(241,180,140)},
    "sound": {(11,21):(127,93,72),(12,22):(127,93,72),(13,22):(127,93,72),(14,21):(127,93,72)},
    "qa": {(11,20):(70,42,37),(15,20):(70,42,37)},
    "artist": {(10,23):(133,64,48),(13,23):(133,64,48),(12,24):(133,64,48)},
}

def polish(base,sprite):
    palette={p[:3] for p in sprite.get_flattened_data() if p[3]}
    for point,color in SMILE_PIXELS.get(base,{}).items():
        assert color in palette and sprite.getpixel(point)[3]==255
        sprite.putpixel(point,(*color,255))
    return sprite

def load_frames():
    sheets={name:Image.open(ROOT/name).convert("RGBA") for name in {entry[1] for entry in ROLES.values()}}
    # Optional explicit cell bounds: recorded only when the generated sheet
    # has intentionally unequal gutters. No runtime fitting decisions.
    boxes=json.loads((ROOT/"cozy-crops.json").read_text())
    frames={}
    for base,(label,sheet,col) in ROLES.items():
        for direction in ("sw","ne"):
            box=boxes[base][direction]
            sprite=native(isolate(sheets[sheet].crop(tuple(box))),boxes[base].get(direction+"Phase",(0,0)))
            if direction=="sw": sprite=polish(base,sprite)
            frames[base+"-"+direction]=sprite
            mirrored="se" if direction=="sw" else "nw"
            frames[base+"-"+mirrored]=sprite.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    # Owner requested only the studio lead's SE smile to be more restrained.
    # Apply after reflection so the SW expression and all other poses stay intact.
    lead_se=frames["neutral-se"]
    for point in ((21,21),(20,22)):
        assert lead_se.getpixel(point)==(190,124,92,255)
        lead_se.putpixel(point,lead_se.getpixel((20,21)))
    return frames

def render():
    frames=load_frames()
    atlas=Image.new("RGBA",(4*34,8*50))
    records=[]
    for row,base in enumerate(ROLES):
        for col,direction in enumerate(("ne","se","sw","nw")):
            frame=frames[base+"-"+direction]
            assert frame.size==(32,48)
            assert set(frame.getchannel("A").get_flattened_data())=={0,255}
            assert frame.getbbox()[3]==47
            assert frame.getbbox()[0]>=1 and frame.getbbox()[2]<=31
            x,y=col*34+1,row*50+1
            atlas.paste(frame,(x,y))
            records.append({"id":base+"-"+direction,"x":x,"y":y,"width":32,"height":48,"pivot":{"x":16,"y":46},"rgbaSha256":hashlib.sha256(frame.tobytes()).hexdigest()})
    buf=io.BytesIO();atlas.save(buf,format="PNG",compress_level=9)
    data=buf.getvalue()
    manifest={"style":"cozy-chibi-a","sha256":hashlib.sha256(data).hexdigest(),"width":atlas.width,"height":atlas.height,
              "sources":{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(ROOT.glob("cozy-sheet-*.png"))},
              "frames":records}
    return {"cozy-characters.png":data,"cozy-characters.json":(json.dumps(manifest,indent=2)+"\n").encode()}

if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--check",action="store_true");args=parser.parse_args()
    for name,data in render().items():
        p=ROOT/name
        if args.check:
            if p.read_bytes()!=data: raise SystemExit("Stale cozy character art: "+name)
        else:p.write_bytes(data)
    print("Cozy character art verified" if args.check else "Cozy character art generated")
