import type { StudioGeometry } from './tiledGeometry'

export type DoorState = 'open' | 'closed'
export type DoorStates = Readonly<Record<string, DoorState>>
const initiallyOpen = new Set(['orchestrator','integration','qa','review','concept-artist','narrative','material-texture','sound-designer'])

export function initialDoorState(roomId: string): DoorState {
  return initiallyOpen.has(roomId) ? 'open' : 'closed'
}
export function initialDoors(plan: StudioGeometry): DoorStates {
  return Object.fromEntries(plan.rooms.map(room => [room.id, initialDoorState(room.id)]))
}
export function toggleDoor(plan: StudioGeometry, states: DoorStates, roomId: string): DoorStates {
  if (!plan.rooms.some(room => room.id === roomId)) return states
  return { ...states, [roomId]: states[roomId] === 'open' ? 'closed' : 'open' }
}
export function doorFrame(state: DoorState, axis: 'x' | 'y') {
  return 'door-' + state + '-' + axis
}
