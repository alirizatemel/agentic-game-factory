import test from 'node:test'
import assert from 'node:assert/strict'
import { statusLabels, summarize } from '../src/domain/snapshot.ts'
import { MOCK_SCENARIOS, mockScenario } from '../src/domain/mockScenarios.ts'
import { hasSignal, nextSignalState, reconcileSignals, signalPixels, SUCCESS_DURATION, statusColors, signalGlyphs } from '../src/scene/statusEffects.ts'

const agents=['orchestrator','developer','qa','documentation','environment-artist','cost-control','integration','sound-designer'].map(id=>({id,name:id,status:'offline',currentTask:null}))
const base={schemaVersion:1,mode:'mock',projectName:'Demo',cursor:0,recordedCostUsd:null,agents}
test('every mock scenario preserves identities, no spending, and scenario-specific summaries',()=>{
  const expected={mixed:[2,1,1,2],production:[5,0,0,0],completed:[0,5,1,0],risk:[0,0,1,3]}
  for(const scenario of Object.keys(MOCK_SCENARIOS)){
    const s=mockScenario(base,scenario),summary=summarize(s)
    assert.deepEqual(s.agents.map(a=>a.id),agents.map(a=>a.id))
    assert.deepEqual([summary.working,summary.completed,summary.reviews,summary.issues],expected[scenario])
    assert.equal(s.cursor,0);assert.equal(s.recordedCostUsd,null);assert.equal(s.mode,'mock')
    assert.ok(s.agents.every(a=>a.currentTask===null||a.currentTask.endsWith('(demo)')))
    assert.deepEqual(s,mockScenario(base,scenario))
  }
  assert.ok(base.agents.every(a=>a.status==='offline'))
})
test('each actionable state has a unique colored glyph, idle/offline have none',()=>{
  const keys=Object.keys(statusLabels).filter(hasSignal)
  assert.equal(keys.length,7)
  assert.equal(new Set(keys.map(k=>statusColors[k])).size,7)
  assert.equal(new Set(keys.map(k=>signalGlyphs[k].join(''))).size,7)
  for(const k of keys){
    const pixels=signalPixels({status:k,successAt:null},0,false)
    assert.ok(pixels.length>5&&pixels.some(p=>p.color===statusColors[k]))
    assert.ok(pixels.every(p=>Number.isInteger(p.x)&&Number.isInteger(p.y)&&p.alpha>0&&p.alpha<=1))
    assert.deepEqual(pixels,signalPixels({status:k,successAt:null},900,false))
  }
  for(const k of ['idle','offline'])assert.deepEqual(signalPixels({status:k,successAt:null},0,true),[])
})
test('success only celebrates a real mock transition; repeated snapshots and selection never replay',()=>{
  let states=reconcileSignals(new Map(),mockScenario(base,'mixed').agents,100,true)
  assert.equal(states.get('documentation').successAt,null)
  states=reconcileSignals(states,mockScenario(base,'production').agents,200,true)
  states=reconcileSignals(states,mockScenario(base,'completed').agents,300,true)
  const s=states.get('developer')
  assert.equal(s.successAt,300)
  assert.equal(reconcileSignals(states,mockScenario(base,'completed').agents,800,true).get('developer').successAt,300)
  const staticPixels=signalPixels(s,300,false),active=signalPixels(s,400,true)
  assert.ok(active.length>staticPixels.length)
  assert.deepEqual(signalPixels(s,300+SUCCESS_DURATION,true),staticPixels)
  assert.equal(nextSignalState(s,'failed',900,true).successAt,null)
  assert.equal(nextSignalState({status:'working',successAt:null},'success',900,false).successAt,null)
  assert.equal(nextSignalState(undefined,'success',900,true).successAt,null)
})
test('production activity cycles without increasing progress, risk pulses never erase icon',()=>{
  const working={status:'working',successAt:null}
  const a=signalPixels(working,0,true),b=signalPixels(working,240,true)
  assert.notDeepEqual(a,b)
  assert.deepEqual(a,signalPixels(working,720,true))
  assert.equal(a.length,b.length)
  for(const status of ['failed','budget_blocked']){
    const state={status,successAt:null}
    const a=signalPixels(state,0,true),b=signalPixels(state,600,true)
    assert.notDeepEqual(a,b)
    assert.deepEqual(a.filter(p=>p.alpha===1),b.filter(p=>p.alpha===1))
  }
})
