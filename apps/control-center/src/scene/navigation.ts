import type { StudioGeometry } from './tiledGeometry'
import type { DoorStates } from './doors'
import type { Placement } from './studioComposition'

export type Cell = readonly [number, number]
export const cellKey = ([x,y]: Cell) => x + ',' + y
const same = (a: Cell,b: Cell) => a[0]===b[0] && a[1]===b[1]
const directions: Cell[] = [[1,0],[0,1],[-1,0],[0,-1]]

// Logical grid only. Furniture occupies its current approved one-cell
// footprint; agents are not obstacles until movement is implemented.
export function buildNavigation(plan: StudioGeometry, placements: readonly Placement[]) {
  const areas = new Map<string,string>()
  for (const room of plan.rooms) {
    const b=room.bounds
    for(let y=b.y;y<b.y+b.height;y++)for(let x=b.x;x<b.x+b.width;x++)areas.set(cellKey([x,y]),room.id)
  }
  for (const b of plan.corridors)
    for(let y=b.y;y<b.y+b.height;y++)for(let x=b.x;x<b.x+b.width;x++)areas.set(cellKey([x,y]),'corridor')
  const blocked = new Set(placements.filter(p=>p.kind==='furniture').map(p=>cellKey([Math.floor(p.x),Math.floor(p.y)])))
  const portals = new Map<string,string>()
  for (const r of plan.rooms) {
    portals.set(cellKey(r.door.inside)+'>'+cellKey(r.door.outside),r.id)
    portals.set(cellKey(r.door.outside)+'>'+cellKey(r.door.inside),r.id)
  }
  function isWalkable(cell: Cell) {
    const [x,y]=cell
    return Number.isInteger(x)&&Number.isInteger(y)&&x>=0&&y>=0&&x<plan.width&&y<plan.height &&
      areas.has(cellKey(cell)) && !!plan.walkability[y*plan.width+x] && !blocked.has(cellKey(cell))
  }
  function canStep(a: Cell,b: Cell,doors: DoorStates) {
    if(!isWalkable(a)||!isWalkable(b)||Math.abs(a[0]-b[0])+Math.abs(a[1]-b[1])!==1) return false
    if(areas.get(cellKey(a))===areas.get(cellKey(b))) return true
    const room=portals.get(cellKey(a)+'>'+cellKey(b))
    return room!==undefined && doors[room]==='open'
  }
  function route(start: Cell,goal: Cell,doors: DoorStates,occupied: ReadonlySet<string> = new Set()): Cell[] | null {
    if(!isWalkable(start)||!isWalkable(goal)||occupied.has(cellKey(start))||occupied.has(cellKey(goal))) return null
    const queue: Cell[]=[start], previous=new Map<string,Cell|null>([[cellKey(start),null]])
    for(let i=0;i<queue.length;i++){
      const current=queue[i]
      if(same(current,goal)){
        const path: Cell[]=[]
        let step: Cell|null=current
        while(step){path.push(step);step=previous.get(cellKey(step))??null}
        return path.reverse()
      }
      for(const [dx,dy] of directions){
        const next: Cell=[current[0]+dx,current[1]+dy]
        if(previous.has(cellKey(next))||occupied.has(cellKey(next))||!canStep(current,next,doors))continue
        previous.set(cellKey(next),current);queue.push(next)
      }
    }
    return null
  }
  return {isWalkable,canStep,route}
}
