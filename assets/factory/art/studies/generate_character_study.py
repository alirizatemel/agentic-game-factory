"""Convert an original ImageGen design study into review-only native sprites.

The source concept is deliberately separate from the production atlas. Native
hard-alpha 32x48 candidates are made deterministically from the archived
concept, with no external calls, no dithering and no runtime integration.
"""
from pathlib import Path
from PIL import Image
import json, hashlib, argparse, io
from collections import deque
from statistics import median

ROOT = Path(__file__).resolve().parent
STYLES=[
    ("a","Cozy chibi","Larger head, compact silhouette, expressive face"),
    ("b","Classic pixel RPG","Slender adult proportions, restrained face"),
    ("c","Studio miniature","Intermediate proportions, more natural stance"),
]
ROLES=[("lead","Studio lead","agent-neutral-sw"),("artist","Concept artist","agent-artist-sw")]

def largest_component(crop):
    """Identify the connected painted silhouette from the flat navy field."""
    w,h=crop.size
    rgb=crop.load()
    backdrop=[rgb[x,y] for x in range(12) for y in range(h)]
    bg=tuple(median(p[c] for p in backdrop) for c in range(3))
    foreground={y*w+x for y in range(h) for x in range(w)
                if sum(abs(rgb[x,y][c]-bg[c]) for c in range(3))>40}
    biggest=[]
    while foreground:
        start=foreground.pop()
        q=deque([start]);component=[]
        while q:
            key=q.popleft();component.append(key)
            y,x=divmod(key,w)
            for ny,nx in ((y-1,x),(y+1,x),(y,x-1),(y,x+1)):
                nb=ny*w+nx
                if 0<=ny<h and 0<=nx<w and nb in foreground:
                    foreground.remove(nb);q.append(nb)
        if len(component)>len(biggest):biggest=component
    mask=Image.new("L",(w,h))
    for key in biggest:
        y,x=divmod(key,w);mask.putpixel((x,y),255)
    rgba=crop.convert("RGBA");rgba.putalpha(mask)
    return rgba.crop(rgba.getbbox())

def native(source, box):
    rgba=largest_component(source.crop(box))
    w,h=rgba.size
    # Keep the visible feet on y=46. Native nearest-neighbor selection
    # preserves sharp contours; quantize opaque colors only to 24 colors.
    scale=min(29/w,45/h)
    size=(round(w*scale),round(h*scale))
    small=rgba.resize(size,Image.Resampling.NEAREST)
    opaque=[(x,y) for y in range(size[1]) for x in range(size[0]) if small.getpixel((x,y))[3]==255]
    strip=Image.new("RGB",(len(opaque),1))
    strip.putdata([small.getpixel(p)[:3] for p in opaque])
    quant=strip.quantize(colors=24,dither=Image.Dither.NONE).convert("RGB")
    frame=Image.new("RGBA",(32,48))
    ox=(32-size[0])//2; oy=47-size[1]
    for i,(x,y) in enumerate(opaque):
        frame.putpixel((x+ox,y+oy),(*quant.getpixel((i,0)),255))
    return frame

def render():
    source_path=ROOT/"character-concept.png"
    source=Image.open(source_path).convert("RGB")
    assert source.size==(768,512)
    atlas=Image.new("RGBA",(3*34,2*50))
    frames=[]
    for y,(role,title,baseline) in enumerate(ROLES):
        for x,(style,style_title,description) in enumerate(STYLES):
            horizontal=[(50,260),(275,482),(500,720)][x]
            vertical=[(41,257),(257,495)][y]
            im=native(source,(horizontal[0],vertical[0],horizontal[1],vertical[1]))
            assert set(im.getchannel("A").get_flattened_data())=={0,255}
            assert im.getbbox()[3]==47
            assert len({p[:3] for p in im.get_flattened_data() if p[3]})<=24
            px,py=x*34+1,y*50+1
            atlas.paste(im,(px,py))
            frames.append({"id":style+"-"+role,"style":style,"role":role,"title":title,
                "baseline":baseline,"x":px,"y":py,"width":32,"height":48,
                "pivot":{"x":16,"y":46},"sha256":hashlib.sha256(im.tobytes()).hexdigest()})
    buffer=io.BytesIO();atlas.save(buffer,format="PNG",compress_level=9)
    data=buffer.getvalue()
    manifest={"status":"research-only-awaiting-style-selection","width":atlas.width,"height":atlas.height,
        "sha256":hashlib.sha256(data).hexdigest(),"sourceSha256":hashlib.sha256(source_path.read_bytes()).hexdigest(),
        "source":"Original ImageGen concept; indexed archived reference, native extraction and palette reduction",
        "styles":[{"id":s,"title":t,"description":d} for s,t,d in STYLES],"frames":frames}
    return {"character-study.png":data,"character-study.json":(json.dumps(manifest,indent=2)+"\n").encode()}

if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--check",action="store_true");args=parser.parse_args()
    for name,data in render().items():
        f=ROOT/name
        if args.check:
            if f.read_bytes()!=data: raise SystemExit("Stale study: "+name)
        else: f.write_bytes(data)
    print("Character study verified" if args.check else "Character study generated")
