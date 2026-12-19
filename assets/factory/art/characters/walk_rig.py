"""Art-directed 8-cel articulated Cozy Chibi walk.

Each foot follows contact, weight transfer, passing and lift. The knee is
a separately posed joint, not a row-scaling artefact. Native pixel clusters
are drawn from each original outfit palette; the original head is untouched.
"""
from PIL import Image, ImageDraw

# (hip seam, hip y, outline, trouser light, trouser shadow, boot, boot light).
# These are sampled from the approved SE and NE pose, not an invented palette.
RIGS={
 'neutral': {'se':(16,37,'0b070a','704e3e','6d4637','573029','60352c'),'ne':(16,37,'0b0609','6e4c3c','684437','4a2d2d','5c322a')},
 'coder': {'se':(17,37,'0a060a','4d4045','42333b','2e252e','362e3b'),'ne':(16,37,'090509','554144','3e3037','312732','392c34')},
 'designer': {'se':(17,37,'0e070a','e3c4a7','c19373','552c24','65372c'),'ne':(15,37,'0c0709','e2c2a4','bb957d','68372c','783d2f')},
 'producer': {'se':(18,37,'080307','79605d','715858','4c2d2a','624a4a'),'ne':(17,37,'0c060a','88706b','79605d','4d2f2b','5f4a4e')},
 'sound': {'se':(17,37,'0d0609','433f4b','3d3a45','452924','4f3637'),'ne':(16,37,'0e070a','3e3b48','2c2529','452a25','503634')},
 'qa': {'se':(16,36,'0b0609','574845','483735','462a25','6b3929'),'ne':(16,36,'0f080b','494449','3c2d2d','523027','442924')},
 'artist': {'se':(18,38,'0c0609','cda484','c79573','502820','763b2b'),'ne':(17,37,'090406','d3aa89','d1a786','4d2821','5b2e23')},
 'builder': {'se':(15,36,'0d060a','4b3a38','49393a','4a2d24','603f33'),'ne':(15,36,'0d070a','4b3a3a','49393a','462a26','4c312b')},
}
# One leg through a complete gait, relative to right-facing hip. A foot
# planted on the ground trails from +4 to -4. During the swing, the knee
# leads the ankle and the sole lifts; this explicitly bends and extends
# the knee. Values: ankle horizontal, knee horizontal, knee lift, foot lift.
GAIT=(
 ( 4, 2, 0,0),  # contact: heel ahead
 ( 2, 3, 0,0),  # down: weight over flexed front knee
 ( 0, 0, 0,0),  # passing: supporting leg vertical
 (-2,-1, 0,0),  # extension: toe behind
 (-4,-2, 0,0),  # rear toe releases
 (-2, 1,-1,2),  # knee swings forward, heel lifts behind it
 ( 1, 4,-1,3),  # passing swing: visibly bent knee
 ( 3, 3, 0,1),  # reaching forward, heel ready to touch
)
BOB=(0,1,0,-1,0,1,0,-1)

def rgba(h):return tuple(bytes.fromhex(h))+(255,)

def limb(layer,hip,knee,ankle,edge,color,shade,boot,bootlight,sign,lift):
    """Draw hinged thigh and shin as aligned native 5/3-pixel clusters."""
    d=ImageDraw.Draw(layer)
    pts=[hip,knee,ankle]
    # Round the knee on the native grid, with a dark perimeter. Drawing all
    # outer pixels before the fill keeps the crease continuous.
    d.line(pts, fill=edge,width=5,joint='curve')
    kx,ky=knee
    d.rectangle((kx-1,ky-1,kx+1,ky+1),fill=edge)
    d.line(pts,fill=color,width=3,joint='curve')
    d.point(knee,fill=color)
    # A single shaded bend at the back of the knee, and cuff at the ankle.
    d.point((kx-sign,ky),fill=shade)
    ax,ay=ankle
    # The shoe stays rigid while the joint positions change. The toe points
    # toward travel, and a raised heel has a slightly angled sole.
    shoe=[(-2,-1),(1,-1),(2,0),(3,1),(3,2),(-2,2)]
    if lift>=2:shoe=[(-2,-1),(0,-2),(2,-1),(3,0),(2,2),(-1,2),(-2,1)]
    d.polygon([(ax+sign*x,ay+y) for x,y in shoe],fill=edge)
    d.line([(ax-sign,ay),(ax+sign,ay),(ax+2*sign,ay+1)],fill=boot,width=1)
    d.line([(ax-sign,ay+1),(ax+sign,ay+1)],fill=bootlight,width=1)

def torso_cel(src,seam,hip_y,bob,arm_phase,sign):
    """Keep the face/hair whole; opposing sleeves swing at their shoulders."""
    result=Image.new('RGBA',src.size)
    # Head and upper shoulders move together. No face resampling.
    cut=28
    result.paste(src.crop((0,0,32,cut)),(0,bob))
    # The jacket interior retains outfit detail; outer sleeve/hand clusters
    # rotate by small integer offsets about the shoulder.
    left=seam-4;right=seam+4
    result.paste(src.crop((left,cut,right,hip_y+1)),(left,cut+bob))
    for side,(lo,hi) in enumerate(((0,left),(right,32))):
        swing=arm_phase*(1 if side==0 else -1)*sign
        for y in range(cut,hip_y+1):
            strength=(y-cut)/max(1,hip_y-cut)
            dx=round(swing*strength)
            # one-pixel lift on the forward-swinging hand
            dy=-round(max(0,swing*sign)*strength/2)
            for x in range(lo,hi):
                p=src.getpixel((x,y))
                if p[3] and 0<=x+dx<32 and 0<=y+bob+dy<48:
                    result.putpixel((x+dx,y+bob+dy),p)
    return result

def walk_cels(src,base,direction):
    ref='ne' if direction in ('ne','nw') else 'se'
    seam,hip_y,*colors=RIGS[base][ref]
    sign=1 if direction in ('ne','se') else -1
    # True mirrored geometry but always use each actual approved source head.
    if sign<0:seam=32-seam
    edge,pant,shade,boot,bootlight=map(rgba,colors)
    palette=set(src.get_flattened_data())
    assert all(c in palette for c in (edge,pant,shade,boot,bootlight)),(base,direction)
    near=0 if direction=='se' or direction=='nw' else 1
    # Front-facing directions move down the isometric axis, back-facing up.
    tilt=1 if direction in ('se','sw') else -1
    cels=[]
    for index in range(8):
        bob=BOB[index]
        canvas=Image.new('RGBA',src.size)
        # Far leg first, then near leg so a passing foot can overlap naturally.
        for side in (1-near,near):
            phase=(index+(0 if side==near else 4))%8
            foot_x,knee_x,knee_lift,lift=GAIT[phase]
            hx=seam+(-3 if side==0 else 2)
            hy=hip_y-1+bob
            # Different depth for the near / far foot. Isometric stride
            # shifts the sole along the projected diagonal.
            ground=42+(1 if side==near else 0)
            ay=ground+round(tilt*foot_x/2)-lift
            ax=hx+sign*foot_x
            ky=hy+3+knee_lift
            knee=(hx+sign*knee_x,ky)
            ankle=(ax,ay)
            limb(canvas,(hx,hy),knee,ankle,edge,pant if side==near else shade,shade,boot,bootlight,sign,lift)
        # Arms oppose the forward leg; subtle motion, no digital rubber stretch.
        arm_phase=(2,1,0,-1,-2,-1,0,1)[index]*(-1 if near==0 else 1)
        canvas.alpha_composite(torso_cel(src,seam,hip_y,bob,arm_phase,sign))
        cels.append(canvas)
    return cels
