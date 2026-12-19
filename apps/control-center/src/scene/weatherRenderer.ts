import type Phaser from 'phaser'
import { contains, project, unproject } from './isometric'
import type { StudioGeometry } from './tiledGeometry'
import type { Placement } from './studioComposition'
import { placementDepth } from './studioComposition'
import { gardenParticles, gardenSurface, windowWeather } from './weatherArt'
import type { Raster } from './weatherArt'
import type { WeatherKind } from './weather'
import { gardenSnowCap, isGardenProp, isFlexibleProp, stormAngle, stormBend, stormRowShift } from './gardenPropWeather'
import type { GardenPropFrame, FlexiblePropFrame } from './gardenPropWeather'

type BendCel={texture:Phaser.Textures.CanvasTexture;source:Phaser.Textures.Texture;sourceFrame:string;frame:FlexiblePropFrame;bend:number}
type Follower={image:Phaser.GameObjects.Image;x:number;y:number;key:string;frame:string;ox:number;oy:number;core:boolean}

/** Native-pixel effects; all display objects are visual-only, never hit surfaces. */
export class WeatherRenderer {
  private kind:WeatherKind='clear'
  private elapsed=0
  private lastFrame=-1
  private lampPower=0
  private grounds:{garden:StudioGeometry['gardens'][number];sprite:Phaser.GameObjects.Image;texture:Phaser.Textures.CanvasTexture}[]=[]
  private windows=new Map<string,{mask:Raster;texture:Phaser.Textures.CanvasTexture;sprites:Phaser.GameObjects.Image[];seed:number}>()
  private bands=new Map<number,Phaser.GameObjects.Graphics>()
  private textures:string[]=[]
  private water=new Set<string>()
  private props:{frame:GardenPropFrame;sprite:Phaser.GameObjects.Image;snow:Phaser.GameObjects.Image;seed:number;flex?:Phaser.GameObjects.Image;followers:Follower[]}[]=[]
  private bendCels=new Map<string,BendCel>()
  constructor(private scene:Phaser.Scene,private plan:StudioGeometry,composition:readonly Placement[]){
    for(const p of composition)if(p.frame==='garden-water')this.water.add(Math.floor(p.x)+','+Math.floor(p.y))
    for(const garden of plan.gardens){
      const key='weather:ground:'+garden.id
      const width=(garden.width+garden.height)*plan.tile.width/2,height=(garden.width+garden.height)*plan.tile.height/2
      const texture=this.createTexture(key,width,height)
      const center=project(garden.x+garden.width/2,garden.y+garden.height/2,plan.tile)
      const sprite=scene.add.image(center.x,center.y,key).setDepth(-9510).setVisible(false)
      this.grounds.push({garden,texture,sprite})
      // Half-diagonal depth buckets keep falling precipitation behind
      // closer walls and props instead of a screen-wide rain overlay.
      for(let band=Math.floor((garden.x+garden.y)*2);band<=Math.ceil((garden.x+garden.y+garden.width+garden.height)*2);band++){
        if(!this.bands.has(band))this.bands.set(band,scene.add.graphics().setDepth(band*50+2.5).setVisible(false))
      }
    }
  }
  private createTexture(key:string,width:number,height:number){
    const texture=this.scene.textures.createCanvas(key,width,height)
    if(!texture)throw Error('Unable to create weather texture')
    this.textures.push(key);return texture
  }
  private paint(texture:Phaser.Textures.CanvasTexture,raster:Raster){
    const ctx=texture.getContext(),data=ctx.createImageData(raster.width,raster.height)
    data.data.set(raster.pixels);ctx.putImageData(data,0,0);texture.refresh()
  }
  addWindow(item:Placement,sprite:Phaser.GameObjects.Image){
    if(item.kind!=='window')return
    const axis=item.direction==='x'?'x':'y'
    const seed=((Math.floor(item.x*2)+Math.floor(item.y*2)*3)%4)*73
    const key='weather:window:'+axis+':'+seed
    let entry=this.windows.get(key)
    if(!entry){
      const source=this.scene.textures.get('studio-materials'),f=source.get('window-mask-'+axis)
      const scratch=document.createElement('canvas');scratch.width=f.cutWidth;scratch.height=f.cutHeight
      const ctx=scratch.getContext('2d',{willReadFrequently:true})!
      ctx.drawImage(source.getSourceImage() as CanvasImageSource,f.cutX,f.cutY,f.cutWidth,f.cutHeight,0,0,f.cutWidth,f.cutHeight)
      const mask={width:f.cutWidth,height:f.cutHeight,pixels:ctx.getImageData(0,0,f.cutWidth,f.cutHeight).data}
      entry={mask,texture:this.createTexture(key,mask.width,mask.height),sprites:[],seed}
      this.windows.set(key,entry)
    }
    entry.sprites.push(this.scene.add.image(sprite.x,sprite.y,key).setOrigin(sprite.originX,sprite.originY)
      .setDepth(placementDepth(item)+.1).setVisible(false))
  }
  addProp(item:Placement,sprite:Phaser.GameObjects.Image,followers:Phaser.GameObjects.Image[]=[]){
    if(!isGardenProp(item))return
    const key='weather:snow:'+item.frame
    if(!this.scene.textures.exists(key)){
      const source=this.scene.textures.get('studio-materials'),f=source.get(item.frame)
      const scratch=document.createElement('canvas');scratch.width=f.cutWidth;scratch.height=f.cutHeight
      const ctx=scratch.getContext('2d',{willReadFrequently:true})!
      ctx.drawImage(source.getSourceImage() as CanvasImageSource,f.cutX,f.cutY,f.cutWidth,f.cutHeight,0,0,f.cutWidth,f.cutHeight)
      this.paint(this.createTexture(key,f.cutWidth,f.cutHeight),gardenSnowCap(item.frame,
        {width:f.cutWidth,height:f.cutHeight,pixels:ctx.getImageData(0,0,f.cutWidth,f.cutHeight).data}))
    }
    const snow=this.scene.add.image(sprite.x,sprite.y,key).setOrigin(sprite.originX,sprite.originY)
      .setDepth(placementDepth(item)+.05).setVisible(false)
    const flex=isFlexibleProp(item.frame)?this.scene.add.image(sprite.x,sprite.y,sprite.texture.key,sprite.frame.name)
      .setOrigin(sprite.originX,sprite.originY).setDepth(placementDepth(item)).setVisible(false):undefined
    this.props.push({frame:item.frame,sprite,snow,flex,seed:(item.x*1.7+item.y*.9)%6.28,
      followers:followers.map(image=>({image,x:image.x-sprite.x,y:image.y-sprite.y,
        key:image.texture.key,frame:image.frame.name,ox:image.originX,oy:image.originY,
        core:image.texture.key.startsWith('fixture-core:')}))})
  }
  private paintBend(cel:BendCel){
    const f=cel.source.get(cel.sourceFrame),ctx=cel.texture.getContext()
    const source=cel.source.getSourceImage() as CanvasImageSource
    ctx.clearRect(0,0,f.cutWidth,f.cutHeight)
    ctx.imageSmoothingEnabled=false
    // Translate exact native rows, not the whole sprite. No fractional
    // resampling, stretched base, or gap at the pot/pedestal joint.
    for(let y=0;y<f.cutHeight;y++){
      ctx.drawImage(source,f.cutX,f.cutY+y,f.cutWidth,1,stormRowShift(cel.frame,cel.bend,y),y,f.cutWidth,1)
    }
    cel.texture.refresh()
  }
  private bendKey(source:Phaser.Textures.Texture,sourceFrame:string,frame:FlexiblePropFrame,bend:number){
    const key='weather:bend:'+source.key+':'+sourceFrame+':'+bend
    if(!this.bendCels.has(key)){
      const f=source.get(sourceFrame)
      const cel={texture:this.createTexture(key,f.cutWidth,f.cutHeight),source,sourceFrame,frame,bend}
      this.paintBend(cel);this.bendCels.set(key,cel)
    }
    return key
  }
  private swayProps(storm:boolean){
    for(const {frame,sprite,seed,flex,followers} of this.props){
      if(isFlexibleProp(frame)&&flex){
        const bend=storm?stormBend(frame,this.elapsed,seed):0
        sprite.setVisible(!bend);flex.setVisible(!!bend)
        if(bend){
          const key=this.bendKey(sprite.texture,sprite.frame.name,frame,bend)
          if(flex.texture.key!==key)flex.setTexture(key).setOrigin(sprite.originX,sprite.originY)
        }
        for(const follower of followers){
          const {image,x,y,key,frame:sourceFrame,ox,oy,core}=follower
          if(core){
            // Use the exact same row transform for emitting pixels,
            // rather than rotating a detached glass/light overlay.
            const next=bend?this.bendKey(this.scene.textures.get(key),sourceFrame,frame,bend):key
            if(image.texture.key!==next)image.setTexture(next,bend?undefined:sourceFrame).setOrigin(ox,oy)
          }else{
            const emitterRow=Math.round(y+sprite.displayOriginY)
            image.setPosition(sprite.x+x+stormRowShift(frame,bend,emitterRow),sprite.y+y)
          }
        }
      }else{
        sprite.setRotation((storm?stormAngle(frame,this.elapsed,seed):0)*Math.PI/180)
      }
    }
  }
  setLightPower(power:number){
    this.lampPower=power
    this.applyLightPower()
    // The lighting atlas has just been recolored; refresh only the bounded
    // set of already-created bend cels, including while motion is paused.
    for(const cel of this.bendCels.values())this.paintBend(cel)
  }
  private applyLightPower(){
    // Snow/fog and glazing stay subdued under nighttime lighting.
    const groundAlpha=1-this.lampPower*(this.kind==='snow'?.37:this.kind==='fog'?.25:0)
    for(const {sprite} of this.grounds)sprite.setAlpha(groundAlpha)
    for(const entry of this.windows.values())for(const sprite of entry.sprites)sprite.setAlpha(1-this.lampPower*.20)
    for(const {snow} of this.props)snow.setAlpha(1-this.lampPower*.30)
  }
  setWeather(kind:WeatherKind){
    this.kind=kind;this.elapsed=0;this.lastFrame=-1
    this.swayProps(false)
    for(const {snow} of this.props)snow.setVisible(kind==='snow')
    for(const {garden,sprite,texture} of this.grounds){
      const visible=kind!=='clear'&&kind!=='cloudy';sprite.setVisible(visible)
      if(visible)this.paint(texture,gardenSurface(garden,this.plan.tile,kind,(x,y)=>this.water.has(Math.floor(x)+','+Math.floor(y))))
    }
    for(const entry of this.windows.values())for(const sprite of entry.sprites)sprite.setVisible(kind!=='clear')
    this.applyLightPower()
    this.render()
  }
  update(delta:number){
    if(this.kind!=='rain'&&this.kind!=='snow'&&this.kind!=='storm')return
    this.elapsed+=Math.min(100,Math.max(0,delta))
    if(this.kind==='storm')this.swayProps(true)
    // Weather cels at 12.5 fps, deliberate native pixel animation.
    const frame=Math.floor(this.elapsed/80)
    if(frame!==this.lastFrame){this.lastFrame=frame;this.render()}
  }
  private render(){
    const kind=this.kind,precip=kind==='rain'||kind==='storm'||kind==='snow'
    for(const g of this.bands.values())g.clear().setVisible(precip)
    if(kind!=='clear')for(const entry of this.windows.values())this.paint(entry.texture,windowWeather(entry.mask,kind,this.elapsed,entry.seed))
    if(!precip)return
    this.plan.gardens.forEach((garden,index)=>{
      for(const p of gardenParticles(garden,kind,this.elapsed,1907+index*977)){
        const g=this.bands.get(Math.floor((p.ground.x+p.ground.y)*2))
        if(!g)continue
        const base=project(p.ground.x,p.ground.y,this.plan.tile)
        const x=Math.round(base.x),y=Math.round(base.y-p.height)
        // The cutaway is a roofless view; clip the *projected* particle
        // pixels too so weather does not visually spill over indoor rooms.
        const dot=(px:number,py:number,w:number=1,h:number=1)=>{
          const inside=(dx:number,dy:number)=>contains(garden,unproject(px+dx+.5,py+dy+.5,this.plan.tile))
          if(inside(0,0)&&inside(w-1,0)&&inside(0,h-1)&&inside(w-1,h-1)){g.fillRect(px,py,w,h);return}
          for(let j=0;j<h;j++)for(let i=0;i<w;i++)if(inside(i,j))g.fillRect(px+i,py+j,1,1)
        }
        if(p.kind==='flake'){
          g.fillStyle(0xe8f1f8,.86);dot(x,y,p.variant===0?1:2,2)
          if(p.variant===2)dot(x-1,y+1,4,1)
        }else if(p.kind==='rain'){
          const length=(kind==='storm'?13:9)+p.variant*2
          // Two-pixel segments remain readable at fit zoom; a short bright
          // leading head and softer tail give it actual falling direction.
          const opacity=kind==='storm'?.84:.75
          g.fillStyle(0x9dc7e7,opacity*.85)
          for(let i=0;i<length;i++){
            if(i===length-3)g.fillStyle(0x9dc7e7,opacity)
            dot(x+Math.floor((length-i)/3),y+i,i<2?1:2,1)
          }
        }else{
          g.fillStyle(0xa4cade,.63);dot(x-3,y,2,1);dot(x+2,y,2,1)
          dot(x-1,y-1,3,1);dot(x-1,y+1,3,1)
        }
      }
    })
  }
  destroy(){
    for(const key of this.textures)this.scene.textures.remove(key)
    this.textures=[];this.bands.clear();this.windows.clear();this.grounds=[];this.props=[];this.bendCels.clear()
  }
}
