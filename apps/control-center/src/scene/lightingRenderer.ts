import type Phaser from 'phaser'
import type { LightingGroup, LightingProfile, Tone } from './lighting'
import { shadeColor } from './lighting'

export type AtlasId='studio-materials'|'cozy-motion'
type LitAtlas={texture:Phaser.Textures.CanvasTexture;source:ImageData;output:ImageData;group:LightingGroup;signature:string}

/**
 * Use a bounded set of native runtime atlas copies in both WebGL and
 * Canvas. This ensures identical palette math on all GPUs, including the
 * software WebGL path. Original pixels, frame IDs and hit masks never change.
 */
export class LightingRenderer {
  private variants=new Map<string,LitAtlas>()
  private originals=new Map<AtlasId,ImageData>()
  constructor(private scene:Phaser.Scene,private profile:LightingProfile){}
  setProfile(profile:LightingProfile){
    this.profile=profile
    for(const atlas of this.variants.values())this.paint(atlas)
  }
  private paint(atlas:LitAtlas){
    const tone=this.profile.tones[atlas.group]
    const signature=tone.dark+':'+tone.light
    if(atlas.signature===signature)return
    const src=atlas.source.data,out=atlas.output.data
    const lookup=channelLut(tone)
    for(let i=0;i<src.length;i+=4){
      if(!src[i+3])continue
      out[i]=lookup[0][src[i]];out[i+1]=lookup[1][src[i+1]];out[i+2]=lookup[2][src[i+2]]
      out[i+3]=src[i+3]
    }
    atlas.texture.getContext().putImageData(atlas.output,0,0)
    atlas.texture.refresh()
    atlas.signature=signature
  }
  private canvasKey(atlas:AtlasId,group:LightingGroup){
    const key='lighting:'+atlas+':'+group
    if(this.variants.has(key))return key
    const original=this.scene.textures.get(atlas)
    let source=this.originals.get(atlas)
    if(!source){
      const base=original.get('__BASE')
      const scratch=document.createElement('canvas')
      scratch.width=base.width;scratch.height=base.height
      const ctx=scratch.getContext('2d',{willReadFrequently:true})!
      ctx.drawImage(original.getSourceImage() as CanvasImageSource,0,0)
      source=ctx.getImageData(0,0,scratch.width,scratch.height)
      this.originals.set(atlas,source)
    }
    const texture=this.scene.textures.createCanvas(key,source.width,source.height)
    if(!texture)throw new Error('Unable to create local lighting texture')
    for(const name of original.getFrameNames()){
      const f=original.get(name)
      texture.add(name,0,f.cutX,f.cutY,f.cutWidth,f.cutHeight)
    }
    const variant={texture,source,output:texture.getContext().createImageData(source.width,source.height),group,signature:''}
    this.paint(variant);this.variants.set(key,variant)
    return key
  }
  apply(sprite:Phaser.GameObjects.Image,atlas:AtlasId,group:LightingGroup,frame=sprite.frame.name){
    const key=this.canvasKey(atlas,group)
    if(sprite.texture.key!==key||sprite.frame.name!==frame){
      const x=sprite.originX,y=sprite.originY
      sprite.setTexture(key,frame).setOrigin(x,y)
    }
  }
  destroy(){
    for(const key of this.variants.keys())this.scene.textures.remove(key)
    this.variants.clear();this.originals.clear()
  }
}
function channelLut(tone:Tone){
  return [16,8,0].map(shift=>Uint8Array.from({length:256},(_,i)=>(shadeColor(i<<shift,tone)>>shift)&255))
}
