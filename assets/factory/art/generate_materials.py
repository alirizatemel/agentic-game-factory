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
            elif style == "parquet":
                i,j=int(u*4),int(v*4)
                t=(u*4-i) if (i+j)%2==0 else (v*4-j)
                if t<.09: col=shade
                elif t>.88: col=highlight
                elif (x*7+y*11)%43==0: col=highlight
            elif style == "checker":
                col=highlight if (int(u*4)+int(v*4))%2==0 else base
                if min(u*4%1,v*4%1)<.05: col=shade
            elif style == "carpet":
                if (x+y)%4==0 or (x*3+y*5)%17==0: col=highlight
                elif (x-y)%7==0: col=shade
            elif style == "concrete":
                if (x*11+y*13)%31==0: col=shade
                elif (x*7+y*3)%37==0: col=highlight
            elif style == "paver":
                i=int(u*3); v2=(v+(i%2)/6)*3
                if u*3%1<.08 or v2%1<.08: col=shade
                elif u*3%1>.86 or v2%1>.86: col=highlight
            elif style == "water":
                if (y%7==2 and (x+y*3)%19<8): col=highlight
                elif (y%7==3 and (x+y*3)%19<8): col=shade
            elif style == "flowers":
                pattern=(x*13+y*7)%61
                if pattern==0: col="#e9b17c"
                elif pattern==1: col="#c995b4"
                elif pattern in (2,3): col=highlight
                elif pattern==4: col=shade
            d.point((x,y), fill=col)
    add(id,title,"Floors & gardens",img,(32,0),[1,1],anchor="tile-top")


def wall_sprite(kind):
    # One cell of wall along the x-axis, from (20,70) to (52,86); mirror for y-axis.
    image, d = blank(72, 88)
    def p(u,z):
        return (round(20+32*u),round(70+16*u-z))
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
            d.polygon([p(0,64),p(1,64),(54,20),(22,4)],fill="#7c8b9a")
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
        # Right hinge at the portal jamb. A true 90-degree inward swing
        # projects up/right beyond the opening. The wider frame allows the
        # whole leaf to fit; draw leaf first, then the frame in foreground.
        if kind=="door-open":
            x,y=p(.83,2)
            dx,dy=21,-10
            leaf=[(x,y),(x,y-46),(x+dx,y+dy-46),(x+dx,y+dy)]
            d.polygon(leaf,fill="#76553e",outline=INK)
            d.polygon([(x+3,y-40),(x+dx-3,y+dy-40),(x+dx-3,y+dy-27),(x+3,y-27)],fill="#a27c55")
            d.polygon([(x+3,y-20),(x+dx-3,y+dy-20),(x+dx-3,y+dy-5),(x+3,y-5)],fill="#654735")
            d.line([(x+3,y-41),(x+dx-3,y+dy-41)],fill="#bd9566",width=2)
            d.rectangle([x+dx-5,y+dy-25,x+dx-3,y+dy-23],fill=GOLD)
        panel(0,.13,0,64,NAVY,INK)
        panel(.87,1,0,64,NAVY,INK)
        panel(.13,.87,50,64,NAVY,INK)
        panel(.10,.90,48,52,"#9b704e",INK)
        panel(.10,.17,0,50,"#8e6546",INK)
        panel(.83,.90,0,50,"#654735",INK)
        panel(.17,.83,0,2,"#c29a6d")
        line(.11,51,.89,51,"#c29a6d")
        if kind=="door-closed":
            panel(.17,.83,2,48,"#634b43",INK)
            panel(.22,.78,26,43,"#8c6950")
            panel(.24,.76,5,20,"#735541")
            line(.22,27,.78,27,"#a17b56")
            panel(.22,.34,22,25,GOLD)
    return image


def wall(kind,title):
    img=wall_sprite(kind)
    # Mirrored frames keep the same center base anchor.
    for orientation, sprite in [("x",img),("y",img.transpose(Image.Transpose.FLIP_LEFT_RIGHT))]:
        add(f"{kind}-{orientation}",f"{title} · {orientation.upper()}","Architecture",sprite,(36 if orientation=="x" else 35,78),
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


def dual_desk(s):
    for x,y in [(-.95,-.45),(.81,-.45),(-.95,.32),(.81,.32)]:
        s.box(x,y,0,.14,.14,16,METAL)
    s.box(-1.0,-.53,15,2.0,1.02,4,WOOD)
    for x in (-.82,.10):
        s.box(x+.26,-.33,19,.3,.3,2,DARK)
        s.box(x+.35,-.33,21,.12,.12,5,METAL)
        s.box(x,-.48,25,.85,.16,12,DARK)
        s.poly([(x+.07,-.32,26),(x+.78,-.32,26),(x+.78,-.32,36),(x+.07,-.32,36)],"#1b344e")
        for z,c in [(33,BLUE),(30,TEAL),(28,"#ad8b65")]:
            s.poly([(x+.12,-.32,z),(x+.56,-.32,z),(x+.56,-.32,z+1),(x+.12,-.32,z+1)],c)
    s.box(-.40,.10,19,.8,.23,1,("#c3cbd3","#778b9e","#556779"))
    s.box(.55,.14,19,.20,.24,2,METAL)


def sofa(s):
    fabric=("#52708b","#3b526c","#2d415c")
    for x,y in [(-.92,-.43),(.80,-.43),(-.92,.33),(.80,.33)]:
        s.box(x,y,0,.12,.12,4,WOOD)
    s.box(-1.0,-.54,4,2.0,1.08,9,fabric)
    s.box(-1.0,-.54,13,2,.22,15,fabric)
    for x in (-.82,.01):
        s.box(x,-.29,13,.81,.70,4,("#6b889b","#4a657f","#3b546f"))
    s.box(-1.0,-.30,13,.20,.84,9,fabric)
    s.box(.80,-.30,13,.20,.84,9,fabric)
    s.box(.45,-.2,17,.3,.21,5,("#c3915d","#936e51","#6d5044"))


def coffee_table(s):
    for x,y in [(-.60,-.35),(.47,-.35),(-.60,.22),(.47,.22)]:
        s.box(x,y,0,.13,.13,8,METAL)
    s.box(-.72,-.45,8,1.44,.90,3,WOOD)
    s.box(-.32,-.15,11,.45,.31,1,("#d0d5d1","#85919e","#647d97"))
    s.box(.27,.06,11,.18,.18,5,("#ece3d4","#b5aa9b","#8c8580"))
    s.box(.30,.09,16,.12,.12,1,("#765644","#654735","#654735"))


def cabinet(s):
    s.box(-.48,-.40,0,.96,.80,29,METAL)
    for z in (3,12,21):
        s.poly([(-.41,.40,z),(.41,.40,z),(.41,.40,z+7),(-.41,.40,z+7)],"#415673",INK)
        s.poly([(-.15,.40,z+4),(.15,.40,z+4),(.15,.40,z+5),(-.15,.40,z+5)],"#b5c5d2")
    s.box(-.42,-.28,29,.4,.48,2,("#c2b7a2","#7f736b","#6b6062"))


def whiteboard(s):
    for x in (-.73,.62):
        s.box(x,-.32,0,.12,.65,3,METAL)
        s.box(x,-.07,3,.12,.12,27,METAL)
    s.box(-.82,-.22,30,1.64,.20,14,("#c6d0d4","#7e8d9b","#556b7e"))
    s.poly([(-.73,-.02,31),(.73,-.02,31),(.73,-.02,43),(-.73,-.02,43)],"#dce3dd",INK)
    for x,c in [(-.60,"#b58a5d"),(-.13,"#518f87"),(.34,"#7b87b6")]:
        s.poly([(x,-.02,35),(x+.26,-.02,35),(x+.26,-.02,41),(x,-.02,41)],c)
    s.poly([(-.65,-.02,32),(.58,-.02,32),(.58,-.02,33),(-.65,-.02,33)],"#667d88")
    s.box(-.68,-.01,29,1.36,.16,2,METAL)


def printer(s):
    s.box(-.65,-.44,0,1.3,.88,17,DARK)
    s.box(-.55,-.38,17,1.1,.76,10,("#8e9da9","#52677b","#3e5368"))
    s.box(-.46,-.30,27,.92,.60,3,("#b0bbc0","#627688","#536578"))
    s.poly([(-.42,.38,20),(.42,.38,20),(.42,.38,23),(-.42,.38,23)],INK)
    s.box(-.35,.12,20,.7,.36,1,("#edf1e8","#b6bfb9","#8b9695"))
    s.box(.31,-.2,30,.13,.11,1,(TEAL,"#498979","#3b6c65"))


def coffee_station(s):
    s.box(-.75,-.42,0,1.5,.84,18,WOOD)
    s.box(-.68,-.35,18,.75,.68,2,("#a4aab0","#52667a","#3b5268"))
    s.box(-.63,-.30,20,.63,.52,15,DARK)
    s.poly([(-.56,.22,24),(-.07,.22,24),(-.07,.22,33),(-.56,.22,33)],"#526a7e")
    s.poly([(-.50,.22,27),(-.15,.22,27),(-.15,.22,30),(-.50,.22,30)],INK)
    s.box(-.42,.02,21,.24,.22,5,("#e8e4d6","#b3aaa0","#888178"))
    s.box(.25,-.16,18,.4,.4,3,("#7e91a1","#50647a","#364d62"))
    s.box(.34,-.05,21,.22,.22,6,("#e8e4d6","#b3aaa0","#888178"))


def audio_station(s):
    for x,y in [(-.85,-.42),(.72,-.42),(-.85,.30),(.72,.30)]:
        s.box(x,y,0,.12,.12,15,METAL)
    s.box(-.90,-.48,14,1.80,.96,4,WOOD)
    s.box(-.76,-.03,18,1.52,.41,4,DARK)
    for i in range(12):
        x=-.71+i*.116
        s.poly([(x,.01,22),(x+.095,.01,22),(x+.095,.30,22),(x,.30,22)],"#dae0df")
        if i%5 not in (2,4):
            s.poly([(x+.07,.01,23),(x+.12,.01,23),(x+.12,.16,23),(x+.07,.16,23)],INK)
    for x in (-.68,.36):
        s.box(x,-.42,18,.35,.33,13,DARK)
        s.poly([(x+.05,-.09,22),(x+.30,-.09,22),(x+.30,-.09,29),(x+.05,-.09,29)],"#17243a")
        s.d.ellipse([s.p(x+.175,-.09,25)[0]-2,s.p(x+.175,-.09,25)[1]-2,s.p(x+.175,-.09,25)[0]+2,s.p(x+.175,-.09,25)[1]+2],fill="#8296a8")


def drafting_table(s):
    for x,y in [(-.69,-.46),(.54,-.46),(-.69,.28),(.54,.28)]:
        s.box(x,y,0,.15,.15,18,METAL)
    s.box(-.78,-.55,17,1.56,1.05,3,WOOD)
    s.poly([(-.77,-.48,31),(.77,-.48,31),(.77,.46,20),(-.77,.46,20)],"#b18c61",INK)
    s.poly([(-.65,-.33,29),(.45,-.33,29),(.45,.28,22),(-.65,.28,22)],"#e5dac7",INK)
    for x in (-.45,-.15,.15):
        s.poly([(x,-.22,28),(x+.11,-.22,28),(x+.11,.14,24),(x,.14,24)],"#718a9b")
    s.box(.53,.27,22,.13,.18,2,("#e3ad65","#926c48","#624a3f"))


def zen_stone(s):
    # Asymmetric boulder with three faceted material ramps.
    x,y=s.p(0,0,0)
    s.d.polygon([(x-14,y-1),(x-9,y-11),(x+2,y-17),(x+13,y-9),(x+15,y),(x+5,y+7),(x-10,y+5)],fill="#53636a",outline=INK)
    s.d.polygon([(x-9,y-11),(x+2,y-17),(x+13,y-9),(x+1,y-5)],fill="#8b9998")
    s.d.polygon([(x+1,y-5),(x+13,y-9),(x+15,y),(x+5,y+7),(x+1,y+2)],fill="#364d53")
    s.d.line([(x-10,y-3),(x-6,y-6),(x-2,y-4)],fill="#748a77",width=2)


def garden_lantern(s):
    s.box(-.35,-.35,0,.7,.7,4,("#74817c","#435853","#344b49"))
    s.box(-.12,-.12,4,.24,.24,16,("#7a8884","#4c6660","#344c4b"))
    s.box(-.35,-.35,20,.7,.7,3,("#798783","#48605c","#3b514c"))
    s.box(-.24,-.24,23,.48,.48,10,(GOLD,AMBER,"#b97c44"))
    s.box(-.33,-.33,31,.66,.66,4,("#788782","#4d6460","#3c514c"))
    s.box(-.22,-.22,35,.44,.44,3,("#8c9a93","#596b64","#455c53"))


def chibi(direction):
    img,d=blank(32,48)
    back=direction in ("nw","ne")
    right=direction in ("se","ne")
    def poly(points, fill, outline=None):
        points=[(31-x,y) for x,y in points] if right else points
        d.polygon(points,fill=fill,outline=outline)
    def rect(x0,y0,x1,y1,fill):
        if right: x0,x1=31-x1,31-x0
        d.rectangle([x0,y0,x1,y1],fill=fill)
    skin="#f1bf96"; shade="#ce8d70"; darkskin="#a76a59"; light="#ffdab3"
    hair="#3d2b37"; hairlight="#88564c"; hairmid="#5b3c40"
    suit="#36576c"; suitlight="#587b8d"; suitshade="#243b54"
    # Body, layered hems and boots, with hands separated from sleeves.
    poly([(10,36),(16,36),(16,43),(13,46),(7,46),(6,43),(9,40)],"#223147",INK)
    poly([(17,36),(23,35),(24,41),(25,44),(23,46),(17,46),(16,43)],"#17263b",INK)
    rect(8,43,13,44,"#748795")
    rect(18,43,22,44,"#516879")
    poly([(11,25),(20,24),(25,27),(27,33),(24,38),(16,41),(7,37),(5,30)],suit,INK)
    poly([(9,27),(12,27),(12,35),(8,37),(5,34),(5,30)],suitlight,INK)
    poly([(23,28),(26,29),(28,34),(25,37),(22,34)],suitshade,INK)
    poly([(5,34),(8,33),(10,35),(9,38),(6,39),(4,37)],skin,INK)
    poly([(25,34),(28,35),(28,37),(26,39),(23,37)],shade,INK)
    poly([(12,23),(19,23),(20,27),(16,30),(11,26)],shade,INK)
    if back:
        poly([(10,28),(17,30),(23,27),(22,31),(17,33),(10,31)],suitshade)
        rect(10,35,20,36,"#29465a")
    else:
        poly([(12,26),(16,29),(20,25),(18,33),(14,33)],"#dbe6ed")
        rect(15,29,16,35,AMBER)
        rect(19,31,21,32,"#b2c6d5")
        rect(19,33,21,33,"#7993aa")
    # Large 22px head, one-pixel contour, lit cheek and shadowed temple.
    poly([(7,5),(13,2),(21,3),(26,7),(28,12),(27,20),(23,25),(16,27),(9,24),(5,20),(3,14),(4,9)],hair,INK)
    if back:
        poly([(5,9),(10,5),(17,4),(24,7),(26,11),(24,19),(20,23),(13,24),(7,21),(5,16)],hairmid)
        poly([(7,8),(12,5),(20,6),(23,9),(17,9),(11,11),(6,13)],hairlight)
        poly([(7,12),(13,10),(20,11),(23,13),(20,15),(12,14)],hair)
        poly([(5,16),(8,17),(9,21),(7,22),(5,20)],shade,INK)
        poly([(19,23),(24,20),(25,23),(22,25),(19,25)],darkskin)
    else:
        poly([(7,10),(12,8),(17,9),(24,11),(26,15),(25,21),(21,25),(15,26),(9,23),(5,19),(5,14)],skin,INK)
        poly([(7,12),(12,10),(17,11),(20,13),(19,15),(9,16),(6,17)],light)
        poly([(24,12),(26,15),(25,21),(21,25),(17,25),(21,21),(22,15)],shade)
        poly([(5,9),(9,5),(14,4),(21,5),(25,8),(27,12),(25,15),(22,12),(19,10),(15,9),(12,13),(7,15),(5,17),(4,13)],hairmid,INK)
        poly([(7,8),(12,5),(18,5),(22,7),(20,8),(14,7),(10,10),(6,12)],hairlight)
        # Separate brows, cream sclera and dark pupils. No single dark blob.
        rect(8,14,12,14,hair)
        rect(16,13,20,13,hair)
        rect(8,16,12,18,"#fff4e0")
        rect(16,15,20,17,"#fff4e0")
        rect(9,16,10,18,"#132136")
        rect(17,15,18,17,"#132136")
        rect(9,16,9,16,"#a3ced5")
        rect(17,15,17,15,"#a3ced5")
        rect(13,18,14,20,shade)
        rect(12,20,14,20,light)
        rect(8,20,10,20,"#e5a17f")
        rect(18,20,20,20,"#e5a17f")
        rect(13,22,17,22,"#70434a")
        rect(14,23,16,23,"#ffd2a5")
        poly([(24,15),(27,15),(28,18),(26,21),(24,20)],shade,INK)
        rect(25,17,26,18,light)
    add("agent-neutral-"+direction,"Agent pose · "+direction.upper(),"Character base",img,(16,46),[1,1],direction,anchor="feet",animation="idle-pose")


def generate():
    floor("floor-office","Office floor",("#344358","#26354a","#45566d"),"boards")
    floor("floor-corridor","Corridor floor",("#415169","#2a384b","#576a82"),"stone")
    floor("floor-review","Review room floor",("#625044","#4a3c3c","#78644f"),"boards")
    floor("floor-server","Infrastructure floor",("#35414c","#27313f","#516071"),"stone")
    floor("garden-grass","Garden grass",("#315948","#28483f","#47735a"),"garden")
    floor("garden-gravel","Zen gravel",("#6f6e66","#4a5353","#8b8b79"),"gravel")
    floor("floor-parquet","Warm parquet",("#765e4d","#523f3b","#9d7a55"),"parquet")
    floor("floor-checker","Checker ceramic",("#3b4a5f","#233348","#69788a"),"checker")
    floor("floor-carpet","Deep blue carpet",("#303b57","#232f49","#414d6a"),"carpet")
    floor("floor-concrete","Slate concrete",("#46515d","#343d4a","#63717e"),"concrete")
    floor("garden-paver","Garden stone path",("#6d777b","#414e57","#95a09b"),"paver")
    floor("garden-water","Ornamental pool",("#245471","#183d58","#547f96"),"water")
    floor("garden-flowers","Flower bed",("#36594b","#283f3b","#648768"),"flowers")
    for kind,title in [("wall","Full wall"),("door-closed","Closed door"),("door-open","Open door"),("window","Window wall"),("window-mask","Window effect mask")]:
        wall(kind,title)
    for id,title,fn in [("desk-workstation","Workstation",desk),("chair-office","Office chair",chair),("shelf-books","Bookshelf",bookshelf),("plant-pot","Potted plant",plant),("lamp-floor","Amber floor lamp",lamp),("server-rack","Server rack",server),("table-review","Review table",review),("bench-garden","Garden bench",bench)]:
        furniture(id,title,fn)
    for id,title,fn in [
        ("desk-dual-monitor","Dual monitor workstation",dual_desk),
        ("sofa-lounge","Lounge sofa",sofa),("table-coffee","Coffee table",coffee_table),
        ("cabinet-files","Filing cabinet",cabinet),("board-planning","Planning whiteboard",whiteboard),
        ("printer-copier","Printer / copier",printer),("coffee-station","Coffee station",coffee_station),
        ("audio-workstation","Audio workstation",audio_station),
        ("desk-drafting","Drafting table",drafting_table),
        ("garden-stone","Zen garden stone",zen_stone),("garden-lantern","Stone garden lantern",garden_lantern),
    ]:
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
