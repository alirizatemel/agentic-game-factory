import { contains, unproject } from './isometric.ts'
import type { StudioGeometry, StudioRoom } from './tiledGeometry'
import type { Point } from './isometric'
import type { AgentSnapshot } from '../domain/snapshot'
export function roomName(room: StudioRoom, agents: readonly AgentSnapshot[]) {
  return agents.find(a=>a.id===room.id)?.name ?? (room.id==='review'?'Director Review':room.id==='server'?'Infrastructure':room.id)
}
export interface HitSurface {
  roomId?: string
  kind: 'door' | 'room' | 'other'
  contains: (p: Point) => boolean
}
export type RoomAction = { type: 'door' | 'room'; roomId: string }

// Surfaces are supplied in front-to-back painter order, including opaque
// blockers. Transparent door pixels do not swallow clicks on a room behind.
export function pickRoomAction(plan: StudioGeometry, point: Point, surfaces: readonly HitSurface[]): RoomAction | null {
  const top=surfaces.find(s=>s.contains(point))
  if(top){
    if(top.roomId&&top.kind!=='other'&&plan.rooms.some(r=>r.id===top.roomId))return {type:top.kind,roomId:top.roomId}
    return null
  }
  const logical=unproject(point.x,point.y,plan.tile)
  const room=plan.rooms.find(r=>contains(r.bounds,logical))
  return room?{type:'room',roomId:room.id}:null
}

export function pointInPolygon(p: Point, polygon: readonly Point[]) {
  let inside=false
  for(let i=0,j=polygon.length-1;i<polygon.length;j=i++){
    const a=polygon[i],b=polygon[j]
    if((a.y>p.y)!==(b.y>p.y)&&p.x<(b.x-a.x)*(p.y-a.y)/(b.y-a.y)+a.x)inside=!inside
  }
  return inside
}
