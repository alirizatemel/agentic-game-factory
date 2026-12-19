import type { Placement } from './studioComposition'
import type { StudioGeometry } from './tiledGeometry'
import type { Point } from './isometric'

/** Visual-only local-clock lighting. No location, weather, jobs or network. */
export const DAY_MINUTES=1440
export type LightingGroup='office'|'corridor'|'garden'|'architecture'|'fixture'
export type Tone={dark:number;light:number}
export type LightingProfile={background:number;poolAlpha:number;fixturePower:number;tones:Record<LightingGroup,Tone>}
const tone=(dark:number,light:number):Tone=>({dark,light})
const night:LightingProfile={
  background:0x080f20,poolAlpha:.34,fixturePower:1,tones:{
    office:tone(0x110e17,0xffd6a1),corridor:tone(0x0a1123,0xb8c7e7),
    garden:tone(0x050d20,0x728fc6),architecture:tone(0x070e20,0x9aaed3),
    fixture:tone(0x100d1b,0xffe0a5),
  },
}
const dawn:LightingProfile={
  background:0x1c2538,poolAlpha:.21,fixturePower:.65,tones:{
    office:tone(0x181820,0xffe4bd),corridor:tone(0x121c2b,0xe1dbce),
    garden:tone(0x101c30,0xe3c5ba),architecture:tone(0x101726,0xd7c9c9),
    fixture:tone(0x15141b,0xffdfa9),
  },
}
const day:LightingProfile={
  background:0x233449,poolAlpha:.045,fixturePower:0,tones:{
    office:tone(0x121a21,0xfff7ed),corridor:tone(0x142136,0xf1f5ff),
    garden:tone(0x15251e,0xf2fff3),architecture:tone(0x132238,0xecf4ff),
    fixture:tone(0x121a22,0xfff5dc),
  },
}
const dusk:LightingProfile={
  background:0x251c30,poolAlpha:.25,fixturePower:.82,tones:{
    office:tone(0x1b1422,0xffd2a4),corridor:tone(0x171729,0xd9c0cb),
    garden:tone(0x14152e,0xcaa0be),architecture:tone(0x141425,0xc7aac9),
    fixture:tone(0x1b1420,0xffdaa0),
  },
}
const keys:readonly [number,LightingProfile][]=[
  [0,night],[285,night],[390,dawn],[540,day],[930,day],[1080,dusk],[1230,night],[1440,night],
]
export const LIGHTING_PRESETS={dawn:390,day:720,dusk:1080,night:1380} as const
export const LIGHTING_GROUPS:readonly LightingGroup[]=['office','corridor','garden','architecture','fixture']
const channel=(c:number,shift:number)=>(c>>shift)&255
export function mixColor(a:number,b:number,t:number){
  return [16,8,0].reduce((out,shift)=>out|(Math.round(channel(a,shift)+(channel(b,shift)-channel(a,shift))*t)<<shift),0)
}
export function normalizeMinute(minute:number){
  return Number.isFinite(minute)?((minute%DAY_MINUTES)+DAY_MINUTES)%DAY_MINUTES:720
}
export function localMinute(now=new Date()){return now.getHours()*60+now.getMinutes()}
export function formatMinute(minute:number){
  const m=Math.floor(normalizeMinute(minute))
  return String(Math.floor(m/60)).padStart(2,'0')+':'+String(m%60).padStart(2,'0')
}
export function parseMinute(value:string){
  if(!/^\d{2}:\d{2}$/.test(value))return null
  const [h,m]=value.split(':').map(Number)
  return h<24&&m<60?h*60+m:null
}
export function phaseName(minute:number){
  const m=normalizeMinute(minute)
  return m<285||m>=1230?'Night':m<540?'Dawn':m<930?'Day':'Dusk'
}
export function lightingAt(minute:number):LightingProfile{
  const m=normalizeMinute(minute)
  const i=keys.findIndex(([time])=>time>m)
  const [start,a]=keys[i-1],[end,b]=keys[i]
  // Smoothstep makes color velocity continuous at the palette landmarks.
  const linear=(m-start)/(end-start),t=linear*linear*(3-2*linear)
  return {
    background:mixColor(a.background,b.background,t),
    poolAlpha:a.poolAlpha+(b.poolAlpha-a.poolAlpha)*t,
    fixturePower:a.fixturePower+(b.fixturePower-a.fixturePower)*t,
    tones:Object.fromEntries(LIGHTING_GROUPS.map(group=>[group,{
      dark:mixColor(a.tones[group].dark,b.tones[group].dark,t),
      light:mixColor(a.tones[group].light,b.tones[group].light,t),
    }])) as LightingProfile['tones'],
  }
}
/** Two-endpoint color ramp for both renderers and vector geometry. */
export function shadeColor(color:number,tone:Tone){
  return [16,8,0].reduce((out,shift)=>{
    const f=channel(color,shift)/255
    return out|(Math.round(channel(tone.dark,shift)*(1-f)+channel(tone.light,shift)*f)<<shift)
  },0)
}
export function groupForPlacement(p:Placement):LightingGroup{
  if(p.frame==='lamp-floor'||p.frame==='garden-lantern')return 'fixture'
  if(p.kind==='garden'||p.frame.startsWith('garden-'))return 'garden'
  if(p.kind==='wall'||p.kind==='cutaway'||p.kind==='window'||p.kind==='door')return 'architecture'
  return p.roomId?'office':'corridor'
}
export function characterLightAt(plan:StudioGeometry,p:Point):LightingGroup{
  return plan.rooms.some(({bounds:b})=>p.x>=b.x&&p.y>=b.y&&p.x<b.x+b.width&&p.y<b.y+b.height)?'office':'corridor'
}
