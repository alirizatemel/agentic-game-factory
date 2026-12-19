import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { decodeGeometry } from '../src/scene/tiledGeometry.ts'
import { buildComposition } from '../src/scene/studioComposition.ts'
import { lightingAt, LIGHTING_GROUPS, LIGHTING_PRESETS, phaseName, localMinute, normalizeMinute, formatMinute, parseMinute, shadeColor, groupForPlacement, characterLightAt } from '../src/scene/lighting.ts'
const plan=decodeGeometry(JSON.parse(readFileSync(new URL('../../../assets/factory/factory-studio.tmj',import.meta.url))))
const rgb=c=>[c>>16&255,c>>8&255,c&255]
const luma=c=>rgb(c).reduce((sum,v,i)=>sum+v*[.2126,.7152,.0722][i],0)
test('device local clock and custom time use a wrapped 24-hour cycle',()=>{
  assert.equal(localMinute(new Date(2026,11,19,14,37)),877)
  assert.equal(normalizeMinute(-1),1439);assert.equal(normalizeMinute(1440),0)
  assert.equal(formatMinute(0),'00:00');assert.equal(formatMinute(1439),'23:59')
  assert.equal(parseMinute('06:30'),390);assert.equal(parseMinute('23:59'),1439)
  for(const bad of ['','24:00','23:60','9:00','12:00:00','ab:cd'])assert.equal(parseMinute(bad),null)
  for(const [name,minute] of Object.entries(LIGHTING_PRESETS))assert.equal(phaseName(minute).toLowerCase(),name)
})
test('all profiles are bounded, periodic and free from minute-to-minute palette jumps',()=>{
  for(let m=0;m<1440;m++){
    const p=lightingAt(m),next=lightingAt(m+1)
    assert.ok(p.poolAlpha>=0&&p.poolAlpha<=.4)
    assert.ok(Math.abs(p.poolAlpha-next.poolAlpha)<.01)
    for(const [a,b] of [[p.background,next.background],...LIGHTING_GROUPS.flatMap(g=>[[p.tones[g].dark,next.tones[g].dark],[p.tones[g].light,next.tones[g].light]])]){
      assert.ok(a>=0&&a<=0xffffff)
      rgb(a).forEach((v,i)=>assert.ok(Math.abs(v-rgb(b)[i])<=3))
    }
  }
  assert.deepEqual(lightingAt(0),lightingAt(1440))
  assert.deepEqual(lightingAt(-1),lightingAt(1439))
})
test('night distinguishes cool gardens from warm legible offices; lamp pools strengthen after dark',()=>{
  const night=lightingAt(LIGHTING_PRESETS.night),day=lightingAt(LIGHTING_PRESETS.day)
  const sample=0x8090a0
  const garden=shadeColor(sample,night.tones.garden),office=shadeColor(sample,night.tones.office)
  assert.ok(luma(garden)<luma(shadeColor(sample,day.tones.garden)))
  assert.ok(luma(office)>luma(garden)*1.35)
  assert.ok(rgb(garden)[2]>rgb(garden)[0])
  assert.ok(rgb(shadeColor(0xc0c0c0,night.tones.office))[0]>rgb(shadeColor(0xc0c0c0,night.tones.office))[2])
  assert.ok(night.poolAlpha>day.poolAlpha*5)
  assert.equal(shadeColor(0,night.tones.office),night.tones.office.dark)
  assert.equal(shadeColor(0xffffff,night.tones.office),night.tones.office.light)
})
test('every placed object receives a lighting group without changing its coordinates or frame',()=>{
  const composition=buildComposition(plan)
  const initial=JSON.stringify(composition)
  for(const p of composition)assert.ok(LIGHTING_GROUPS.includes(groupForPlacement(p)))
  assert.equal(JSON.stringify(composition),initial)
  for(const p of composition.filter(p=>p.kind==='floor'&&p.frame.startsWith('garden-')))assert.equal(groupForPlacement(p),'garden')
  for(const p of composition.filter(p=>p.kind==='floor'&&p.roomId))assert.equal(groupForPlacement(p),'office')
  for(const p of composition.filter(p=>p.kind==='floor'&&p.frame==='floor-corridor'))assert.equal(groupForPlacement(p),'corridor')
  for(const p of composition.filter(p=>p.frame==='lamp-floor'||p.frame==='garden-lantern'))assert.equal(groupForPlacement(p),'fixture')
  for(const r of plan.rooms){
    assert.equal(characterLightAt(plan,{x:r.walkAnchor[0]+.5,y:r.walkAnchor[1]+.5}),'office')
    assert.equal(characterLightAt(plan,{x:r.door.outside[0]+.5,y:r.door.outside[1]+.5}),'corridor')
  }
})

test('fixture power is zero during daylight and increases continuously through dawn, dusk and night',()=>{
  for(let m=540;m<=930;m++)assert.equal(lightingAt(m).fixturePower,0)
  const [dawn,dusk,night]=[390,1080,1380].map(m=>lightingAt(m).fixturePower)
  assert.ok(dawn>.5&&dusk>dawn&&night>dusk)
  for(let m=0;m<1440;m++){
    const a=lightingAt(m).fixturePower,b=lightingAt(m+1).fixturePower
    assert.ok(a>=0&&a<=1&&Math.abs(a-b)<.02)
  }
  assert.equal(lightingAt(0).fixturePower,lightingAt(1440).fixturePower)
})
