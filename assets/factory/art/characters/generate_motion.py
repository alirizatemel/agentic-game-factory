"""Construct native-pixel motion cels from the approved Cozy Chibi bases.

No face redraw or interpolation of colors. Leg cels use separate, stepped
left/right pixel clusters with integer offsets and a one-pixel passing lift.
Upper-body breathing and work gestures are intentionally restrained.
The approved base atlas and material atlas are never modified.
"""
from pathlib import Path
import argparse, hashlib, io, json
from PIL import Image

ROOT=Path(__file__).resolve().parent
# Leg seam, in source coordinates, for the two independently drawn views.
SEAM={
 'neutral':(16,16),'coder':(16,16),'designer':(15,18),'producer':(16,18),
 'sound':(16,17),'qa':(16,16),'artist':(17,18),'builder':(15,15),
}
W,H=32,48
MODES={'idle':2,'work':3,'walk':4}

def leg_cel(src,split,offsets,lifts,near):
    # Pelvis and clothing above row 38 stay pixel-identical. Each leg is
    # recomposed on the integer native grid; no bilinear resampling.
    result=Image.new('RGBA',(W,H))
    result.paste(src.crop((0,0,W,38)),(0,0))
    for side in (1-near,near):
        x0,x1=(0,split) if side==0 else (split,W)
        source_bottom=max(y for y in range(38,47) for x in range(x0,x1) if src.getpixel((x,y))[3])
        bottom=46-lifts[side]
        for y in range(38,bottom+1):
            sy=38+round((y-38)*(source_bottom-38)/max(1,bottom-38))
            dx=round(offsets[side]*(y-38)/max(1,bottom-38))
            for x in range(x0,x1):
                color=src.getpixel((x,sy))
                if color[3] and 0<=x+dx<W:result.putpixel((x+dx,y),color)
    return result

def breath(src):
    # One integer pixel of torso compression, with shoes pinned to baseline.
    # No distortion of the face: the entire head is translated together.
    out=Image.new('RGBA',(W,H))
    out.paste(src.crop((0,0,W,28)),(0,1))
    out.paste(src.crop((0,28,W,36)).resize((W,7),Image.Resampling.NEAREST),(0,29))
    out.paste(src.crop((0,36,W,H)),(0,36))
    return out

def work(src,side,split):
    # Art-directed, small elbow/hand gesture (standing at the desk).
    # Re-sample only the outer sleeve cluster, not head or inner torso.
    result=src.copy()
    x0,x1=(0,split-5) if side==0 else (split+5,W)
    for y in range(29,37):
        sy=min(36,y+1) if y<36 else y
        for x in range(max(0,x0),min(W,x1)):
            result.putpixel((x,y),src.getpixel((x,sy)))
    return result

def render():
    base_data=json.loads((ROOT/'cozy-characters.json').read_text())
    source=Image.open(ROOT/'cozy-characters.png').convert('RGBA')
    records=[]
    for f in base_data['frames']:
        base,direction=f['id'].rsplit('-',1)
        src=source.crop((f['x'],f['y'],f['x']+W,f['y']+H))
        split=SEAM[base][0 if direction in ('ne','nw') else 1]
        if direction in ('nw','sw'): split=W-split
        right=direction in ('ne','se')
        near=0 if direction in ('ne','se') else 1
        # Contact A, passing A, contact B, passing B. Horizontal stride
        # direction reverses on opposite poses. A lifted shoe never moves
        # below the original ground-contact baseline.
        sign=1 if right else -1
        walk=[
            leg_cel(src,split,(-2,2) if right else (1,-1),(0,1),near),
            leg_cel(src,split,(0,sign),(0,2),near),
            leg_cel(src,split,(1,-1) if right else (-2,2),(1,0),near),
            leg_cel(src,split,(-sign,0),(2,0),near),
        ]
        poses={'idle':[src,breath(src)],'work':[src,work(src,0,split),work(src,1,split)],'walk':walk}
        for mode,images in poses.items():
            # If the smallest sleeve shape contains no independently visible
            # change, use the breathing cel rather than a duplicate gesture.
            for i,img in enumerate(images):
                if mode=='work' and i and img.tobytes()==src.tobytes():img=breath(src)
                records.append(('agent-'+f['id']+'-'+mode+'-'+str(i),img,f['id'],mode,i))
    columns=16; rows=(len(records)+columns-1)//columns
    atlas=Image.new('RGBA',(columns*34,rows*50))
    meta=[]; phaser={}
    for i,(id,img,base,mode,index) in enumerate(records):
        x,y=(i%columns)*34+1,(i//columns)*50+1
        assert img.size==(W,H) and img.getbbox()[0]>=0 and img.getbbox()[2]<=W
        assert img.getbbox()[3]==47 and set(img.getchannel('A').get_flattened_data())=={0,255},id
        atlas.paste(img,(x,y))
        meta.append({'id':id,'base':base,'mode':mode,'index':index,'x':x,'y':y,'width':W,'height':H,'rgbaSha256':hashlib.sha256(img.tobytes()).hexdigest()})
        phaser[id]={'frame':{'x':x,'y':y,'w':W,'h':H},'rotated':False,'trimmed':False,
                    'spriteSourceSize':{'x':0,'y':0,'w':W,'h':H},'sourceSize':{'w':W,'h':H},'pivot':{'x':.5,'y':46/48}}
    buf=io.BytesIO();atlas.save(buf,format='PNG',compress_level=9); data=buf.getvalue()
    manifest={'style':'cozy-chibi-a','sourceSha256':base_data['sha256'],'sha256':hashlib.sha256(data).hexdigest(),
              'width':atlas.width,'height':atlas.height,'pivot':{'x':16,'y':46},'modes':MODES,'frames':meta}
    return {'cozy-motion.png':data,'cozy-motion.json':(json.dumps(manifest,separators=(',',':'))+'\n').encode(),
            'cozy-motion.phaser.json':(json.dumps({'frames':phaser,'meta':{'image':'cozy-motion.png','size':{'w':atlas.width,'h':atlas.height},'scale':'1'}},separators=(',',':'))+'\n').encode()}

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--check',action='store_true');args=parser.parse_args()
    for name,data in render().items():
        path=ROOT/name
        if args.check:
            if path.read_bytes()!=data:raise SystemExit('Stale animation atlas: '+name)
        else:path.write_bytes(data)
    print('Cozy motion verified' if args.check else 'Cozy motion generated')
