import type { AgentSnapshot, AgentStatus } from '../domain/snapshot'
export const statusColors:Record<AgentStatus,number>={
  idle:0x70b7f4, working:0xffcf83, waiting:0x8dc7f0, success:0x82e0ac,
  awaiting_review:0xb9a1ff, failed:0xff808a, offline:0x647d97,
  paused:0xaabbd0, budget_blocked:0xffaa72,
}
export const signalGlyphs={
  working:['00000','00000','10101','10101','00000'],
  success:['00001','00001','10010','01010','00100'],
  failed:['00100','00100','00100','00000','00100'],
  budget_blocked:['01110','01010','11111','11011','11111'],
  awaiting_review:['11110','10011','11101','10001','11111'],
  waiting:['11111','01010','00100','01010','11111'],
  paused:['11011','11011','11011','11011','11011'],
} as const
export type SignalStatus=keyof typeof signalGlyphs
export function hasSignal(status:AgentStatus):status is SignalStatus{
  return Object.hasOwn(signalGlyphs,status)
}
export const SUCCESS_DURATION=1600
export type Pixel={x:number;y:number;w:number;h:number;color:number;alpha:number}
export type SignalState={status:AgentStatus;successAt:number|null}
export function nextSignalState(previous:SignalState|undefined,status:AgentStatus,now:number,motion:boolean):SignalState {
  // Initial snapshot and repeated redraws must never invent completions.
  if(status!=='success'||!motion)return {status,successAt:null}
  if(previous?.status==='success')return previous
  return {status,successAt:previous?now:null}
}
/** Original native-pixel signal. Activity cycles, not a progress bar.
 * Risk has a stable icon and a gentle outline (no flashing). */
export function signalPixels(state:SignalState,now:number,motion:boolean):Pixel[]{
  if(!hasSignal(state.status))return []
  const {status}=state,color=statusColors[status],out:Pixel[]=[]
  const rect=(x:number,y:number,w:number,h:number,c:number,alpha=1)=>out.push({x,y,w,h,color:c,alpha})
  // Stepped corners, two-pixel edge and dark high-contrast inset.
  rect(-13,-11,26,22,0x10192b)
  rect(-11,-13,22,26,0x10192b)
  rect(-11,-11,22,1,color,.95);rect(-11,10,22,1,color,.8)
  rect(-12,-10,1,20,color,.85);rect(11,-10,1,20,color,.85)
  rect(-2,12,4,3,0x10192b);rect(-1,15,2,2,color,.85)
  if(status==='working'){
    const active=motion?Math.floor(now/240)%3:1
    for(let i=0;i<3;i++)rect(-8+i*6,-2,4,4,color,i===active?1:.44)
  }else{
    const glyph=signalGlyphs[status]
    for(let y=0;y<5;y++)for(let x=0;x<5;x++)if(glyph[y][x]==='1')rect(-7+x*3,-7+y*3,3,3,color)
  }
  if(status==='failed'||status==='budget_blocked'){
    const a=motion?.42+.28*(1+Math.sin(now/410))/2:.65
    // Two stable outer corner marks; never a screen-wide flash.
    for(const side of [-1,1]){
      const x=side===-1?-19:16
      rect(x,-10,3,7,color,a);rect(x,3,3,7,color,a)
    }
  }
  if(status==='success'&&motion&&state.successAt!==null){
    const age=now-state.successAt
    if(age>=0&&age<SUCCESS_DURATION){
      const t=age/SUCCESS_DURATION,alpha=1-t*t,radius=17+Math.round(t*16)
      for(let i=0;i<6;i++){
        const angle=i*Math.PI/3+Math.PI/6
        const x=Math.round(Math.cos(angle)*radius),y=Math.round(Math.sin(angle)*radius-t*9)
        const c=i%2?0xffdc91:color
        rect(x-1,y-3,3,7,c,alpha);rect(x-3,y-1,7,3,c,alpha)
      }
    }
  }
  return out
}
export function reconcileSignals(previous:ReadonlyMap<string,SignalState>,agents:readonly AgentSnapshot[],now:number,motion:boolean){
  return new Map(agents.map(a=>[a.id,nextSignalState(previous.get(a.id),a.status,now,motion)]))
}
