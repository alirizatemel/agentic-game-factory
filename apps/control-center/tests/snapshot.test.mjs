import test from 'node:test'
import assert from 'node:assert/strict'
import { summarize, formatCost, findAgent } from '../src/domain/snapshot.ts'
const fixture = { schemaVersion:1, mode:'mock', projectName:'Demo', cursor:0, recordedCostUsd:null, agents:[
  {id:'a',name:'A',status:'working',currentTask:null},
  {id:'b',name:'B',status:'awaiting_review',currentTask:null},
  {id:'c',name:'C',status:'budget_blocked',currentTask:null},
  {id:'d',name:'D',status:'offline',currentTask:null},
]}
test('summary reflects states',()=>assert.deepEqual(summarize(fixture),{working:1,completed:0,reviews:1,issues:1}))
test('missing cost is not zero',()=>{assert.equal(formatCost(null),'Unknown');assert.equal(formatCost(0),'$0.00')})
test('selection handles unknown and null',()=>{assert.equal(findAgent(fixture,'a')?.name,'A');assert.equal(findAgent(fixture,'missing'),undefined);assert.equal(findAgent(fixture,null),undefined)})
