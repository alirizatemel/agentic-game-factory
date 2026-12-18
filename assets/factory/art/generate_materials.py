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
        # Identical oak-and-smoked-glass door leaf in either state.
        # Local u=0 is the hinge; u=1 is the handle edge. Swing before
        # painting the frame so the lintel never gets covered by the leaf.
        hinge=p(.83,2)
        end=(hinge[0]+21,hinge[1]-10) if kind=="door-open" else p(.17,2)
        def q(u,z):
            return round(hinge[0]+(end[0]-hinge[0])*u),round(hinge[1]+(end[1]-hinge[1])*u-z)
        def leaf(u0,u1,z0,z1,col,outline=None):
            d.polygon([q(u0,z0),q(u1,z0),q(u1,z1),q(u0,z1)],fill=col,outline=outline)
        def grain(u0,z0,u1,z1,col):
            d.line([q(u0,z0),q(u1,z1)],fill=col)
        def draw_leaf():
            leaf(0,1,0,46,"#815739",INK)
            leaf(.05,.95,1,45,"#ab7950")
            leaf(.13,.87,3,20,"#704a35", "#563a30")
            leaf(.21,.79,5,18,"#936340")
            grain(.25,17,.75,17,"#c29563")
            grain(.27,6,.27,16,"#a87950")
            leaf(.13,.87,23,42,"#493e3a",INK)
            leaf(.22,.78,25,40,"#42677b")
            leaf(.26,.74,27,38,"#5d8794")
            grain(.25,38,.74,31,"#87a8ad")
            grain(.25,35,.74,28,"#71949b")
            grain(.20,40,.80,40,"#d1a36c")
            grain(.13,22,.86,22,"#cf9f66")
            grain(.06,2,.06,44,"#c28e58")
            leaf(.79,.93,18,26,"#593f30")
            leaf(.81,.91,19,25,"#ad854e")
            grain(.74,23,.94,23,"#ffe2aa")
            grain(.75,22,.93,22,"#d6ab69")
            # Bevel on the free edge and small brass hinges.
            grain(.99,1,.99,45,"#583a2f")
            for z in (9,36):
                grain(.02,z,.02,z+3,"#d5aa72")
        if kind=="door-open":
            draw_leaf()
        # Recessed reveal, raised wood casing, lit header and metal threshold.
        panel(0,.11,0,64,NAVY,INK)
        panel(.89,1,0,64,NAVY,INK)
        panel(.11,.89,50,64,NAVY,INK)
        panel(0,1,60,64,"#50657c")
        d.polygon([p(0,64),p(1,64),(54,20),(22,4)],fill="#7c8b9a")
        line(.07,56,.93,56,"#354964")
        panel(.08,.92,48,53,"#664630",INK)
        panel(.10,.90,50,52,"#bd8c58")
        panel(.10,.17,0,50,"#ab774b",INK)
        panel(.83,.90,0,50,"#88603f",INK)
        line(.12,3,.12,49,"#d6a46c")
        line(.89,3,.89,49,"#c08a55")
        panel(.17,.83,0,2,"#bca587")
        line(.17,1,.83,1,"#e6d0a7")
        if kind=="door-closed":
            draw_leaf()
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
    # Tall vertical props require headroom, not cropping or resizing. Their
    # world-space base stays at the same logical center.
    if id in {"shelf-books","lamp-floor","server-rack","board-planning","desk-dual-monitor","audio-workstation"}:
        frame,pivot=(64,72),(32,56)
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
    # Five-spoke swivel base; the caster wheels sit on the floor.
    for x,y in [(-.58,-.20),(-.10,-.59),(.57,-.15),(.32,.53),(-.47,.43)]:
        s.d.line([s.p(0,0,3),s.p(x,y,3)],fill="#6a7e90",width=2)
        s.box(x-.045,y-.055,0,.16,.16,3,("#596a80","#27384b","#1a2738"))
    s.box(-.10,-.10,3,.20,.20,9,METAL)
    s.box(-.45,-.45,12,.90,.90,4,("#597285","#31445d","#23364d"))
    s.box(-.45,-.45,16,.90,.20,15,("#647d97","#344c66","#26374f"))
    s.box(-.41,-.24,18,.82,.10,10,("#728b9e","#4a6177","#31445d"))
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
    s.box(-.32,-.32,0,.64,.64,3,METAL)
    s.box(-.055,-.055,3,.11,.11,30,METAL)
    # Four faces of a tapered shade. Lower lip sits above the pole.
    s.poly([(-.38,.38,31),(.38,.38,31),(.23,.23,42),(-.23,.23,42)],"#aa6f3d",INK)
    s.poly([(.38,-.38,31),(.38,.38,31),(.23,.23,42),(.23,-.23,42)],"#c68b50",INK)
    s.poly([(-.23,-.23,42),(.23,-.23,42),(.23,.23,42),(-.23,.23,42)],"#e3b06f",INK)
    s.poly([(-.32,.38,32),(.32,.38,32),(.30,.36,35),(-.30,.36,35)],GOLD)
    s.poly([(.38,-.32,32),(.38,.32,32),(.36,.30,35),(.36,-.30,35)],AMBER)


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
    s.poly([(.24,-.28,17),(.61,-.28,17),(.59,-.25,24),(.34,-.25,25),(.23,-.25,23)],"#c3915d",INK)
    s.poly([(.32,-.25,19),(.54,-.25,19),(.51,-.25,23),(.34,-.25,23)],"#e1ae73")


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
    for x in (-.66,.05):
        s.poly([(x,.42,2),(x+.60,.42,2),(x+.60,.42,15),(x,.42,15)],"#78583f",INK)
        s.poly([(x+.44,.42,11),(x+.51,.42,11),(x+.51,.42,13),(x+.44,.42,13)],"#c1b5a1")
    # Appliance on worktop with visible opening and drip tray.
    s.box(-.68,-.35,18,.76,.68,2,("#a4aab0","#52667a","#3b5268"))
    s.box(-.63,-.30,20,.65,.52,15,DARK)
    s.poly([(-.57,.22,23),(-.04,.22,23),(-.04,.22,32),(-.57,.22,32)],"#45586c",INK)
    s.poly([(-.50,.22,23),(-.11,.22,23),(-.11,.22,29),(-.50,.22,29)],"#142139")
    s.poly([(-.37,.22,28),(-.21,.22,28),(-.21,.22,29),(-.37,.22,29)],"#aec1d0")
    s.box(-.42,.02,20,.20,.20,5,("#e8e4d6","#b3aaa0","#888178"))
    s.box(.26,-.10,18,.24,.24,6,("#e8e4d6","#b3aaa0","#888178"))
    px,py=s.p(.50,.07,22)
    s.d.line([(px,py-1),(px+2,py-1),(px+2,py+2),(px,py+2)],fill="#b3aaa0",width=1)


def audio_station(s):
    # Broad studio desk, stereo nearfield speakers, DAW display and
    # dedicated multichannel mixing surface. All equipment rests on the desk.
    for x,y in [(-.88,-.39),(.77,-.39),(-.88,.34),(.77,.34)]:
        s.box(x,y,0,.13,.13,17,METAL)
    s.box(-.95,-.50,16,1.90,1.00,4,WOOD)
    # Monitor stand plus 16:9 DAW display. The visible screen is a real
    # vertical plane, not a frontal icon pasted over the isometric desk.
    s.box(-.20,-.38,20,.40,.30,2,METAL)
    s.box(-.06,-.32,22,.12,.10,5,DARK)
    s.box(-.43,-.47,26,.86,.12,19,("#8396a7","#3b4b60","#25364a"))
    def screen(x0,x1,z0,z1,col):
        s.poly([(x0,-.35,z0),(x1,-.35,z0),(x1,-.35,z1),(x0,-.35,z1)],col)
    screen(-.36,.36,28,43,"#102c43")
    for z,col in [(40,"#70c6bd"),(35,"#e5ae68"),(30,"#76a9d9")]:
        screen(-.32,.32,z-2,z+2,"#263f50")
        wave=[(s.p(-.30+i*.075,-.35,z+v)) for i,v in enumerate([0,1,-1,2,-2,1,-1,1,0])]
        s.d.line(wave,fill=col)
    # Speaker cabinets with a distinct tweeter and larger woofer cone.
    for x in (-.91,.52):
        s.box(x,-.47,20,.39,.35,17,("#64758a","#2c3a4c","#1a293b"))
        for z,r in [(31,2),(25,3)]:
            px,py=s.p(x+.19,-.12,z)
            s.d.ellipse((px-r,py-r,px+r,py+r),fill="#101a28",outline="#8a9aa8")
            s.d.ellipse((px-1,py-1,px+1,py+1),fill="#658095")
        px,py=s.p(x+.32,-.12,21)
        s.d.point((px,py),fill=TEAL)
    # Sloped console: upper bank of lit knobs and VU meters; lower bank
    # of six long fader tracks with light caps, unmistakably a mixer.
    s.box(-.82,-.02,20,1.64,.46,3,("#51677b","#263748","#1c2b3e"))
    s.poly([(-.82,-.02,25),(.82,-.02,25),(.82,.43,23),(-.82,.43,23)],"#263b4c",INK)
    for i in range(6):
        x=-.69+i*.275
        s.box(x,.01,25,.10,.10,1,("#b0bdc2","#587286","#506171"))
        px,py=s.p(x+.05,.14,24)
        s.d.point((px,py),fill=TEAL if i%3 else GOLD)
        s.d.line([s.p(x+.05,.20,24),s.p(x+.05,.40,23)],fill="#0d1a27",width=1)
        y=.24+(i%3)*.065
        s.poly([(x-.03,y,24),(x+.13,y,24),(x+.13,y+.07,24),(x-.03,y+.07,24)],"#e3e5df")


def drafting_table(s):
    # Stable cross-braced frame. Rear uprights meet the raised top, front
    # legs meet the low edge; no floating sloped drawing board.
    for x in (-.70,.56):
        s.box(x,-.45,0,.14,.14,30,METAL)
        s.box(x,.33,0,.14,.14,20,METAL)
        s.poly([(x,.33,7),(x,-.45,7),(x,-.45,10),(x,.33,10)],"#647d97",INK)
    s.poly([(-.78,-.53,31),(.78,-.53,31),(.78,.48,20),(-.78,.48,20)],"#b18c61",INK)
    s.poly([(-.78,.48,20),(.78,.48,20),(.78,.48,17),(-.78,.48,17)],"#654735",INK)
    s.poly([(.78,-.53,31),(.78,.48,20),(.78,.48,17),(.78,-.53,28)],"#77563e",INK)
    s.poly([(-.64,-.36,29),(.44,-.36,29),(.44,.31,22),(-.64,.31,22)],"#e5dac7",INK)
    for x in (-.45,-.15,.15):
        s.poly([(x,-.20,28),(x+.07,-.20,28),(x+.07,.17,24),(x,.17,24)],"#718a9b")
    s.poly([(-.77,.47,21),(.77,.47,21),(.77,.48,19),(-.77,.48,19)],"#c49c6e",INK)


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


CHARACTER_PROFILES = {
    "neutral": {
        "label": "Studio lead", "skin": ("#f1bf96","#ce8d70","#a76a59","#ffdab3"),
        "hair": ("#3d2b37","#88564c","#5b3c40"), "clothes": ("#36576c","#587b8d","#243b54"),
        "style": "formal", "feature": "none",
    },
    "coder": {
        "label": "Coder", "skin": ("#e7b592","#c38a71","#9a6655","#ffcfaa"),
        "hair": ("#26303c","#536779","#394759"), "clothes": ("#3d566a","#668497","#283d52"),
        "style": "hoodie", "feature": "glasses",
    },
    "designer": {
        "label": "Designer", "skin": ("#f1c39c","#cf9177","#ab6c59","#ffe0bc"),
        "hair": ("#703d36","#c0805a","#9c5942"), "clothes": ("#356c62","#6c9d88","#284d4b"),
        "style": "scarf", "feature": "bob",
    },
    "producer": {
        "label": "Producer", "skin": ("#d7a585","#b47c65","#89584c","#efc09d"),
        "hair": ("#4c4c58","#a9afb6","#777e89"), "clothes": ("#3b435e","#65728c","#293348"),
        "style": "formal", "feature": "silver",
    },
    "sound": {
        "label": "Sound designer", "skin": ("#c68b68","#a96f56","#80513f","#e6b08a"),
        "hair": ("#392b36","#715254","#4e3b47"), "clothes": ("#63506f","#897494","#453b59"),
        "style": "hoodie", "feature": "headphones",
    },
    "qa": {
        "label": "QA specialist", "skin": ("#a97657","#82523e","#603b30","#cc9b76"),
        "hair": ("#28252e","#5a4854","#40313d"), "clothes": ("#927047","#bd995f","#684c3d"),
        "style": "jacket", "feature": "curls",
    },
    "artist": {
        "label": "Concept artist", "skin": ("#f1c7ac","#d59a85","#a86b64","#ffdfc8"),
        "hair": ("#45313b","#9b695e","#6c464b"), "clothes": ("#76515a","#a77a77","#523b49"),
        "style": "scarf", "feature": "long-hair",
    },
    "builder": {
        "label": "Build specialist", "skin": ("#d3a17f","#b37f64","#895949","#f2c3a0"),
        "hair": ("#4a332d","#92705b","#6e4b3e"), "clothes": ("#536047","#84916b","#384b3c"),
        "style": "jacket", "feature": "beard",
    },
}


def chibi(direction, base="neutral"):
    img,d=blank(32,48)
    back=direction in ("nw","ne")
    right=direction in ("se","ne")
    def poly(points, fill, outline=None):
        points=[(31-x,y) for x,y in points] if right else points
        d.polygon(points,fill=fill,outline=outline)
    def rect(x0,y0,x1,y1,fill):
        if right: x0,x1=31-x1,31-x0
        d.rectangle([x0,y0,x1,y1],fill=fill)
    profile=CHARACTER_PROFILES[base]
    skin,shade,darkskin,light=profile["skin"]
    hair,hairlight,hairmid=profile["hair"]
    suit,suitlight,suitshade=profile["clothes"]
    feature=profile["feature"]
    style=profile["style"]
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
    if style=="hoodie":
        if back:
            poly([(9,26),(15,26),(22,25),(23,29),(18,33),(12,33),(8,29)],suitshade,INK)
        else:
            poly([(10,26),(16,30),(21,26),(20,35),(12,35)],suit,INK)
            rect(13,30,13,34,"#c6d0d8")
            rect(19,29,19,33,"#c6d0d8")
            rect(13,36,19,37,suitshade)
    elif style=="scarf":
        poly([(10,26),(16,28),(22,25),(23,29),(18,31),(18,36),(15,36),(14,30),(10,30)],"#a98158" if base=="designer" else "#d0a291",INK)
    elif style=="jacket":
        if back:
            poly([(9,28),(16,31),(23,28),(22,37),(10,37)],suit,INK)
            rect(11,32,21,32,suitlight)
        else:
            poly([(11,26),(16,29),(20,25),(19,38),(13,39)],"#d0c4ae",INK)
            rect(16,30,16,38,suitshade)
            rect(19,32,21,33,suitlight)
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
        # Soft facial features at the native 32px scale: the far eye
        # is narrower, the nearer eye has a small warm catchlight.
        rect(10,14,12,14,hairmid)
        rect(17,13,19,13,hairmid)
        for x,y,w in [(10,16,2),(17,15,3)]:
            rect(x-1,y+1,x-1,y+1,"#e8c9ac")
            rect(x,y,x+w-1,y+2,"#392b36")
            rect(x+w-1,y+1,x+w-1,y+2,"#65464b")
            rect(x,y,x,y,"#f6d8b9")
        rect(13,19,13,19,shade)
        rect(13,20,14,20,light)
        rect(9,20,10,20,shade)
        rect(19,19,20,19,shade)
        smile="#934f4b" if base in ("neutral","coder","designer","artist") else "#75443d"
        # A gentle closed smile for most, a slightly broader smile for
        # the more expressive profiles; no long straight frown.
        rect(12,22,12,22,smile)
        rect(13,23,16,23,smile)
        rect(17,22,17,22,smile)
        if base in ("designer","sound","qa","artist"):
            rect(13,22,16,22,"#bc7865")
            rect(14,23,15,23,"#e3a18b")
        rect(14,25,15,25,light)
        poly([(24,15),(27,15),(28,18),(26,21),(24,20)],shade,INK)
        rect(25,17,26,18,light)
    # Hairstyle silhouettes and readable role-neutral accessories. The
    # rear-facing pixels are retained while front expressions are refined.
    if feature in ("bob","long-hair"):
        # Back hair continues past the jaw, and front side locks frame the face.
        if back:
            poly([(5,14),(9,17),(12,24),(20,24),(25,18),(27,15),(28,27),(25,31),(9,31),(4,28)],hair,INK)
            poly([(7,16),(11,22),(12,29),(8,29)],hairmid)
            poly([(23,20),(25,17),(25,28),(22,30)],hairmid)
        else:
            poly([(4,13),(7,10),(9,13),(8,21),(10,26),(9,30),(5,29),(3,24)],hairmid,INK)
            poly([(23,10),(26,11),(28,14),(29,23),(27,29),(23,28),(24,23),(26,18)],hair,INK)
            rect(5,17,5,24,hairlight)
        if feature=="long-hair":
            poly([(24,17),(27,18),(29,22),(29,32),(26,35),(23,33),(25,24)],hair,INK)
            rect(27,25,27,31,hairmid)
            # Small beret at a diagonal, leaving the front face visible.
            poly([(4,6),(9,2),(18,1),(25,4),(27,7),(22,9),(13,7),(5,10)],"#51394e",INK)
            poly([(7,5),(12,3),(19,3),(23,5),(17,6),(10,6)],"#8c687e")
            rect(16,0,18,1,"#51394e")
    elif feature=="curls":
        for x,y in [(6,8),(9,5),(13,4),(17,3),(21,5),(25,8)]:
            poly([(x-2,y),(x,y-2),(x+2,y),(x+2,y+2),(x,y+3),(x-2,y+2)],hairmid,INK)
            rect(x-1,y-1,x,y-1,hairlight)
    elif feature=="silver":
        # Salt-and-pepper side part, swept forelock.
        poly([(6,10),(9,5),(15,3),(21,5),(24,8),(20,9),(15,7),(11,11)],hairlight,INK)
        if not back:
            rect(7,12,8,15,hairlight)
    elif feature=="beard":
        if not back:
            poly([(7,21),(10,23),(14,24),(18,24),(22,21),(22,24),(19,27),(14,28),(9,26)],hairmid,INK)
            rect(12,23,17,24,skin)
            rect(13,24,16,24,"#74453c")
            rect(17,23,17,23,"#74453c")
            rect(14,26,18,26,hairlight)
        poly([(5,8),(9,4),(15,2),(23,3),(27,8),(26,12),(4,12)],"#4d5b50",INK)
        rect(6,9,25,10,"#879279")
    if feature in ("glasses","silver") and not back:
        # Rim tracks the two eye regions; clear sclera/pupils remain visible.
        for x,y in [(8,15),(15,14)]:
            rect(x+1,y,x+5,y,"#635c59")
            rect(x+1,y+4,x+5,y+4,"#635c59")
            rect(x,y+1,x,y+3,"#635c59")
            rect(x+6,y+1,x+6,y+3,"#635c59")
        rect(14,16,15,16,"#635c59")
        rect(21,15,24,15,"#635c59")
    if feature=="headphones":
        poly([(3,12),(3,8),(8,3),(15,1),(23,2),(28,7),(29,12),(27,12),(26,8),(22,5),(15,4),(9,5),(6,9),(6,12)],"#566d83",INK)
        poly([(2,13),(5,12),(8,15),(8,21),(6,23),(3,21)],"#27374d",INK)
        rect(4,15,6,19,"#778ba1")
        poly([(25,13),(28,12),(30,15),(30,20),(28,22),(25,21)],"#27374d",INK)
        rect(27,15,28,19,"#778ba1")
    title=profile["label"]+" · "+direction.upper()
    add("agent-"+base+"-"+direction,title,"Character base",img,(16,46),[1,1],direction,
        anchor="feet",animation="idle-pose",characterBase=base,characterLabel=profile["label"])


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
    for base in CHARACTER_PROFILES:
        for direction in ("ne","se","sw","nw"):
            chibi(direction,base)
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
