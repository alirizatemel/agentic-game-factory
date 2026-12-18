import type { StudioGeometry, StudioRoom } from './tiledGeometry'
import type { Point } from './isometric'

type Edge = StudioRoom['door']['edge']
export interface Placement extends Point {
  id: string
  frame: string
  kind: 'floor' | 'wall' | 'cutaway' | 'door' | 'window' | 'furniture' | 'garden' | 'character'
  roomId?: string
  edge?: Edge
  segment?: number
  direction?: 'x' | 'y'
}
type RoomDecor = { floor: string; desk: string; base: string; extras: readonly [number, number, string][] }
const decor: Record<string, RoomDecor> = {
  orchestrator: { floor: 'floor-parquet', desk: 'desk-dual-monitor', base: 'neutral', extras: [[0,0,'board-planning'],[0,3,'shelf-books'],[4,4,'plant-pot']] },
  developer: { floor: 'floor-office', desk: 'desk-dual-monitor', base: 'coder', extras: [[4,0,'server-rack'],[4,3,'shelf-books'],[0,4,'plant-pot']] },
  'game-designer': { floor: 'floor-carpet', desk: 'desk-drafting', base: 'designer', extras: [[0,0,'board-planning'],[0,3,'shelf-books'],[4,4,'lamp-floor']] },
  integration: { floor: 'floor-office', desk: 'desk-dual-monitor', base: 'coder', extras: [[4,0,'server-rack'],[4,3,'cabinet-files'],[0,4,'plant-pot']] },
  qa: { floor: 'floor-office', desk: 'desk-dual-monitor', base: 'qa', extras: [[0,0,'board-planning'],[0,3,'cabinet-files'],[4,4,'plant-pot']] },
  build: { floor: 'floor-concrete', desk: 'desk-workstation', base: 'builder', extras: [[4,0,'server-rack'],[4,3,'server-rack'],[0,4,'cabinet-files']] },
  'cost-control': { floor: 'floor-carpet', desk: 'desk-workstation', base: 'producer', extras: [[0,0,'cabinet-files'],[0,3,'shelf-books'],[4,4,'printer-copier']] },
  review: { floor: 'floor-review', desk: 'table-review', base: 'neutral', extras: [[4,0,'board-planning'],[3,2,'chair-office'],[2,2,'chair-office'],[1,4,'sofa-lounge'],[3,4,'coffee-station']] },
  'concept-artist': { floor: 'floor-parquet', desk: 'desk-drafting', base: 'artist', extras: [[0,0,'board-planning'],[0,3,'shelf-books'],[4,4,'lamp-floor']] },
  'environment-artist': { floor: 'floor-parquet', desk: 'desk-dual-monitor', base: 'designer', extras: [[0,0,'plant-pot'],[0,3,'desk-drafting'],[4,4,'plant-pot']] },
  narrative: { floor: 'floor-parquet', desk: 'desk-workstation', base: 'artist', extras: [[0,0,'shelf-books'],[0,3,'sofa-lounge'],[4,4,'lamp-floor']] },
  documentation: { floor: 'floor-carpet', desk: 'desk-workstation', base: 'producer', extras: [[0,0,'shelf-books'],[0,3,'cabinet-files'],[4,4,'printer-copier']] },
  '3d-asset': { floor: 'floor-office', desk: 'desk-dual-monitor', base: 'builder', extras: [[4,0,'desk-drafting'],[4,3,'shelf-books'],[0,4,'lamp-floor']] },
  'material-texture': { floor: 'floor-checker', desk: 'desk-drafting', base: 'designer', extras: [[4,0,'desk-workstation'],[4,3,'cabinet-files'],[0,4,'plant-pot']] },
  'sound-designer': { floor: 'floor-carpet', desk: 'audio-workstation', base: 'sound', extras: [[4,0,'shelf-books'],[4,3,'desk-workstation'],[0,4,'lamp-floor']] },
  server: { floor: 'floor-server', desk: 'desk-workstation', base: 'builder', extras: [[4,0,'server-rack'],[4,1,'server-rack'],[4,2,'server-rack'],[4,3,'server-rack'],[0,4,'cabinet-files']] },
}
const edges: Edge[] = ['north', 'west', 'south', 'east']
const back = (e: Edge) => e === 'north' || e === 'west'
export function edgePoint(room: StudioRoom, edge: Edge, segment: number): Point {
  const b = room.bounds
  if (edge === 'north' || edge === 'south') return { x: segment + .5, y: b.y + (edge === 'south' ? b.height : 0) }
  return { x: b.x + (edge === 'east' ? b.width : 0), y: segment + .5 }
}
// A segment lies on a single canonical grid edge; two touching offices share it.
const wallKey = (p: Point, axis: string) => axis + ':' + p.x + ',' + p.y
const openDoors = new Set(['orchestrator','integration','qa','review','concept-artist','narrative','material-texture','sound-designer'])
export function buildComposition(plan: StudioGeometry): Placement[] {
  const result: Placement[] = []
  const floor = (x: number, y: number, frame: string, roomId?: string) =>
    result.push({ id: 'floor:'+x+','+y, kind: 'floor', x,y,frame,roomId })
  const cells = (b: { x: number; y: number; width: number; height: number }, fn: (x:number,y:number)=>void) => {
    for(let y=b.y;y<b.y+b.height;y++) for(let x=b.x;x<b.x+b.width;x++) fn(x,y)
  }
  for (const b of plan.corridors) cells(b,(x,y)=>floor(x,y,'floor-corridor'))
  const walls = new Map<string, Placement>()
  for (const room of plan.rooms) {
    const b=room.bounds, style=decor[room.id]
    if (!style) throw new Error('Missing room decor: '+room.id)
    cells(b,(x,y)=>floor(x,y,style.floor,room.id))
    for (const edge of edges) {
      const axis = edge === 'north' || edge === 'south' ? 'x' : 'y'
      const start=axis==='x'?b.x:b.y, end=start+(axis==='x'?b.width:b.height)
      const doorSegment=axis==='x'?room.door.inside[0]:room.door.inside[1]
      for(let segment=start;segment<end;segment++){
        const p=edgePoint(room,edge,segment), id=wallKey(p,axis)
        const door=room.door.edge===edge && segment===doorSegment
        const window=room.window.edge===edge && segment>=room.window.start && segment<=room.window.end
        const kind=door?'door':window?'window':back(edge)?'wall':'cutaway'
        const frame=door?'door-'+(openDoors.has(room.id)?'open':'closed')+'-'+axis:window?'window-'+axis:'wall-'+axis
        const existing=walls.get(id)
        // Shared office partition is a single low wall, never a doubled
        // facade. Canonical portal/window metadata has precedence.
        if (existing) {
          if (door||window||existing.kind==='door'||existing.kind==='window') throw Error('Overlapping portal/window: '+id)
          existing.kind='cutaway'
        } else walls.set(id,{...p,id,kind,frame,roomId:room.id,edge,segment,direction:axis})
      }
    }
    const furniture=(id:string,x:number,y:number,frame:string)=>result.push({id:room.id+':'+id,kind:'furniture',frame,x:x+.5,y:y+.5,roomId:room.id})
    furniture('desk',...room.deskAnchor,style.desk)
    // Character sits visually near the workstation (standing idle pose);
    // the actual walkAnchor and portal cell remain free of furniture.
    if(room.kind==='agent') {
      const x=room.deskAnchor[0]+.5,y=room.deskAnchor[1]+1.5
      result.push({id:room.id+':character',roomId:room.id,kind:'character',frame:'agent-'+style.base+'-se',x,y})
      furniture('chair',room.deskAnchor[0]+(room.door.edge==='east'?-1:1),room.deskAnchor[1]+1,'chair-office')
    }
    style.extras.forEach(([dx,dy,frame],i)=>furniture('extra-'+i,b.x+dx,b.y+dy,frame))
  }
  result.push(...walls.values())
  for(const g of plan.gardens){
    const zen=g.id==='zen-garden'
    cells(g,(x,y)=>{
      const dx=x-g.x,dy=y-g.y
      const frame=zen
        ? (dx>=3&&dx<=5&&dy>=2&&dy<=5?'garden-water':dx===1||dy===7||(dx>=2&&dx<=6&&dy>=1&&dy<=6&&(dx===2||dx===6||dy===1||dy===6))?'garden-paver':dx===0||dx===8||dy===0||dy===9?'garden-grass':'garden-gravel')
        : (dx===4||dy===4?'garden-paver':dx===0||dx===8||dy===0||dy===9?'garden-flowers':'garden-grass')
      floor(x,y,frame)
    })
    const props: [number,number,string][] = zen
      ? [[2,2,'garden-stone'],[6,5,'garden-stone'],[1,0,'garden-lantern'],[7,7,'garden-lantern'],[3,8,'bench-garden'],[0,3,'plant-pot'],[8,2,'plant-pot'],[6,0,'plant-pot'],[0,8,'plant-pot'],[8,6,'plant-pot'],[5,8,'garden-stone']]
      : [[1,1,'plant-pot'],[7,2,'plant-pot'],[2,7,'plant-pot'],[7,8,'plant-pot'],[3,3,'bench-garden'],[5,5,'bench-garden'],[4,1,'garden-lantern'],[4,8,'garden-lantern'],[1,5,'garden-stone'],[0,2,'plant-pot'],[8,5,'plant-pot'],[2,0,'plant-pot'],[6,9,'plant-pot']]
    props.forEach(([dx,dy,frame],i)=>result.push({id:g.id+':prop-'+i,kind:'garden',frame,x:g.x+dx+.5,y:g.y+dy+.5}))
  }
  return result
}
// Isometric painter ordering uses the base/contact point, not sprite height.
// Stable tie-break avoids jumping as mock snapshots change.
export function placementDepth(p: Placement) {
  if(p.kind==='floor') return -10000+(p.x+p.y)
  const rank=p.kind==='character'?3:p.kind==='furniture'||p.kind==='garden'?2:1
  return (p.x+p.y)*100+rank
}
