import type { FactorySnapshot, AgentSnapshot } from '../domain/snapshot'
import plan from '../../../../assets/factory/factory-floor-plan.json'
const names: Record<string, string> = {
  orchestrator: 'Orchestrator', 'game-designer': 'Game Designer', developer: 'Developer',
  integration: 'Integration', qa: 'QA', build: 'Build', 'cost-control': 'Cost Control',
  documentation: 'Documentation', narrative: 'Narrative', 'concept-artist': 'Concept Artist',
  'environment-artist': 'Environment Artist', '3d-asset': '3D Asset',
  'material-texture': 'Material & Texture', 'sound-designer': 'Sound Designer',
}
export const mockSnapshot: FactorySnapshot = {
  schemaVersion: 1, mode: 'mock', projectName: 'Project Mansion', cursor: 0, recordedCostUsd: null,
  agents: plan.rooms.filter(room => room.kind === 'agent').map((room): AgentSnapshot => ({
    id: room.id, name: names[room.id] ?? room.id,
    status: room.id === 'orchestrator' ? 'working' : room.id === 'developer' ? 'awaiting_review' : room.id === 'qa' ? 'failed' : 'offline',
    currentTask: room.id === 'orchestrator' ? 'Plan entrance hall (demo)' : room.id === 'developer' ? 'Scene brief (demo)' : room.id === 'qa' ? 'Fixture validation (demo)' : null,
  })),
}
