import type { AgentSnapshot, AgentStatus, FactorySnapshot } from './snapshot'

export const MOCK_SCENARIOS = {
  mixed: 'Mixed overview',
  production: 'Production',
  completed: 'Completed work',
  risk: 'Risk & blocked work',
} as const
export type MockScenario=keyof typeof MOCK_SCENARIOS
type Assignment=readonly [AgentStatus,string|null]
const scenarios:Record<MockScenario,Record<string,Assignment>>={
  mixed:{
    orchestrator:['working','Plan entrance hall (demo)'],
    developer:['awaiting_review','Scene brief (demo)'],
    qa:['failed','Fixture validation (demo)'],
    documentation:['success','Asset inventory (demo)'],
    'environment-artist':['working','Garden material study (demo)'],
    'cost-control':['budget_blocked','Provider request (demo)'],
  },
  production:{
    orchestrator:['working','Plan entrance hall (demo)'],
    developer:['working','Scene brief (demo)'],
    qa:['working','Fixture validation (demo)'],
    documentation:['working','Asset inventory (demo)'],
    'environment-artist':['working','Garden material study (demo)'],
    'cost-control':['idle',null],
    integration:['waiting','Scene brief dependency (demo)'],
  },
  completed:{
    orchestrator:['success','Plan entrance hall (demo)'],
    developer:['success','Scene brief (demo)'],
    qa:['success','Fixture validation (demo)'],
    documentation:['success','Asset inventory (demo)'],
    'environment-artist':['success','Garden material study (demo)'],
    'cost-control':['idle',null],
    integration:['awaiting_review','Integration package (demo)'],
  },
  risk:{
    orchestrator:['paused','Dispatch paused (demo)'],
    developer:['failed','Scene brief (demo)'],
    qa:['failed','Fixture validation (demo)'],
    documentation:['waiting','Asset inventory dependency (demo)'],
    'environment-artist':['awaiting_review','Garden material study (demo)'],
    'cost-control':['budget_blocked','Provider request (demo)'],
    integration:['waiting','Scene brief dependency (demo)'],
  },
}
/** Explicit examples, never autonomous transitions or actual task execution.
 * All fixtures preserve the same agent identity and recorded-cost semantics. */
export function mockScenario(base:FactorySnapshot,scenario:MockScenario):FactorySnapshot{
  return {...base,agents:base.agents.map((a):AgentSnapshot=>{
    const [status,currentTask]=scenarios[scenario][a.id]??['offline',null]
    return {...a,status,currentTask}
  })}
}
