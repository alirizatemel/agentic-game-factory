import { contains, unproject } from './isometric.ts'
import type { Bounds, Point, TileSize } from './isometric'
import type { Placement } from './studioComposition'
import type { StudioGeometry } from './tiledGeometry'

export type FixtureFrame='lamp-floor'|'garden-lantern'
export type GlowRaster={width:number;height:number;pixels:Uint8ClampedArray}
export const FIXTURE_SPECS={
  // Native frame coordinates of the illuminated shade / lantern glass.
  'lamp-floor':{emitter:{x:32,y:21},haloDiameter:72,radius:1.75,haloAlpha:.53,floorAlpha:.64},
  'garden-lantern':{emitter:{x:32,y:24},haloDiameter:64,radius:1.9,haloAlpha:.58,floorAlpha:.69},
} as const
export function isFixture(frame:string):frame is FixtureFrame{
  return frame==='lamp-floor'||frame==='garden-lantern'
}
export function fixtureBounds(plan:StudioGeometry,p:Placement):Bounds|undefined{
  return p.roomId?plan.rooms.find(r=>r.id===p.roomId)?.bounds:plan.gardens.find(g=>contains(g,p))
}
function raster(width:number,height:number,paint:(dx:number,dy:number)=>readonly [number,number,number,number]):GlowRaster{
  const pixels=new Uint8ClampedArray(width*height*4)
  for(let y=0;y<height;y++)for(let x=0;x<width;x++){
    pixels.set(paint(x+.5-width/2,y+.5-height/2),(y*width+x)*4)
  }
  return {width,height,pixels}
}
const quantize=(x:number)=>Math.floor(Math.max(0,Math.min(1,x))*24)/24
function glow(distance:number):readonly [number,number,number,number]{
  const falloff=Math.max(0,1-distance)
  // A warm inner light, orange fringe and stepped, smoothly fading
  // native-pixel opacity. No animated jitter or screen-wide overlay.
  return [255,Math.round(151+83*falloff),Math.round(53+108*falloff),Math.round(255*quantize(falloff**1.55))]
}
export function fixtureHalo(frame:FixtureFrame):GlowRaster{
  const diameter=FIXTURE_SPECS[frame].haloDiameter
  return raster(diameter,diameter,(x,y)=>glow(Math.hypot(x,y)/(diameter/2)))
}
export function fixtureFloor(frame:FixtureFrame,source:Point,bounds:Bounds,tile:TileSize):GlowRaster{
  const radius=FIXTURE_SPECS[frame].radius
  const width=2*Math.ceil(tile.width/Math.SQRT2*radius)
  const height=2*Math.ceil(tile.height/Math.SQRT2*radius)
  return raster(width,height,(x,y)=>{
    const offset=unproject(x,y,tile)
    // The wall/border stops light from bleeding through into a different
    // room, hallway or the empty space outside the studio.
    if(!contains(bounds,{x:source.x+offset.x,y:source.y+offset.y}))return [0,0,0,0]
    return glow(Math.hypot(offset.x,offset.y)/radius)
  })
}
/** Extract only yellow/orange light-emitting pixels; keep poles and dark metal unlit. */
export function fixtureCore(width:number,height:number,source:Uint8ClampedArray):GlowRaster{
  const pixels=new Uint8ClampedArray(source.length)
  for(let i=0;i<source.length;i+=4){
    const [r,g,b,a]=source.subarray(i,i+4)
    if(!a||r<145||g<85||b>=g*.83||r<=g)continue
    const brightness=(r+g)/510
    pixels.set([255,Math.round(189+60*brightness),Math.round(94+107*brightness),a],i)
  }
  return {width,height,pixels}
}
