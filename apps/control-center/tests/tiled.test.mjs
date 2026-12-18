import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { decodeGeometry } from '../src/scene/tiledGeometry.ts'
import { contains, project, unproject } from '../src/scene/isometric.ts'

const root = new URL('../../../assets/factory/', import.meta.url)
const plan = JSON.parse(readFileSync(new URL('factory-floor-plan.json', root)))
const map = JSON.parse(readFileSync(new URL('factory-studio.tmj', root)))
const geometry = decodeGeometry(map)
const layer = name => map.layers.find(l => l.name === name)
const cellKey = (x,y) => y*map.width+x
const cells = b => Array.from({length:b.height},(_, y) =>
  Array.from({length:b.width},(_, x)=>[b.x+x,b.y+y])).flat()

test('Tiled export preserves all approved geometry and stable room ids', () => {
  assert.equal(map.type,'map')
  assert.equal(map.infinite,false)
  assert.equal(map.orientation,'isometric')
  assert.deepEqual(geometry.tile,plan.tile)
  assert.equal(geometry.width,plan.width)
  assert.equal(geometry.height,plan.height)
  assert.deepEqual(geometry.rooms,plan.rooms)
  assert.deepEqual(geometry.corridors,plan.corridors)
  assert.deepEqual(geometry.gardens,plan.gardens.map(({theme,...g})=>g))
  assert.equal(geometry.rooms.filter(r=>r.kind==='agent').length,14)
  assert.equal(layer('doors').objects.length,16)
  assert.equal(layer('windows').objects.length,16)
  assert.equal(layer('anchors').objects.length,32)
  const ids=map.layers.flatMap(l=>(l.objects??[]).map(o=>o.id))
  assert.equal(new Set(ids).size,ids.length)
  assert.equal(map.nextobjectid,Math.max(...ids)+1)
})

test('Tiled texture and floor GIDs agree; no garden or gap is walkable', () => {
  const png=readFileSync(new URL(map.tilesets[0].image,root))
  assert.deepEqual([...png.subarray(0,8)],[137,80,78,71,13,10,26,10])
  assert.equal(png.readUInt32BE(16),map.tilesets[0].imagewidth)
  assert.equal(png.readUInt32BE(20),map.tilesets[0].imageheight)
  const floors=layer('floor').data, nav=geometry.walkability
  assert.equal(floors.length,map.width*map.height)
  assert.equal(nav.length,floors.length)
  const expected=Array(floors.length).fill(0)
  function paint(b,gid) { for(const [x,y] of cells(b)) {
    assert.equal(expected[cellKey(x,y)],0)
    expected[cellKey(x,y)]=gid
  }}
  for(const r of geometry.rooms) paint(r.bounds,r.kind==='agent'?1:2)
  for(const c of geometry.corridors) paint(c,3)
  for(const g of geometry.gardens) paint(g,4)
  assert.deepEqual(floors,expected)
  assert.deepEqual(nav,expected.map(gid=>gid>=1&&gid<=3?5:0))
  assert.equal(layer('walkability').visible,false)
})

test('all door portals meet the one connected corridor network; anchors stay inside rooms', () => {
  const corridor=new Set(geometry.corridors.flatMap(c=>cells(c).map(([x,y])=>cellKey(x,y))))
  assert.equal(corridor.size,195)
  const seen=new Set(), queue=[corridor.values().next().value]
  while(queue.length) {
    const key=queue.shift()
    if(seen.has(key)) continue
    seen.add(key)
    const x=key%map.width,y=Math.floor(key/map.width)
    for(const [dx,dy] of [[1,0],[-1,0],[0,1],[0,-1]]) {
      const nx=x+dx,ny=y+dy,k=cellKey(nx,ny)
      if(nx>=0&&nx<map.width&&ny>=0&&ny<map.height&&corridor.has(k)&&!seen.has(k)) queue.push(k)
    }
  }
  assert.equal(seen.size,corridor.size)
  for(const r of geometry.rooms) {
    const [ix,iy]=r.door.inside,[ox,oy]=r.door.outside
    assert.equal(Math.abs(ix-ox)+Math.abs(iy-oy),1)
    assert.ok(contains(r.bounds,{x:ix,y:iy}))
    assert.ok(seen.has(cellKey(ox,oy)))
    for(const [x,y] of [r.walkAnchor,r.deskAnchor]) {
      assert.ok(contains(r.bounds,{x,y}))
      assert.equal(geometry.walkability[cellKey(x,y)],5)
    }
    const center=project(r.bounds.x+r.bounds.width/2,r.bounds.y+r.bounds.height/2,geometry.tile)
    assert.ok(contains(r.bounds,unproject(center.x,center.y,geometry.tile)))
  }
})

test('decoder rejects missing and duplicate portal metadata instead of silently guessing', () => {
  const broken=structuredClone(map)
  const doors=broken.layers.find(l=>l.name==='doors').objects
  doors.pop()
  assert.throws(()=>decodeGeometry(broken),/Missing or duplicated room object/)
  const duplicate=structuredClone(map)
  const items=duplicate.layers.find(l=>l.name==='doors').objects
  items.push(structuredClone(items[0]))
  assert.throws(()=>decodeGeometry(duplicate),/Missing or duplicated room object/)
})
