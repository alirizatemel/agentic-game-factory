import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { decodeGeometry } from '../src/scene/tiledGeometry.ts'
import { buildComposition, edgePoint, placementDepth } from '../src/scene/studioComposition.ts'
import { contains } from '../src/scene/isometric.ts'
const root = new URL('../../../assets/factory/',import.meta.url)
const map = JSON.parse(readFileSync(new URL('factory-studio.tmj',root)))
const geometry=decodeGeometry(map)
const atlas=JSON.parse(readFileSync(new URL('art/studio-materials.json',root)))
const placements=buildComposition(geometry)
const group=kind=>placements.filter(p=>p.kind===kind)

test('composition is deterministic and covers exactly the Tiled floor cells using approved frames',()=>{
  assert.deepEqual(buildComposition(geometry),placements)
  const ids=new Set(placements.map(p=>p.id))
  assert.equal(ids.size,placements.length)
  const approved=new Set(atlas.frames.map(f=>f.id))
  for(const p of placements) assert.ok(approved.has(p.frame),p.frame)
  const floors=group('floor')
  const cells=new Set(floors.map(p=>p.y*geometry.width+p.x))
  assert.equal(cells.size,775)
  assert.equal(floors.length,cells.size)
  map.layers.find(l=>l.name==='floor').data.forEach((gid,i)=>assert.equal(cells.has(i),gid!==0))
  assert.equal(group('garden').length,24)
})

test('all 16 exact door cells and window runs are retained, and each partition is unique',()=>{
  assert.equal(group('door').length,16)
  assert.equal(group('window').length,48)
  assert.equal(group('door').filter(p=>p.frame.startsWith('door-open')).length,8)
  for(const r of geometry.rooms){
    const d=group('door').find(p=>p.roomId===r.id)
    assert.equal(d.edge,r.door.edge)
    const segment=['north','south'].includes(d.edge)?r.door.inside[0]:r.door.inside[1]
    assert.equal(d.segment,segment)
    assert.deepEqual({x:d.x,y:d.y},edgePoint(r,d.edge,segment))
    const w=group('window').filter(p=>p.roomId===r.id)
    assert.deepEqual(w.map(p=>p.segment),Array.from({length:r.window.end-r.window.start+1},(_,i)=>r.window.start+i))
    for(const p of w) assert.deepEqual({x:p.x,y:p.y},edgePoint(r,r.window.edge,p.segment))
  }
  const walls=placements.filter(p=>['wall','cutaway','door','window'].includes(p.kind))
  assert.equal(new Set(walls.map(p=>p.direction+':'+p.x+','+p.y)).size,walls.length)
  assert.ok(group('cutaway').length>0)
})

test('14 static characters and role-specific props occupy distinct cells inside their rooms, leaving portal and walk anchors free',()=>{
  assert.equal(group('character').length,14)
  for(const r of geometry.rooms){
    const props=placements.filter(p=>p.roomId===r.id&&['furniture','character'].includes(p.kind))
    assert.equal(props.filter(p=>p.kind==='character').length,r.kind==='agent'?1:0)
    assert.equal(new Set(props.map(p=>p.x+','+p.y)).size,props.length)
    for(const p of props){
      assert.ok(contains(r.bounds,p),p.id)
      for(const [x,y] of [r.walkAnchor,r.door.inside]) assert.notDeepEqual([Math.floor(p.x),Math.floor(p.y)],[x,y],p.id)
    }
    assert.ok(props.some(p=>p.kind==='furniture'&&p.x===r.deskAnchor[0]+.5&&p.y===r.deskAnchor[1]+.5))
  }
  assert.equal(group('furniture').find(p=>p.id==='sound-designer:desk').frame,'audio-workstation')
  assert.ok(group('furniture').filter(p=>p.roomId==='server'&&p.frame==='server-rack').length>=4)
})

test('depth is based on logical base positions; grounds are always behind props',()=>{
  const prop=group('furniture')[0]
  assert.ok(placementDepth({...prop,x:prop.x+1})>placementDepth(prop))
  assert.ok(placementDepth({...prop,y:prop.y+1})>placementDepth(prop))
  assert.ok(placementDepth({...prop,kind:'floor'})<placementDepth(prop))
  assert.ok(placementDepth({...prop,kind:'character'})>placementDepth(prop))
})
