"""Original, native-pixel studio sprites. Optional tooling: Pillow (no runtime dependency)."""
import argparse
import hashlib
import io
import json
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent
GUTTER = 2
INK = "#101828"
NAVY = "#1b2b43"
SLATE = "#31445d"
MUTED = "#647d97"
IVORY = "#e8edf4"
AMBER = "#e7a34d"
GOLD = "#ffd89a"
TEAL = "#5ed3a5"
BLUE = "#70b7f4"
WOOD = ("#9b704e", "#654735", "#473446")
METAL = ("#647d97", "#31445d", "#202c43")
DARK = ("#43536b", "#2c394d", "#1b283c")
images = []


def blank(w, h):
    image = Image.new("RGBA", (w, h))
    return image, ImageDraw.Draw(image)


def add(id, title, group, image, pivot, footprint, orientation=None, **extra):
    frame = {"id": id, "title": title, "group": group, "width": image.width, "height": image.height,
             "pivot": {"x": pivot[0], "y": pivot[1]}, "footprint": footprint,
             "rgbaSha256": hashlib.sha256(image.tobytes()).hexdigest(), **extra}
    if orientation:
        frame["orientation"] = orientation
    images.append((frame, image))


def floor(id, title, colors, style):
    img, d = blank(64, 32)
    base, shade, highlight = colors
    # Draw only inside the flat 2:1 diamond. Integer pixels, hard alpha.
    for y in range(32):
        for x in range(64):
            u = (x + .5 - 32) / 64 + (y + .5) / 32
            v = (y + .5) / 32 - (x + .5 - 32) / 64
            if not (0 <= u < 1 and 0 <= v < 1):
                continue
            col = base
            if u < .035 or v < .035:
                col = highlight
            elif u > .96 or v > .96:
                col = shade
            elif style == "boards":
                band = int(u * 5)
                if u * 5 - band < .055:
                    col = shade
                elif v < .06 or (band % 2 == 0 and abs(v - .5) < .018):
                    col = shade
                elif (x * 13 + y * 17) % 47 == 0:
                    col = highlight
            elif style == "stone" and (abs(u - .5) < .022 or abs(v - .5) < .022):
                col = shade
            elif style == "garden" and (x*7+y*11)%31 == 0:
                col = highlight
            elif style == "gravel" and (x*3+y*7)%19 == 0:
                col = highlight
            d.point((x,y), fill=col)
    add(id,title,"Floors & gardens",img,(32,0),[1,1],anchor="tile-top")


def wall_sprite(kind):
    # One cell of wall along the x-axis, from (4,70) to (36,86); mirror for y-axis.
    image, d = blank(40, 88)
    def p(u,z):
        return (round(4+32*u),round(70+16*u-z))
    def panel(u0,u1,z0,z1,color,outline=None):
        d.polygon([p(u0,z0),p(u1,z0),p(u1,z1),p(u0,z1)],fill=color,outline=outline)
    def line(u0,z0,u1,z1,color,width=1):
        d.line([p(u0,z0),p(u1,z1)],fill=color,width=width)
    if kind in ("wall", "window", "window-mask"):
        if kind != "window-mask":
            panel(0,1,0,64,NAVY,INK)
            panel(0,1,0,10,"#293d57")
            panel(0,1,10,12,MUTED)
            panel(0,1,60,64,"#50657c")
            d.polygon([p(0,64),p(1,64),(38,20),(6,4)],fill="#7c8b9a")
            line(.04,57,.96,57,"#27364f")
            for z in (17,32,47):
                line(.02,z,.98,z,"#24354e")
            line(.04,12,.04,59,"#3b4e67")
        if kind in ("window","window-mask"):
            if kind=="window":
                panel(.10,.90,18,54,INK)
                panel(.15,.85,22,50,"#587fa1")
                panel(.18,.82,24,48,"#223f63")
                line(.2,44,.8,44,"#315476")
                line(.20,38,.80,38,"#315476")
                line(.20,26,.80,26,"#396486")
                line(.32,27,.32,46,"#526e91")
                line(.5,23,.5,49,"#708da9",2)
                panel(.08,.92,18,21,"#7d93a8")
                line(.05,18,.95,18,"#3d536d")
            else:
                panel(.20,.46,25,46,"#ffffff")
                panel(.54,.80,25,46,"#ffffff")
    else:
        # Door opening spans 70% of one tile; shared threshold and frame.
        panel(0,.13,0,64,NAVY,INK)
        panel(.87,1,0,64,NAVY,INK)
        panel(.13,.87,50,64,NAVY,INK)
        panel(.10,.90,48,52,"#9b704e",INK)
        panel(.10,.17,0,50,"#8e6546",INK)
        panel(.83,.90,0,50,"#654735",INK)
        panel(.17,.83,0,2,"#c29a6d")
        if kind=="door-closed":
            panel(.17,.83,2,48,"#634b43",INK)
            panel(.22,.78,26,43,"#8c6950")
            panel(.24,.76,5,20,"#735541")
            line(.22,27,.78,27,"#a17b56")
            panel(.67,.79,22,25,GOLD)
        else:
            # Leaf opens behind the left hinge, in the perpendicular direction.
            x,y=p(.17,2)
            d.polygon([(x,y),(x-0,y-46),(x+17,y-54),(x+17,y-8)],fill="#76553e",outline=INK)
            d.line([(x+3,y-43),(x+14,y-49)],fill="#b0865c",width=2)
            d.line([(x+3,y-4),(x+14,y-10)],fill="#4b3540",width=2)
            d.rectangle([x+12,y-28,x+14,y-26],fill=GOLD)
    return image


def wall(kind,title):
    img=wall_sprite(kind)
    # Mirrored frames keep the same center base anchor.
    for orientation, sprite in [("x",img),("y",img.transpose(Image.Transpose.FLIP_LEFT_RIGHT))]:
        add(f"{kind}-{orientation}",f"{title} · {orientation.upper()}","Architecture",sprite,(20 if orientation=="x" else 19,78),
            [1,0] if orientation=="x" else [0,1],orientation,anchor="wall-base-center",wallHeight=64)


class Iso:
    def __init__(self,w,h,pivot):
        self.img,self.d=blank(w,h)
        self.ox,self.oy=pivot
    def p(self,x,y,z=0):
        return round(self.ox+(x-y)*16),round(self.oy+(x+y)*8-z)
    def poly(self, points, color, outline=None):
        self.d.polygon([self.p(*p) for p in points],fill=color,outline=outline)
    def box(self,x,y,z,w,depth,h,colors,outline=INK):
        x2,y2,z2=x+w,y+depth,z+h
        top,right,left=colors
        self.poly([(x,y2,z),(x2,y2,z),(x2,y2,z2),(x,y2,z2)],left,outline)
        self.poly([(x2,y,z),(x2,y2,z),(x2,y2,z2),(x2,y,z2)],right,outline)
        self.poly([(x,y,z2),(x2,y,z2),(x2,y2,z2),(x,y2,z2)],top,outline)
    def px(self,x,y,z=0):
        return self.p(x,y,z)


def furniture(id,title,draw,frame=(64,64),pivot=(32,48),footprint=[1,1]):
    s=Iso(*frame,pivot)
    draw(s)
    add(id,title,"Furniture & equipment",s.img,pivot,footprint,anchor="foot-center")


def desk(s):
    for x,y in [(-.75,-.42),(.58,-.42),(-.75,.27),(.58,.27)]:
        s.box(x,y,0,.15,.15,15,METAL)
    s.box(-.85,-.5,14,1.7,1.0,4,WOOD)
    s.box(.4,-.4,2,.38,.75,12,("#76604c","#5a443a","#4b3940"))
    s.box(-.32,-.32,18,.60,.35,2,DARK)
    s.box(-.10,-.26,20,.13,.14,5,METAL)
    s.box(-.45,-.4,24,.95,.14,13,("#485770","#25374f","#141f31"))
    # Monitor front screen on the visible y face.
    s.poly([(-.38,-.26,25),(.44,-.26,25),(.44,-.26,35),(-.38,-.26,35)],"#172c45")
    s.poly([(-.31,-.26,31),(.27,-.26,31),(.27,-.26,32),(-.31,-.26,32)],BLUE)
    s.poly([(-.31,-.26,28),(.12,-.26,28),(.12,-.26,29),(-.31,-.26,29)],TEAL)
    s.box(-.35,.16,18,.75,.2,1,("#b1b7b7","#647d97","#647d97"))
    s.box(.53,.15,18,.16,.22,2,METAL)


def chair(s):
    s.box(-.05,-.5,0,.10,1.0,2,METAL)
    s.box(-.5,-.05,0,1.0,.10,2,METAL)
    s.box(-.10,-.10,2,.2,.2,10,METAL)
    s.box(-.45,-.45,12,.9,.9,4,("#597285","#31445d","#23364d"))
    s.box(-.45,-.45,16,.9,.17,15,("#647d97","#344c66","#26374f"))
    s.box(-.48,.02,16,.12,.43,5,METAL)
    s.box(.36,.02,16,.12,.43,5,METAL)


def bookshelf(s):
    s.box(-.65,-.42,0,1.3,.75,42,WOOD)
    # Front face shelf grooves and book spines.
    for z in (6,19,32):
        s.poly([(-.54,.33,z),(.54,.33,z),(.54,.33,z+8),(-.54,.33,z+8)],INK)
        for i,color in enumerate(("#647d97","#b48a55","#477c79","#927b9d")):
            x=-.51+i*.25
            s.poly([(x,.33,z+1),(x+.18,.33,z+1),(x+.18,.33,z+7),(x,.33,z+7)],color)
        s.poly([(-.58,.34,z),(.58,.34,z),(.58,.34,z+1),(-.58,.34,z+1)],"#b28b61")


def plant(s):
    s.box(-.30,-.30,0,.6,.6,10,("#a57853","#694735","#543943"))
    s.box(-.35,-.35,9,.7,.7,3,("#493d3e","#8b654e","#6e4a3d"))
    for x,y,z,r,color in [(-.15,-.1,17,7,"#246153"),(.16,.1,21,7,"#367a60"),(.12,-.2,26,7,"#528e65"),(-.22,0,25,7,"#376e56"),(0,0,31,6,"#75a171")]:
        px,py=s.p(x,y,z)
        s.d.polygon([(px,py-r),(px+r,py-2),(px+r-2,py+r-3),(px-3,py+r),(px-r,py)],fill=color,outline="#294b45")
        s.d.line([(px-3,py-2),(px,py-r+2)],fill="#80a879")


def lamp(s):
    s.box(-.25,-.25,0,.5,.5,3,METAL)
    s.box(-.06,-.06,3,.12,.12,34,METAL)
    s.box(-.35,-.35,36,.7,.7,6,("#c18c55","#9b6540","#805336"))
    s.box(-.30,-.30,33,.6,.6,3,(GOLD,AMBER,"#d18b45"))


def server(s):
    s.box(-.58,-.45,0,1.16,.9,40,DARK)
    for z in range(5,36,6):
        s.poly([(-.49,.45,z),(.49,.45,z),(.49,.45,z+4),(-.49,.45,z+4)],INK)
        s.poly([(-.37,.45,z+1),(-.20,.45,z+1),(-.20,.45,z+2),(-.37,.45,z+2)],TEAL)
        s.poly([(-.13,.45,z+1),(.32,.45,z+1),(.32,.45,z+2),(-.13,.45,z+2)],"#647d97")


def review(s):
    for x,y in [(-.7,-.7),(.56,-.7),(-.7,.56),(.56,.56)]:
        s.box(x,y,0,.14,.14,14,METAL)
    s.box(-.85,-.85,14,1.7,1.7,4,WOOD)
    s.box(-.25,-.30,18,.65,.52,1,("#d1d6d7","#647d97","#8a969e"))
    s.poly([(-.18,-.24,19),(.28,-.24,19),(.28,-.17,19),(-.18,-.17,19)],"#6b7892")


def bench(s):
    for x in [-.7,.6]:
        s.box(x,-.28,0,.12,.56,8,METAL)
    s.box(-.85,-.33,8,1.7,.66,3,WOOD)
    s.box(-.85,-.33,11,1.7,.12,7,WOOD)


def chibi(direction):
    # Four directional poses; consistent 32x48 feet pivot, no animation claim.
    img,d=blank(32,48)
    back=direction in ('nw','ne')
    right=direction in ('se','ne')
    def poly(points, fill, outline=INK):
        points=[(31-x,y) for x,y in points] if right else points
        d.polygon(points,fill=fill,outline=outline)
    def rect(x0,y0,x1,y1,fill):
        if right:x0,x1=31-x1,31-x0
        d.rectangle([x0,y0,x1,y1],fill=fill)
    # Shoes, trousers, torso, hands; compact chibi silhouette.
    poly([(9,36),(16,36),(16,43),(11,46),(7,44),(7,41)],"#263247")
    poly([(17,36),(23,35),(24,41),(24,44),(20,46),(16,43)],"#19273b")
    rect(8,43,13,44,"#647d97")
    poly([(11,25),(22,24),(26,29),(24,38),(15,41),(7,36),(6,29)],"#415d70")
    poly([(10,27),(14,27),(13,35),(9,37),(5,33),(6,29)],"#648391")
    poly([(23,27),(27,29),(28,34),(25,37),(22,34)],"#2d445a")
    poly([(5,33),(9,33),(10,37),(7,39),(5,37)],"#d5a07b")
    poly([(25,34),(28,34),(28,37),(25,39),(23,37)],"#b98266")
    poly([(11,22),(18,24),(18,28),(13,29),(9,25)],"#b98266")
    # Head occupies 20px, matching chunky 2–2.5-head proportions.
    poly([(8,5),(17,2),(24,5),(28,10),(27,20),(22,25),(14,27),(7,22),(4,15),(5,9)],"#d5a07b")
    if back:
        poly([(8,5),(17,2),(24,5),(28,10),(27,20),(22,25),(14,24),(7,21),(4,15),(5,9)],"#483847")
        poly([(7,9),(12,5),(20,5),(24,8),(21,10),(10,12)],"#6f4d4d")
        poly([(6,15),(10,17),(10,22),(7,21)],"#bc8769")
        rect(11,29,20,31,"#32495d")
    else:
        poly([(8,5),(17,2),(24,5),(28,10),(26,15),(21,11),(18,12),(12,10),(7,16),(4,15),(5,9)],"#483847")
        poly([(7,9),(12,5),(20,5),(24,8),(21,10),(10,12)],"#79534f")
        rect(8,16,10,18,"#18263a")
        rect(17,15,19,17,"#18263a")
        rect(10,20,12,21,"#b66d60")
        rect(16,21,19,21,"#704d50")
        rect(14,28,17,31,GOLD)
    add("agent-neutral-"+direction,"Agent pose · "+direction.upper(),"Character base",img,(16,46),[1,1],direction,anchor="feet",animation="idle-pose")


def generate():
    floor("floor-office","Office floor",("#344358","#26354a","#45566d"),"boards")
    floor("floor-corridor","Corridor floor",("#415169","#2a384b","#576a82"),"stone")
    floor("floor-review","Review room floor",("#625044","#4a3c3c","#78644f"),"boards")
    floor("floor-server","Infrastructure floor",("#35414c","#27313f","#516071"),"stone")
    floor("garden-grass","Garden grass",("#315948","#28483f","#47735a"),"garden")
    floor("garden-gravel","Zen gravel",("#6f6e66","#4a5353","#8b8b79"),"gravel")
    for kind,title in [("wall","Full wall"),("door-closed","Closed door"),("door-open","Open door"),("window","Window wall"),("window-mask","Window effect mask")]:
        wall(kind,title)
    for id,title,fn in [("desk-workstation","Workstation",desk),("chair-office","Office chair",chair),("shelf-books","Bookshelf",bookshelf),("plant-pot","Potted plant",plant),("lamp-floor","Amber floor lamp",lamp),("server-rack","Server rack",server),("table-review","Review table",review),("bench-garden","Garden bench",bench)]:
        furniture(id,title,fn)
    for direction in ("ne","se","sw","nw"):
        chibi(direction)
    atlas_width=512
    x=y=GUTTER
    row=0
    for frame,img in images:
        if x+img.width+GUTTER>atlas_width:
            x=GUTTER
            y+=row+GUTTER*2
            row=0
        frame["x"],frame["y"]=x,y
        x+=img.width+GUTTER*2
        row=max(row,img.height)
    atlas=Image.new("RGBA",(atlas_width,y+row+GUTTER))
    for frame,img in images:
        atlas.paste(img,(frame["x"],frame["y"]))
    buf=io.BytesIO()
    atlas.save(buf,format="PNG",compress_level=9)
    data=buf.getvalue()
    manifest={"schemaVersion":1,"status":"candidate-awaiting-owner-review","image":"studio-materials.png",
              "width":atlas.width,"height":atlas.height,"gutter":GUTTER,"nativeTile":{"width":64,"height":32},
              "sha256":hashlib.sha256(data).hexdigest(),
              "provenance":{"source":"Original native-pixel drawing code authored by AI assistant",
                            "generator":"generate_materials.py","license":"MIT","thirdPartyArtwork":False},
              "frames":[frame for frame,_ in images]}
    phaser = {"frames": {}, "meta": {"image": manifest["image"], "size": {"w": atlas.width, "h": atlas.height}, "scale": "1"}}
    for frame, _ in images:
        w, h = frame["width"], frame["height"]
        phaser["frames"][frame["id"]] = {
            "frame": {"x": frame["x"], "y": frame["y"], "w": w, "h": h},
            "rotated": False, "trimmed": False, "spriteSourceSize": {"x": 0, "y": 0, "w": w, "h": h},
            "sourceSize": {"w": w, "h": h},
            "pivot": {"x": frame["pivot"]["x"] / w, "y": frame["pivot"]["y"] / h}}
    return {"studio-materials.png":data,
            "studio-materials.json":(json.dumps(manifest,indent=2)+"\n").encode(),
            "studio-materials.phaser.json":(json.dumps(phaser,indent=2)+"\n").encode()}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--check",action="store_true")
    args=parser.parse_args()
    for name,data in generate().items():
        path=ROOT/name
        if args.check:
            if not path.exists() or path.read_bytes()!=data:
                raise SystemExit(f"Stale generated asset: {name}")
        else:path.write_bytes(data)
    print("Material atlas verified" if args.check else "Material atlas generated")


if __name__=="__main__":
    main()
