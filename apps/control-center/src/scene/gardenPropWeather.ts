import type { Placement } from './studioComposition'
import type { Raster } from './weatherArt'

const SWAY = {
  'plant-pot': 8,
  'garden-lantern': 4,
  'bench-garden': 1.5,
  'garden-stone': .8,
} as const
export type GardenPropFrame = keyof typeof SWAY
export function isGardenProp(item:Pick<Placement,'kind'|'frame'>):item is Pick<Placement,'kind'> & {frame:GardenPropFrame} {
  return item.kind==='garden' && Object.hasOwn(SWAY,item.frame)
}

// The approved atlas's native top-face material values. Mask by both
// material and height: foliage tips, seat/back rail, stone crown and
// lantern roof/ledges, never the glass, legs, or transparent silhouette.
function deposition(frame:GardenPropFrame,r:number,g:number,b:number,x:number,y:number){
  const rgb=(r<<16)|(g<<8)|b
  switch(frame){
    case 'plant-pot':
      return rgb===0x75a171||rgb===0x80a879&&y<=23||
        rgb===0x528e65&&y<=22||rgb===0x376e56&&y<=22||
        rgb===0x493d3e&&y>=34&&y<=37&&(x<=27||x>=36)
    case 'bench-garden': return rgb===0x9b704e
    case 'garden-stone': return rgb===0x8b9998
    case 'garden-lantern': return [0x8c9a93,0x788782,0x798783,0x74817c].includes(rgb)
  }
}

/** Native pixel snow caps retain the original outline and shaded sides. */
export function gardenSnowCap(frame:GardenPropFrame,source:Raster):Raster {
  const {width,height}=source,pixels=new Uint8ClampedArray(width*height*4),mask=new Uint8Array(width*height)
  for(let y=0;y<height;y++)for(let x=0;x<width;x++){
    const p=y*width+x,i=p*4
    if(source.pixels[i+3]&&deposition(frame,source.pixels[i],source.pixels[i+1],source.pixels[i+2],x,y))mask[p]=1
  }
  for(let y=0;y<height;y++)for(let x=0;x<width;x++){
    const p=y*width+x
    if(!mask[p])continue
    const lip=y===height-1||!mask[p+width]
    const shaded=lip&&!mask[p-1]&&x>0
    const color=shaded?[175,196,214]:lip?[190,211,228]:[229,240,249]
    pixels.set([...color,255],p*4)
  }
  return {width,height,pixels}
}

/** Shared, smooth gusts with a small local phase offset; degrees about the
 * ground pivot. Mass/stiffness are artistic, not a physical simulation. */
export function stormAngle(frame:GardenPropFrame,elapsedMs:number,seed:number):number {
  const t=Math.max(0,elapsedMs)/1000
  const onset=Math.min(1,t/.4)
  const gust=.67*Math.sin(t*3.1)+.23*Math.sin(t*5.4+seed)+.1*Math.sin(t*8.2+seed*.7)
  return SWAY[frame]*gust*onset
}

export function rotateOffset(x:number,y:number,radians:number){
  const cos=Math.cos(radians),sin=Math.sin(radians)
  return {x:x*cos-y*sin,y:x*sin+y*cos}
}
