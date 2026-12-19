import type { StudioGeometry } from './tiledGeometry'
import type { Placement } from './studioComposition'
import type { DoorStates } from './doors'
import { buildNavigation, cellKey } from './navigation.ts'
import type { Cell } from './navigation'

export type Direction = 'ne'|'se'|'sw'|'nw'
export type Motion = 'idle'|'work'|'walk'
// 32 horizontal native pixels per tile; a 4-frame planted half-stride
// moves the body exactly 4px, matching the compact contact foot’s backward arc.
export const STEP_MS=2560
export const REVIEW_MS=900
export const WALK_FRAME_MS=80
export const WALK_FRAME_COUNT=8
export function walkFrameIndex(elapsed:number){return Math.floor(Math.max(0,elapsed)/WALK_FRAME_MS)%WALK_FRAME_COUNT}
export type DemoPlan = { agentId:string; base:string; path:Cell[]; doors:string[] }
export type DemoResult = {ok:true;plan:DemoPlan}|{ok:false;reason:'unknown'|'closed'|'blocked';doors:string[]}
export type DemoPose={x:number;y:number;direction:Direction;mode:'walk'|'idle';frame:number;phase:'outbound'|'review'|'returning'|'complete'}
const cell=(p:Placement):Cell=>[Math.floor(p.x),Math.floor(p.y)]
export function directionBetween(a:Cell,b:Cell):Direction {
  if(b[0]>a[0])return 'se'
  if(b[0]<a[0])return 'nw'
  if(b[1]>a[1])return 'sw'
  return 'ne'
}
export function motionFrame(base:string,direction:Direction,mode:Motion,index:number) {
  return 'agent-'+base+'-'+direction+'-'+mode+'-'+index
}
export function baseFromFrame(frame:string) { return frame.replace(/^agent-/,'').replace(/-(ne|se|sw|nw)$/,'') }
export function idleFrameIndex(elapsed:number,offset=0) {
  return ((elapsed+offset)%2400)>=1900?1:0
}
export function workFrameIndex(elapsed:number,offset=0) {
  return [0,1,0,2][Math.floor((elapsed+offset)/360)%4]
}
export function planDemo(plan:StudioGeometry,placements:readonly Placement[],agentId:string,doors:DoorStates):DemoResult{
  const character=placements.find(p=>p.kind==='character'&&p.roomId===agentId)
  const room=plan.rooms.find(r=>r.id===agentId&&r.kind==='agent')
  const review=plan.rooms.find(r=>r.id==='review')
  if(!character||!room||!review)return {ok:false,reason:'unknown',doors:[]}
  const required=[room.id,review.id]
  const closed=required.filter(id=>doors[id]!=='open')
  if(closed.length)return {ok:false,reason:'closed',doors:closed}
  const occupied=new Set(placements.filter(p=>p.kind==='character'&&p.roomId!==agentId).map(p=>cellKey(cell(p))))
  const path=buildNavigation(plan,placements).route(cell(character),review.walkAnchor,doors,occupied)
  if(!path||path.length<2)return {ok:false,reason:'blocked',doors:[]}
  return {ok:true,plan:{agentId,base:baseFromFrame(character.frame),path,doors:required}}
}
export function demoDuration(demo:DemoPlan){return (demo.path.length-1)*STEP_MS*2+REVIEW_MS}
export function demoPose(demo:DemoPlan,elapsed:number):DemoPose {
  const path=demo.path,travel=(path.length-1)*STEP_MS
  const t=Math.max(0,elapsed)
  const home=path[0],goal=path[path.length-1]
  if(t>=travel*2+REVIEW_MS)return {x:home[0]+.5,y:home[1]+.5,direction:'se',mode:'idle',frame:0,phase:'complete'}
  if(t>=travel&&t<travel+REVIEW_MS) return {x:goal[0]+.5,y:goal[1]+.5,direction:directionBetween(path[path.length-2],goal),mode:'idle',frame:0,phase:'review'}
  const returning=t>=travel+REVIEW_MS
  const legTime=returning?t-travel-REVIEW_MS:t
  const index=Math.min(path.length-2,Math.floor(legTime/STEP_MS))
  const progress=(legTime-index*STEP_MS)/STEP_MS
  const a=returning?path[path.length-1-index]:path[index]
  const b=returning?path[path.length-2-index]:path[index+1]
  return {x:a[0]+.5+(b[0]-a[0])*progress,y:a[1]+.5+(b[1]-a[1])*progress,
    direction:directionBetween(a,b),mode:'walk',frame:walkFrameIndex(legTime),phase:returning?'returning':'outbound'}
}
export function routeStillOpen(demo:DemoPlan,doors:DoorStates) {
  return demo.doors.every(id=>doors[id]==='open')
}

export function doorReserved(demo:DemoPlan|null,roomId:string) {
  return demo?.doors.includes(roomId)??false
}
