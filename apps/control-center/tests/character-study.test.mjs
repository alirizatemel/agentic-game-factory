import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { createHash } from 'node:crypto'
const path=new URL('../../../assets/factory/art/',import.meta.url)
const read=name=>readFileSync(new URL(name,path))
const study=JSON.parse(read('studies/character-study.json'))
const production=JSON.parse(read('studio-materials.json'))
const hash=data=>createHash('sha256').update(data).digest('hex')
test('research assets are isolated from the production atlas and versioned',()=>{
  assert.equal(study.status,'research-only-awaiting-style-selection')
  assert.equal(study.sha256,hash(read('studies/character-study.png')))
  assert.equal(study.sourceSha256,hash(read('studies/character-concept.png')))
  const png=read('studies/character-study.png')
  assert.equal(png.readUInt32BE(16),study.width)
  assert.equal(png.readUInt32BE(20),study.height)
  assert.equal(png[25],6)
  assert.equal(study.frames.length,6)
  assert.equal(production.frames.length,74)
  const ids=new Set(production.frames.map(f=>f.id))
  for(const frame of study.frames){
    assert.ok(!ids.has(frame.id))
    assert.ok(ids.has(frame.baseline))
    assert.deepEqual([frame.width,frame.height],[32,48])
    assert.deepEqual(frame.pivot,{x:16,y:46})
    assert.ok(frame.x>=1&&frame.y>=1&&frame.x+frame.width<study.width&&frame.y+frame.height<study.height)
  }
  for(const style of study.styles) assert.equal(study.frames.filter(f=>f.style===style.id).length,2)
  assert.equal(new Set(study.frames.map(f=>f.sha256)).size,6)
})
