import { contains, unproject } from './isometric.ts'
import type { Bounds, Point, TileSize } from './isometric'
import type { WeatherKind } from './weather'
export type Raster={width:number;height:number;pixels:Uint8ClampedArray}
export type WeatherParticle={ground:Point;height:number;kind:'rain'|'flake'|'ripple';variant:number}
const clamp=(v:number,min=0,max=1)=>Math.max(min,Math.min(max,v))
const wrap=(v:number)=>((v%1)+1)%1
/** Deterministic pseudo-random values; no per-frame resampling/flicker. */
export function noise(seed:number){
  let x=(seed|0)+0x6d2b79f5
  x=Math.imul(x^(x>>>15),x|1)
  x^=x+Math.imul(x^(x>>>7),x|61)
  return ((x^(x>>>14))>>>0)/4294967296
}
function raster(width:number,height:number):Raster{return {width,height,pixels:new Uint8ClampedArray(width*height*4)}}
function pixel(out:Raster,x:number,y:number,r:number,g:number,b:number,a:number){
  if(x<0||y<0||x>=out.width||y>=out.height||a<=0)return
  out.pixels.set([r,g,b,Math.round(clamp(a,0,255))],(y*out.width+x)*4)
}
/** Precipitation is sampled in garden logical coordinates, never in a room.
 * Stable trajectories fall towards the ground; wrap after landing.
 */
export function gardenParticles(bounds:Bounds,kind:WeatherKind,elapsed:number,seed:number):WeatherParticle[]{
  const count=kind==='rain'?95:kind==='storm'?138:kind==='snow'?80:0
  const out:WeatherParticle[]=[]
  const t=elapsed/1000
  for(let i=0;i<count;i++){
    const s=seed+7*i
    const snowfall=kind==='snow'
    const speed=snowfall?.39+noise(s+1)*.23:kind==='storm'?2.2+noise(s+1)*1.2:1.6+noise(s+1)*.8
    const phase=wrap(noise(s+2)+t*speed)
    const drift=snowfall?Math.sin(t*1.3+noise(s+3)*6.28)*.045:(phase-.5)*(kind==='storm'?.045:.022)
    const x=bounds.x+.13+wrap(noise(s+4)+drift)*(bounds.width-.26)
    const y=bounds.y+.13+noise(s+5)*(bounds.height-.26)
    const variant=Math.floor(noise(s+6)*3)
    if(!snowfall&&phase>.92){
      out.push({ground:{x,y},height:1,kind:'ripple',variant});continue
    }
    out.push({ground:{x,y},height:Math.round((1-phase)*(snowfall?88:105))+2,kind:snowfall?'flake':'rain',variant})
  }
  return out
}

/** Ground overlay in the exact projected garden footprint. Ponds keep their
 * water identity; snow clumps and wet speckles are stable native pixels.
 */
export function gardenSurface(bounds:Bounds,tile:TileSize,kind:WeatherKind,water:(x:number,y:number)=>boolean):Raster{
  const width=Math.round((bounds.width+bounds.height)*tile.width/2)
  const height=Math.round((bounds.width+bounds.height)*tile.height/2)
  const out=raster(width,height),center={x:bounds.x+bounds.width/2,y:bounds.y+bounds.height/2}
  if(kind==='clear'||kind==='cloudy')return out
  for(let y=0;y<height;y++)for(let x=0;x<width;x++){
    const offset=unproject(x+.5-width/2,y+.5-height/2,tile)
    const p={x:center.x+offset.x,y:center.y+offset.y}
    if(!contains(bounds,p))continue
    const pond=water(p.x,p.y)
    const n=noise(Math.floor(x/3)+Math.floor(y/2)*977)
    if(kind==='snow'){
      // Snow cover keeps underlying paths visible; darker speckled patches
      // give a crunchy pixel-art finish rather than an opaque white slab.
      if(pond){pixel(out,x,y,131,184,210,25);continue}
      const patch=Math.sin(x*.065+y*.11)+Math.cos(y*.079-x*.024)
      const alpha=n<.10?39:patch>.05?174:125
      pixel(out,x,y,218,234,240,alpha)
    }else if(kind==='fog'){
      const edge=Math.min(p.x-bounds.x,bounds.x+bounds.width-p.x,p.y-bounds.y,bounds.y+bounds.height-p.y)
      const cloud=(Math.sin(y*.056+x*.018)+Math.cos(x*.025-y*.039)+2)/4
      pixel(out,x,y,193,211,222,(32+cloud**1.45*104)*clamp(edge/.85))
    }else{
      const alpha=kind==='storm'?67:43
      pixel(out,x,y,47,81,114,alpha)
      if(n>.978&&!pond)pixel(out,x,y,151,199,222,115)
    }
  }
  return out
}

/** All weather pixels are explicitly gated by the original pane alpha mask.
 * The mullions, window sill, wall and original hit tests are untouched.
 */
export function windowWeather(mask:Raster,kind:WeatherKind,elapsed:number,seed:number):Raster{
  const out=raster(mask.width,mask.height)
  if(kind==='clear')return out
  const phase=Math.floor(elapsed/125)
  for(let y=0;y<mask.height;y++)for(let x=0;x<mask.width;x++){
    if(!mask.pixels[(y*mask.width+x)*4+3])continue
    if(kind==='cloudy'){
      pixel(out,x,y,155,181,205,55+Math.round((Math.sin(y*.16+x*.04)+1)*12))
    }else if(kind==='fog'){
      pixel(out,x,y,195,212,222,105+Math.round((1+Math.sin(y*.23+x*.05))*27))
    }else if(kind==='snow'){
      const neighbors=[[1,0],[-1,0],[0,1],[0,-1],[2,0],[-2,0],[0,2],[0,-2]]
      const edge=neighbors.some(([dx,dy])=>{
        const nx=x+dx,ny=y+dy
        return nx<0||ny<0||nx>=mask.width||ny>=mask.height||!mask.pixels[(ny*mask.width+nx)*4+3]
      })
      const n=noise(x+101*y+seed)
      pixel(out,x,y,179,210,228,edge?130+Math.round(n*75):38)
      if(noise(x+101*(y-phase)+seed)>.955)pixel(out,x,y,235,246,255,215)
    }else{
      const heavy=kind==='storm'
      pixel(out,x,y,76,117,152,heavy?82:48)
      // Droplets have a fixed column; their short trails descend at
      // different speeds, with no changes to the pane alpha boundary.
      const column=noise(x*197+seed)
      const travel=wrap((y+noise(x+seed)*50-phase*(1+Math.floor(column*2)))/17)
      if(column>(heavy?.48:.64)&&travel<.22)pixel(out,x,y,177,218,241,travel<.08?220:125)
    }
  }
  return out
}
