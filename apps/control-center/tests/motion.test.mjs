import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { createHash } from 'node:crypto'
import { inflateSync } from 'node:zlib'
import { decodeGeometry } from '../src/scene/tiledGeometry.ts'
import { buildComposition } from '../src/scene/studioComposition.ts'
import { buildNavigation, cellKey } from '../src/scene/navigation.ts'
import { initialDoors } from '../src/scene/doors.ts'
import { planDemo, demoPose, demoDuration, directionBetween, motionFrame, idleFrameIndex, workFrameIndex, routeStillOpen, doorReserved, STEP_MS, REVIEW_MS, WALK_FRAME_COUNT, WALK_FRAME_MS, walkFrameIndex } from '../src/scene/agentMotion.ts'
const root=new URL('../../../assets/factory/',import.meta.url)
const plan=decodeGeometry(JSON.parse(readFileSync(new URL('factory-studio.tmj',root))))
const placements=buildComposition(plan),initial=initialDoors(plan)
const open=Object.fromEntries(plan.rooms.map(r=>[r.id,'open']))
const nav=buildNavigation(plan,placements)
const agents=plan.rooms.filter(r=>r.kind==='agent')
const motionRoot=new URL('art/characters/',root)
const manifest=JSON.parse(readFileSync(new URL('cozy-motion.json',motionRoot)))
const base=JSON.parse(readFileSync(new URL('cozy-characters.json',motionRoot)))
const phaser=JSON.parse(readFileSync(new URL('cozy-motion.phaser.json',motionRoot)))
const sha=b=>createHash('sha256').update(b).digest('hex')
function decode(name){
  const png=readFileSync(new URL(name,motionRoot))
  const width=png.readUInt32BE(16),height=png.readUInt32BE(20),stride=width*4
  assert.equal(png[24],8);assert.equal(png[25],6);assert.equal(png[28],0)
  const parts=[];let i=8
  while(i<png.length){const n=png.readUInt32BE(i);if(png.toString('ascii',i+4,i+8)==='IDAT')parts.push(png.subarray(i+8,i+8+n));i+=n+12}
  const raw=inflateSync(Buffer.concat(parts)),out=Buffer.alloc(stride*height)
  const paeth=(a,b,c)=>{const p=a+b-c,x=Math.abs(p-a),y=Math.abs(p-b),z=Math.abs(p-c);return x<=y&&x<=z?a:y<=z?b:c}
  for(let y=0;y<height;y++)for(let x=0;x<stride;x++){
    const j=y*stride+x,a=x>=4?out[j-4]:0,b=y?out[j-stride]:0,c=y&&x>=4?out[j-stride-4]:0
    out[j]=(raw[y*(stride+1)+1+x]+[0,a,b,Math.floor((a+b)/2),paeth(a,b,c)][raw[y*(stride+1)]])&255
  }
  return {png,width,height,out}
}
function extract(image,f){
  const rgba=Buffer.alloc(f.width*f.height*4)
  for(let y=0;y<f.height;y++)image.out.copy(rgba,y*f.width*4,((f.y+y)*image.width+f.x)*4,((f.y+y)*image.width+f.x+f.width)*4)
  return rgba
}
test('416 original animation cels retain approved identity, native pivot, hard alpha and exact frame hashes',()=>{
  const a=decode('cozy-motion.png'),b=decode('cozy-characters.png')
  assert.equal(sha(a.png),manifest.sha256);assert.equal(sha(b.png),manifest.sourceSha256)
  assert.deepEqual([a.width,a.height],[manifest.width,manifest.height])
  assert.equal(manifest.frames.length,416)
  assert.equal(Object.keys(phaser.frames).length,416)
  // All 160 previously approved non-walk motion cels are unchanged.
  const retained=manifest.frames.filter(f=>f.mode!=='walk').map(f=>f.id+':'+f.rgbaSha256).join('\n')
  assert.equal(sha(retained),'87a84e70fd2d5ddeffd99e0521366ca05b4aebe0508454509163ae9858bbfc80')
  const taken=new Set()
  for(const f of manifest.frames){
    assert.equal(f.width,32);assert.equal(f.height,48)
    assert.ok(!taken.has(f.id));taken.add(f.id)
    const raw=extract(a,f),original=extract(b,base.frames.find(x=>x.id===f.base))
    assert.equal(sha(raw),f.rgbaSha256)
    assert.deepEqual(phaser.frames[f.id].frame,{x:f.x,y:f.y,w:32,h:48})
    assert.deepEqual(phaser.frames[f.id].pivot,{x:.5,y:46/48})
    let baseline=-1
    const palette=new Set()
    for(let i=0;i<original.length;i+=4)if(original[i+3])palette.add(original.subarray(i,i+4).toString('hex'))
    for(let i=0;i<raw.length;i+=4){
      assert.ok(raw[i+3]===0||raw[i+3]===255)
      if(raw[i+3]){baseline=Math.floor(i/(32*4));assert.ok(palette.has(raw.subarray(i,i+4).toString('hex')))}
    }
    if(f.mode==='walk')assert.ok(baseline>=44&&baseline<=47)
    else assert.equal(baseline,46)
    if((f.mode==='idle'||f.mode==='work')&&f.index===0)assert.deepEqual(raw,original)
    if(f.mode==='walk'){
      const rowBytes=32*4
      // Head and shoulders remain anchored in all eight phases, not just
      // color-identical after a vertical translation.
      assert.deepEqual(raw.subarray(0,28*rowBytes),original.subarray(0,28*rowBytes),f.id)
      // Lower-body silhouette may overlap in profile, but cannot splay out
      // beyond the compact 15-pixel stance (including both shoes).
      const xs=[]
      for(let y=39;y<48;y++)for(let x=0;x<32;x++)if(raw[(y*32+x)*4+3])xs.push(x)
      assert.ok(Math.max(...xs)-Math.min(...xs)+1<=15,f.id+' wide stance')
      if(f.index===0||f.index===4){
        // For the open contact stance, each shoe must be a substantial
        // cluster, rather than a one-pixel line separated by a large gap.
        for(let y=42;y<=45;y++){
          const runs=[];let length=0
          for(let x=0;x<=32;x++){
            if(x<32&&raw[(y*32+x)*4+3])length++
            else if(length){runs.push(length);length=0}
          }
          if(runs.length===2)assert.ok(runs.every(n=>n>=3),f.id+' thin leg')
        }
      }
      // A bent knee or swinging arm must never detach a pixel cluster.
      const pixels=new Set()
      for(let y=0;y<48;y++)for(let x=0;x<32;x++)if(raw[(y*32+x)*4+3])pixels.add(y*32+x)
      const first=pixels.values().next().value,queue=[first];pixels.delete(first)
      for(let i=0;i<queue.length;i++){
        const x=queue[i]%32,y=Math.floor(queue[i]/32)
        for(let dy=-1;dy<=1;dy++)for(let dx=-1;dx<=1;dx++){
          if(x+dx<0||x+dx>=32||y+dy<0||y+dy>=48)continue
          const next=(y+dy)*32+x+dx
          if(pixels.delete(next))queue.push(next)
        }
      }
      assert.equal(pixels.size,0,f.id+' disconnected pixels')
    }
  }
  for(const f of base.frames){
    const poses=manifest.frames.filter(x=>x.base===f.id)
    assert.equal(poses.length,13)
    assert.equal(new Set(poses.filter(x=>x.mode==='walk').map(x=>x.rgbaSha256)).size,8)
  }
})
test('every agent can walk from its original position to review and back without stepping on another agent or furniture',()=>{
  for(const room of agents){
    const result=planDemo(plan,placements,room.id,open)
    assert.ok(result.ok,room.id)
    const d=result.plan,start=placements.find(p=>p.kind==='character'&&p.roomId===room.id)
    assert.deepEqual(d.path[0],[Math.floor(start.x),Math.floor(start.y)])
    assert.deepEqual(d.path.at(-1),plan.rooms.find(r=>r.id==='review').walkAnchor)
    const occupied=new Set(placements.filter(p=>p.kind==='character'&&p.roomId!==room.id).map(p=>cellKey([Math.floor(p.x),Math.floor(p.y)])))
    for(let i=0;i<d.path.length;i++){
      assert.ok(nav.isWalkable(d.path[i]))
      assert.ok(!occupied.has(cellKey(d.path[i])))
      if(i)assert.ok(nav.canStep(d.path[i-1],d.path[i],open))
    }
    const done=demoPose(d,demoDuration(d))
    assert.deepEqual([done.x,done.y],[start.x,start.y])
    assert.equal(done.phase,'complete')
  }
})
test('local demo refuses closed or missing required doors and non-agent room IDs',()=>{
  assert.deepEqual(planDemo(plan,placements,'developer',initial),{ok:false,reason:'closed',doors:['developer']})
  assert.deepEqual(planDemo(plan,placements,'orchestrator',{...open,review:'closed'}),{ok:false,reason:'closed',doors:['review']})
  assert.equal(planDemo(plan,placements,'review',open).ok,false)
  assert.equal(planDemo(plan,placements,'unknown',open).ok,false)
  const d=planDemo(plan,placements,'orchestrator',open).plan
  assert.equal(routeStillOpen(d,open),true)
  assert.ok(doorReserved(d,'orchestrator'));assert.ok(doorReserved(d,'review'));assert.equal(doorReserved(d,'developer'),false);assert.equal(doorReserved(null,'review'),false)
  assert.equal(routeStillOpen(d,{...open,review:'closed'}),false)
})
test('motion interpolates each orthogonal step, faces travel direction, pauses at review, and returns exactly home',()=>{
  const d=planDemo(plan,placements,'orchestrator',open).plan
  const duration=(d.path.length-1)*STEP_MS
  for(let i=0;i<d.path.length-1;i++){
    const a=d.path[i],b=d.path[i+1],t=i*STEP_MS+STEP_MS/2
    const p=demoPose(d,t)
    assert.equal(p.direction,directionBetween(a,b));assert.equal(p.phase,'outbound')
    assert.equal(p.x,(a[0]+b[0])/2+.5);assert.equal(p.y,(a[1]+b[1])/2+.5)
    const returned=demoPose(d,duration+REVIEW_MS+(d.path.length-2-i)*STEP_MS+STEP_MS/2)
    assert.equal(returned.direction,directionBetween(b,a))
    assert.deepEqual([returned.x,returned.y],[p.x,p.y])
  }
  assert.equal(demoPose(d,duration).phase,'review')
  assert.equal(demoPose(d,duration+REVIEW_MS-1).phase,'review')
  assert.equal(demoPose(d,duration+REVIEW_MS).phase,'returning')
  assert.equal(demoPose(d,demoDuration(d)+10000).phase,'complete')
  assert.deepEqual([[1,0],[-1,0],[0,1],[0,-1]].map(p=>directionBetween([0,0],p)),['se','nw','sw','ne'])
})
test('frame sequences select only valid native atlas cels',()=>{
  const ids=new Set(manifest.frames.map(f=>f.id))
  for(let t=0;t<10000;t+=50){
    assert.ok(ids.has(motionFrame('neutral','se','idle',idleFrameIndex(t))))
    assert.ok(ids.has(motionFrame('coder','ne','work',workFrameIndex(t))))
    assert.ok(ids.has(motionFrame('neutral','se','walk',walkFrameIndex(t))))
  }
})

test('walk cadence matches the isometric tile speed to the planted-foot offsets',()=>{
  assert.equal(WALK_FRAME_COUNT,8)
  assert.equal(32*WALK_FRAME_MS/STEP_MS,1)
  assert.equal(16*WALK_FRAME_MS/STEP_MS,.5)
  assert.deepEqual(Array.from({length:8},(_,i)=>walkFrameIndex(i*WALK_FRAME_MS)),[0,1,2,3,4,5,6,7])
  assert.equal(walkFrameIndex(WALK_FRAME_COUNT*WALK_FRAME_MS),0)
})
