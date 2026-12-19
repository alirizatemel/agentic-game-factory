export type AgentStatus = 'idle' | 'working' | 'waiting' | 'success' | 'awaiting_review' | 'failed' | 'offline' | 'paused' | 'budget_blocked'
export interface AgentSnapshot {
  id: string
  name: string
  status: AgentStatus
  currentTask: string | null
}
export interface FactorySnapshot {
  schemaVersion: 1
  mode: 'mock'
  projectName: string
  cursor: number
  recordedCostUsd: number | null
  agents: readonly AgentSnapshot[]
}
export const statusLabels: Record<AgentStatus, string> = {
  idle: 'Idle', working: 'Working', waiting: 'Waiting', success: 'Completed', awaiting_review: 'Review required',
  failed: 'Failed', offline: 'Offline', paused: 'Paused', budget_blocked: 'Budget blocked',
}
export function summarize(snapshot: FactorySnapshot) {
  return {
    working: snapshot.agents.filter(a => a.status === 'working').length,
    completed: snapshot.agents.filter(a => a.status === 'success').length,
    reviews: snapshot.agents.filter(a => a.status === 'awaiting_review').length,
    issues: snapshot.agents.filter(a => a.status === 'failed' || a.status === 'budget_blocked').length,
  }
}
export function formatCost(value: number | null): string {
  return value === null ? 'Unknown' : new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' }).format(value)
}
export function findAgent(snapshot: FactorySnapshot, id: string | null): AgentSnapshot | undefined {
  return snapshot.agents.find(agent => agent.id === id)
}
