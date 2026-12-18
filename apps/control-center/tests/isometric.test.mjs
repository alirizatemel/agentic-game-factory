import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { project, unproject, contains, corners, extent, fitZoom } from '../src/scene/isometric.ts'

const plan = JSON.parse(readFileSync(new URL('../../../assets/factory/factory-floor-plan.json', import.meta.url)))
const tile = plan.tile

test('2:1 projection and inverse round-trip, including negative screen x', () => {
  assert.deepEqual(project(1,0,tile), { x:32,y:16 })
  assert.deepEqual(project(0,1,tile), { x:-32,y:16 })
  for (const [x,y] of [[0,0],[35,23],[2.5,7.5],[0,20]]) {
    const p = project(x,y,tile)
    assert.deepEqual(unproject(p.x,p.y,tile), {x,y})
  }
})
test('every canonical room is independently hit-testable', () => {
  assert.equal(plan.rooms.length,16)
  assert.equal(plan.rooms.filter(r=>r.kind==='agent').length,14)
  assert.equal(plan.gardens.length,2)
  for (const room of plan.rooms) {
    const b = room.bounds
    const p = project(b.x+b.width/2,b.y+b.height/2,tile)
    assert.deepEqual(plan.rooms.filter(r=>contains(r.bounds,unproject(p.x,p.y,tile))).map(r=>r.id),[room.id])
    assert.ok(plan.corridors.some(c=>contains(c,{x:room.door.outside[0],y:room.door.outside[1]})))
    assert.ok(!contains(b,{x:b.x+b.width,y:b.y}))
  }
})
test('projected map extent includes all four corners and fits viewport', () => {
  const b = extent(plan.width,plan.height,tile)
  for (const p of corners({x:0,y:0,width:plan.width,height:plan.height},tile)) {
    assert.ok(p.x>=b.x && p.x<=b.x+b.width && p.y>=b.y && p.y<=b.y+b.height)
  }
  for (const [w,h] of [[320,300],[1100,600]]) {
    const z = fitZoom(w,h,b)
    assert.ok(z>0 && b.width*z<=w && b.height*z<=h)
  }
})
