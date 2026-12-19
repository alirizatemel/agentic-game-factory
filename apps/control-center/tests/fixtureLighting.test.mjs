import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { decodeGeometry } from '../src/scene/tiledGeometry.ts'
import { buildComposition } from '../src/scene/studioComposition.ts'
import { contains, unproject } from '../src/scene/isometric.ts'
import { isFixture, fixtureBounds, fixtureFloor, fixtureHalo, fixtureCore } from '../src/scene/fixtureLighting.ts'
const plan=decodeGeometry(JSON.parse(readFileSync(new URL('../../../assets/factory/factory-studio.tmj',import.meta.url))))
const fixtures=buildComposition(plan).filter(p=>isFixture(p.frame))
const alpha=(r,x,y)=>r.pixels[(y*r.width+x)*4+3]
test('all nine actual fixtures have separate native clipped floor light pools',()=>{
  assert.equal(fixtures.filter(p=>p.frame==='lamp-floor').length,5)
  assert.equal(fixtures.filter(p=>p.frame==='garden-lantern').length,4)
  for(const p of fixtures){
    const bounds=fixtureBounds(plan,p)
    assert.ok(bounds&&contains(bounds,p))
    const r=fixtureFloor(p.frame,p,bounds,plan.tile)
    assert.ok(alpha(r,r.width/2,r.height/2)>230,p.id)
    let inside=0,outside=0
    for(let y=0;y<r.height;y++)for(let x=0;x<r.width;x++){
      const offset=unproject(x+.5-r.width/2,y+.5-r.height/2,plan.tile)
      const a=alpha(r,x,y)
      if(!contains(bounds,{x:p.x+offset.x,y:p.y+offset.y})){assert.equal(a,0,p.id);outside++}
      else if(a)inside++
    }
    assert.ok(inside>500,p.id)
    if(p.frame==='lamp-floor')assert.ok(outside>0,p.id)
  }
})
test('both emissive halos have warm cores, smooth stepped falloff and transparent edges',()=>{
  for(const f of ['lamp-floor','garden-lantern']){
    const r=fixtureHalo(f),c=r.width/2
    assert.ok(alpha(r,c,c)>230);assert.equal(alpha(r,0,0),0)
    assert.ok(alpha(r,c,c)>alpha(r,c+8,c))
    assert.ok(alpha(r,c+8,c)>alpha(r,c+16,c))
    assert.ok(new Set(r.pixels.filter((_,i)=>i%4===3)).size>10)
  }
})
test('emissive core isolates only lit gold pixels, preserves metal, outlines and transparent pixels',()=>{
  const samples=new Uint8ClampedArray([238,172,80,255, 50,70,80,255, 1,1,1,255, 240,180,100,0])
  const r=fixtureCore(4,1,samples)
  assert.equal(r.pixels[0],255);assert.ok(r.pixels[1]>172);assert.ok(r.pixels[2]>80)
  assert.equal(r.pixels[3],255);assert.equal(r.pixels[7],0);assert.equal(r.pixels[11],0);assert.equal(r.pixels[15],0)
  assert.equal(samples[0],238)
})
