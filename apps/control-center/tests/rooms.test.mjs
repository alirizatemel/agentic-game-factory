import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { decodeGeometry } from '../src/scene/tiledGeometry.ts'
import { buildComposition } from '../src/scene/studioComposition.ts'
import { initialDoors, toggleDoor, doorFrame } from '../src/scene/doors.ts'
import { buildNavigation } from '../src/scene/navigation.ts'
import { pickRoomAction, pointInPolygon, roomName } from '../src/scene/roomInteraction.ts'
import { project } from '../src/scene/isometric.ts'
const root=new URL('../../../assets/factory/',import.meta.url)
const plan=decodeGeometry(JSON.parse(readFileSync(new URL('factory-studio.tmj',root))))
const composition=buildComposition(plan)
const initial=initialDoors(plan)
const allOpen=Object.fromEntries(plan.rooms.map(r=>[r.id,'open']))
const nav=buildNavigation(plan,composition)
const room=id=>plan.rooms.find(r=>r.id===id)
const point=(r)=>project(r.bounds.x+2.5,r.bounds.y+2.5,plan.tile)
test('initial door state is identical to the approved composition, with symmetric reversible updates',()=>{
  assert.equal(Object.keys(initial).length,16)
  assert.equal(Object.values(initial).filter(s=>s==='open').length,8)
  for(const r of plan.rooms){
    const p=composition.find(p=>p.roomId===r.id&&p.kind==='door')
    assert.equal(p.frame,doorFrame(initial[r.id],p.direction))
    const updated=toggleDoor(plan,initial,r.id)
    assert.notEqual(updated[r.id],initial[r.id])
    assert.deepEqual(Object.keys(updated).filter(id=>updated[id]!==initial[id]),[r.id])
    assert.deepEqual(toggleDoor(plan,updated,r.id),initial)
  }
  assert.equal(toggleDoor(plan,initial,'unknown'),initial)
})
test('all rooms connect through exactly their own portal, gated both ways by the door state',()=>{
  for(const r of plan.rooms){
    const {inside,outside}=r.door
    assert.ok(nav.canStep(inside,outside,allOpen))
    assert.ok(nav.canStep(outside,inside,allOpen))
    const closed={...allOpen,[r.id]:'closed'}
    assert.equal(nav.canStep(inside,outside,closed),false)
    assert.equal(nav.canStep(outside,inside,closed),false)
    assert.equal(nav.canStep(inside,outside,{}),false)
    assert.equal(nav.route(r.walkAnchor,outside,closed),null)
    assert.ok(nav.route(r.walkAnchor,outside,allOpen))
    // The cells just beside the opening meet the same corridor, but are a wall.
    assert.equal(nav.canStep([inside[0],inside[1]-1],[outside[0],outside[1]-1],allOpen),false)
    assert.equal(nav.canStep([inside[0],inside[1]+1],[outside[0],outside[1]+1],allOpen),false)
  }
})
test('all 16 walk anchors can route to one another through open portals; paths deterministic and orthogonal',()=>{
  for(const a of plan.rooms)for(const b of plan.rooms){
    const path=nav.route(a.walkAnchor,b.walkAnchor,allOpen)
    assert.ok(path,a.id+' -> '+b.id)
    assert.deepEqual(path[0],a.walkAnchor);assert.deepEqual(path.at(-1),b.walkAnchor)
    assert.ok(path.every(c=>nav.isWalkable(c)))
    for(let i=1;i<path.length;i++)assert.ok(nav.canStep(path[i-1],path[i],allOpen))
  }
  const a=room('orchestrator'),b=room('sound-designer')
  assert.deepEqual(nav.route(a.walkAnchor,b.walkAnchor,allOpen),nav.route(a.walkAnchor,b.walkAnchor,allOpen))
})
test('furniture, gardens, gaps, invalid and diagonal steps are blocked',()=>{
  for(const p of composition.filter(p=>p.kind==='furniture'))assert.equal(nav.isWalkable([Math.floor(p.x),Math.floor(p.y)]),false,p.id)
  for(const g of plan.gardens)assert.equal(nav.isWalkable([g.x,g.y]),false)
  for(const c of [[-1,0],[35,0],[0,23],[5.5,3],[16,12.5],[0,10]])assert.equal(nav.isWalkable(c),false)
  assert.equal(nav.canStep([5,0],[6,1],allOpen),false)
  assert.equal(nav.route(room('review').walkAnchor,room('review').deskAnchor,allOpen),null)
  assert.equal(nav.route(room('review').walkAnchor,[100,999],allOpen),null)
})
test('room floor and both shared rooms are selectable; corridor and garden are not',()=>{
  for(const r of plan.rooms)assert.deepEqual(pickRoomAction(plan,point(r),[]),{type:'room',roomId:r.id})
  assert.equal(pickRoomAction(plan,project(6.5,2.5,plan.tile),[]),null)
  assert.equal(pickRoomAction(plan,project(15.5,3.5,plan.tile),[]),null)
  assert.equal(roomName(room('review'),[]),'Director Review')
  assert.equal(roomName(room('server'),[]),'Infrastructure')
  assert.equal(roomName(room('qa'),[{id:'qa',name:'QA',status:'idle',currentTask:null}]),'QA')
})
test('visible door takes precedence over ground room; opaque blockers and transparent pixels honor paint order',()=>{
  const p=point(room('orchestrator'))
  const door={kind:'door',roomId:'developer',contains:()=>true}
  const occluder={kind:'room',roomId:'qa',contains:()=>true}
  assert.deepEqual(pickRoomAction(plan,p,[door,occluder]),{type:'door',roomId:'developer'})
  assert.deepEqual(pickRoomAction(plan,p,[occluder,door]),{type:'room',roomId:'qa'})
  assert.equal(pickRoomAction(plan,p,[{kind:'other',contains:()=>true},door]),null)
  assert.deepEqual(pickRoomAction(plan,p,[{...door,contains:()=>false}]),{type:'room',roomId:'orchestrator'})
  assert.equal(pickRoomAction(plan,p,[{...door,roomId:'missing'}]),null)
})
test('cutaway polygon hit excludes empty bounding-box corners',()=>{
  const polygon=[{x:0,y:0},{x:32,y:16},{x:32,y:4},{x:0,y:-12}]
  assert.ok(pointInPolygon({x:16,y:2},polygon))
  assert.equal(pointInPolygon({x:1,y:14},polygon),false)
})
