import Phaser from 'phaser'
import materialAtlas from '../../../../assets/factory/art/studio-materials.phaser.json'
import materialUrl from '../../../../assets/factory/art/studio-materials.png?url'
import motionAtlas from '../../../../assets/factory/art/characters/cozy-motion.phaser.json'
import motionUrl from '../../../../assets/factory/art/characters/cozy-motion.png?url'
import { studioGeometry as plan } from './factoryMap'
import { buildComposition, placementDepth } from './studioComposition'
import type { Placement } from './studioComposition'
import type { AgentSnapshot } from '../domain/snapshot'
import { corners, extent, project } from './isometric'
import type { Bounds, Point } from './isometric'
import { fitCamera, resizeCamera, transformCamera, panCamera, screenToWorld } from './camera'
import type { CameraView } from './camera'
import { doorFrame, initialDoors } from './doors'
import type { DoorStates } from './doors'
import { pickRoomAction, pointInPolygon, roomName } from './roomInteraction'
import type { HitSurface } from './roomInteraction'
import { baseFromFrame, demoPose, idleFrameIndex, motionFrame, routeStillOpen, workFrameIndex } from './agentMotion'
import type { DemoPlan, DemoPose, Direction, Motion } from './agentMotion'
import { characterLightAt, groupForPlacement, lightingAt, localMinute, normalizeMinute, shadeColor } from './lighting'
import type { LightingGroup } from './lighting'
import { LightingRenderer } from './lightingRenderer'
import type { AtlasId } from './lightingRenderer'
import { fixtureBounds, fixtureCore, fixtureFloor, fixtureHalo, FIXTURE_SPECS, isFixture } from './fixtureLighting'
import type { GlowRaster } from './fixtureLighting'
import { weatherLighting } from './weather'
import type { WeatherKind } from './weather'
import { WeatherRenderer } from './weatherRenderer'
import { statusColors } from './statusEffects'
import { StatusRenderer } from './statusRenderer'

const tile = plan.tile
const vertices = (b: Bounds) => corners(b, tile).map(p => new Phaser.Math.Vector2(p.x, p.y))
const groundExtent = extent(plan.width, plan.height, tile)
// Native 64px walls plus platform thickness and projected swing headroom.
const world = { x: groundExtent.x - 16, y: groundExtent.y - 72,
  width: groundExtent.width + 32, height: groundExtent.height + 88 }
const composition = buildComposition(plan)
const frames = materialAtlas.frames as Record<string, {pivot:{x:number;y:number}}>
type DepthSurface = HitSurface & { depth:number; order?:number }


export class StudioScene extends Phaser.Scene {
  private selection?: Phaser.GameObjects.Graphics
  private labels?: Phaser.GameObjects.Container
  private showLabels = true
  private characters = new Map<string, Phaser.GameObjects.Image>()
  private characterHomes = new Map<string, Placement>()
  private characterSurfaces = new Map<string, DepthSurface>()
  private motionEnabled = true
  private sceneVisible = true
  private elapsed = 0
  private demoElapsed = 0
  private demo: DemoPlan | null = null
  private phase: DemoPose['phase'] | null = null
  private doorStates = initialDoors(plan)
  private doors = new Map<string, {sprite: Phaser.GameObjects.Image; axis: 'x'|'y'}>()
  private surfaces: DepthSurface[] = []
  private labelSurfaces: HitSurface[] = []
  private agents: readonly AgentSnapshot[] = []
  private selectedId: string | null = null
  private view?: CameraView
  private ready = false
  private lightingMinute=localMinute()
  private lighting=lightingAt(this.lightingMinute)
  private lightingRenderer?:LightingRenderer
  private litSprites=new Map<Phaser.GameObjects.Image,{atlas:AtlasId;group:LightingGroup}>()
  private cutaways:{graphics:Phaser.GameObjects.Graphics;item:Placement}[]=[]
  private foundation?:Phaser.GameObjects.Graphics
  private lightPools:Phaser.GameObjects.Image[]=[]
  private fixtureLights:{image:Phaser.GameObjects.Image;strength:number}[]=[]
  private fixtureTextures=new Set<string>()
  private weather:WeatherKind='clear'
  private weatherRenderer?:WeatherRenderer
  private statusRenderer?:StatusRenderer
  private showSignals=true

  constructor(private readonly onSelect: (id: string) => void, private readonly onReady: () => void, private readonly onError: () => void, private readonly onCamera: (view: CameraView) => void, private readonly onDoor: (id: string) => void, private readonly onDemoPhase: (phase: DemoPose['phase']|'blocked') => void) {
    super('studio')
  }

  preload() {
    this.load.atlas('studio-materials', materialUrl, materialAtlas)
    this.load.atlas('cozy-motion', motionUrl, motionAtlas)
  }

  create() {
    if (!this.textures.exists('studio-materials') ||
        this.textures.get('studio-materials').getFrameNames().length !== Object.keys(materialAtlas.frames).length ||
        !this.textures.exists('cozy-motion') || this.textures.get('cozy-motion').getFrameNames().length!==Object.keys(motionAtlas.frames).length) {
      this.onError(); return
    }
    // A subtle foundation under the exact footprints, drawn below the
    // native atlas floor. No tile/door/room coordinates are changed.
    this.lightingRenderer=new LightingRenderer(this,this.lighting)
    this.foundation=this.add.graphics().setDepth(-20000)
    this.drawFoundation()
    this.createLightPools()
    this.weatherRenderer=new WeatherRenderer(this,plan,composition)
    for (const item of composition) {
      const point = project(item.x,item.y,tile)
      if(item.kind==='cutaway') { this.cutaway(item); continue }
      const pivot=frames[item.frame]?.pivot
      if(!pivot) { this.onError(); return }
      const sprite=this.add.image(point.x,point.y,'studio-materials',item.frame)
        .setOrigin(pivot.x,pivot.y).setDepth(placementDepth(item))
      this.registerLight(sprite,'studio-materials',groupForPlacement(item))
      const fixtureFollowers=isFixture(item.frame)?this.createFixtureLights(item,point,sprite):undefined
      this.weatherRenderer.addProp(item,sprite,fixtureFollowers)
      if(item.kind==='window')this.weatherRenderer.addWindow(item,sprite)
      if(item.kind==='character' && item.roomId) { this.characters.set(item.roomId,sprite);this.characterHomes.set(item.roomId,item) }
      if(item.kind==='door' && item.roomId && item.direction) this.doors.set(item.roomId,{sprite,axis:item.direction})
      if(item.kind!=='floor') {
        const surface: DepthSurface = {
        depth:placementDepth(item), roomId:item.roomId,
        kind:item.kind==='door'?'door':item.roomId?'room':'other',
        contains:p=>{
          const x=Math.floor(p.x-sprite.x+sprite.displayOriginX)
          const y=Math.floor(p.y-sprite.y+sprite.displayOriginY)
          return x>=0&&y>=0&&x<sprite.width&&y<sprite.height&&
            (this.textures.getPixelAlpha(x,y,this.litSprites.get(sprite)?.atlas??'studio-materials',sprite.frame.name)??0)>0
        },
      }
      this.surfaces.push(surface)
      if(item.kind==='character'&&item.roomId)this.characterSurfaces.set(item.roomId,surface)
      }
    }
    this.statusRenderer=new StatusRenderer(this,new Map([...this.characterHomes].map(([id,home])=>[id,project(home.x,home.y,tile)])))
    this.statusRenderer.setMotion(this.motionEnabled)
    this.statusRenderer.setShown(this.showSignals)
    this.statusRenderer.setSnapshot(this.agents)
    this.selection = this.add.graphics().setDepth(-9000)
    this.labels = this.add.container().setDepth(100000)
    this.surfaces.sort((a,b)=>a.depth-b.depth).reverse()
    this.surfaces.forEach((s,i)=>s.order=i)
    this.ready = true
    this.applyLighting()
    this.weatherRenderer.setWeather(this.weather)
    this.applyDoors()
    this.redraw()
    this.resetView()
    this.scale.on('resize', this.resizeView, this)
    this.events.once('shutdown', () => {
      this.ready = false
      this.scale.off('resize', this.resizeView, this)
      this.view = undefined
      this.selection = undefined
      this.labels = undefined
      this.characters.clear()
      this.characterHomes.clear()
      this.characterSurfaces.clear()
      this.demo=null
      this.doors.clear()
      this.surfaces = []
      this.labelSurfaces = []
      this.statusRenderer?.destroy()
      this.statusRenderer=undefined
      this.weatherRenderer?.destroy()
      this.weatherRenderer=undefined
      this.lightingRenderer?.destroy()
      this.lightingRenderer=undefined
      this.litSprites.clear()
      this.foundation=undefined
      this.cutaways=[]
      this.lightPools=[]
      this.fixtureLights=[]
      for(const key of this.fixtureTextures)this.textures.remove(key)
      this.fixtureTextures.clear()
      this.textures.remove('office-light-pool')
    })
    this.onReady()
  }

  private cutaway(item: Placement) {
    // A 12px saw-cut partition retains the boundary without hiding props.
    // The original full-height atlas door/window segments are not cropped.
    const axis=item.direction==='x'
    const a=project(item.x-(axis ? .5 : 0),item.y-(axis?0:.5),tile)
    const b=project(item.x+(axis ? .5 : 0),item.y+(axis?0:.5),tile)
    const pt=(p:Point,dx=0,dy=0)=>new Phaser.Math.Vector2(p.x+dx,p.y+dy)
    const g=this.add.graphics().setDepth(placementDepth(item))
    this.cutaways.push({graphics:g,item})
    this.drawCutaway(g,item)
    const face=[pt(a),pt(b),pt(b,0,-12),pt(a,0,-12)]
    const top=[pt(a,0,-12),pt(b,0,-12),pt(b,axis?3:-3,-14),pt(a,axis?3:-3,-14)]
    this.surfaces.push({kind:'other',depth:placementDepth(item),contains:p=>pointInPolygon(p,face)||pointInPolygon(p,top)})
  }

  private registerLight(sprite:Phaser.GameObjects.Image,atlas:AtlasId,group:LightingGroup,frame=sprite.frame.name) {
    this.litSprites.set(sprite,{atlas,group})
    this.lightingRenderer?.apply(sprite,atlas,group,frame)
  }

  setLightingMinute(minute:number) {
    minute=normalizeMinute(minute)
    if(minute===this.lightingMinute)return
    this.lightingMinute=minute
    this.lighting=weatherLighting(lightingAt(minute),this.weather)
    if(this.ready)this.applyLighting()
  }

  setWeather(kind:WeatherKind) {
    if(this.weather===kind)return
    this.weather=kind
    this.lighting=weatherLighting(lightingAt(this.lightingMinute),kind)
    if(this.ready){
      this.applyLighting()
      this.weatherRenderer?.setWeather(kind)
    }
  }

  private applyLighting() {
    this.cameras.main.setBackgroundColor(this.lighting.background)
    this.drawFoundation()
    this.lightingRenderer?.setProfile(this.lighting)
    for(const [sprite,{atlas,group}] of this.litSprites)this.lightingRenderer?.apply(sprite,atlas,group)
    this.weatherRenderer?.setLightPower(this.lighting.fixturePower)
    for(const {graphics,item} of this.cutaways)this.drawCutaway(graphics,item)
    for(const light of this.lightPools)light.setAlpha(this.lighting.poolAlpha)
    for(const {image,strength} of this.fixtureLights){
      image.setAlpha(strength*this.lighting.fixturePower).setVisible(this.lighting.fixturePower>0)
    }
  }

  private drawFoundation() {
    const g=this.foundation
    if(!g)return
    g.clear()
    const tone=this.lighting.tones.architecture
    for (const bounds of [...plan.rooms.map(r=>r.bounds), ...plan.corridors, ...plan.gardens]) {
      const points=vertices(bounds)
      g.fillStyle(shadeColor(0x172234,tone)).fillPoints(points.map(p=>new Phaser.Math.Vector2(p.x,p.y+8)),true)
      for (const i of [1,2]){
        const a=points[i],b=points[i+1]
        g.fillStyle(shadeColor(i===1?0x29384b:0x202d40,tone)).fillPoints([a,b,
          new Phaser.Math.Vector2(b.x,b.y+8),new Phaser.Math.Vector2(a.x,a.y+8)],true)
      }
    }
  }

  private drawCutaway(g:Phaser.GameObjects.Graphics,item:Placement) {
    const axis=item.direction==='x'
    const a=project(item.x-(axis ? .5 : 0),item.y-(axis?0:.5),tile)
    const b=project(item.x+(axis ? .5 : 0),item.y+(axis?0:.5),tile)
    const pt=(p:Point,dx=0,dy=0)=>new Phaser.Math.Vector2(p.x+dx,p.y+dy)
    const tone=this.lighting.tones.architecture
    g.clear()
    g.fillStyle(shadeColor(0x26394e,tone)).fillPoints([pt(a),pt(b),pt(b,0,-12),pt(a,0,-12)],true)
    g.fillStyle(shadeColor(0x53677b,tone)).fillPoints([pt(a,0,-12),pt(b,0,-12),pt(b,axis?3:-3,-14),pt(a,axis?3:-3,-14)],true)
    g.lineStyle(1,shadeColor(0x162439,tone)).lineBetween(a.x,a.y,b.x,b.y)
  }

  private createLightPools() {
    // A native-pixel, quantized radial floor glow: shared texture, not a
    // screen overlay. Radius 2.1 tiles fits inside each 5x5 office and depth
    // places the light below walls, props and characters.
    const w=192,h=96
    const texture=this.textures.createCanvas('office-light-pool',w,h)
    if(!texture)return
    const ctx=texture.getContext(),pixels=ctx.createImageData(w,h)
    for(let y=0;y<h;y++)for(let x=0;x<w;x++){
      const r=Math.hypot((x+.5-w/2)/(w/2),(y+.5-h/2)/(h/2))
      const a=Math.floor(Math.max(0,1-r*r)**2*16)/16
      const i=(y*w+x)*4
      pixels.data[i]=255;pixels.data[i+1]=174;pixels.data[i+2]=80;pixels.data[i+3]=Math.round(a*255)
    }
    ctx.putImageData(pixels,0,0)
    texture.refresh()
    for(const {bounds:b} of plan.rooms){
      const p=project(b.x+b.width/2,b.y+b.height/2,tile)
      this.lightPools.push(this.add.image(p.x,p.y,'office-light-pool').setDepth(-9500).setAlpha(this.lighting.poolAlpha))
    }
  }

  private fixtureTexture(key:string,make:()=>GlowRaster) {
    if(this.textures.exists(key))return key
    const {width,height,pixels}=make()
    const texture=this.textures.createCanvas(key,width,height)
    if(!texture)return undefined
    const ctx=texture.getContext(),data=ctx.createImageData(width,height)
    data.data.set(pixels)
    ctx.putImageData(data,0,0)
    texture.refresh()
    this.fixtureTextures.add(key)
    return key
  }

  private createFixtureLights(item:Placement,point:Point,sprite:Phaser.GameObjects.Image) {
    if(!isFixture(item.frame))return
    const frame=item.frame,spec=FIXTURE_SPECS[frame],depth=placementDepth(item)
    const bounds=fixtureBounds(plan,item)
    const add=(key:string|undefined,x:number,y:number,z:number,strength:number,ox=.5,oy=.5)=>{
      if(!key)return
      const image=this.add.image(x,y,key).setOrigin(ox,oy).setDepth(z)
      this.fixtureLights.push({image,strength})
      return image
    }
    if(bounds){
      // Floor illumination is clipped to the room or garden and always
      // rendered below walls, props and agents, even at the map edges.
      add(this.fixtureTexture('fixture-floor:'+item.id,()=>fixtureFloor(frame,item,bounds,tile)),
        point.x,point.y,-9490,spec.floorAlpha)
    }
    const haloX=point.x+spec.emitter.x-sprite.displayOriginX
    const haloY=point.y+spec.emitter.y-sprite.displayOriginY
    const halo=add(this.fixtureTexture('fixture-halo:'+frame,()=>fixtureHalo(frame)),haloX,haloY,depth-.1,spec.haloAlpha)
    const core=add(this.fixtureTexture('fixture-core:'+frame,()=>{
      const source=this.textures.get('studio-materials'),f=source.get(frame)
      const scratch=document.createElement('canvas')
      scratch.width=f.cutWidth;scratch.height=f.cutHeight
      const ctx=scratch.getContext('2d',{willReadFrequently:true})!
      ctx.drawImage(source.getSourceImage() as CanvasImageSource,f.cutX,f.cutY,f.cutWidth,f.cutHeight,0,0,f.cutWidth,f.cutHeight)
      return fixtureCore(f.cutWidth,f.cutHeight,ctx.getImageData(0,0,f.cutWidth,f.cutHeight).data)
    }),point.x,point.y,depth+.1,.94,sprite.originX,sprite.originY)
    return [halo,core].filter((image):image is Phaser.GameObjects.Image=>!!image)
  }

  setLabelsVisible(visible: boolean) {
    this.showLabels=visible
    this.labels?.setVisible(visible)
  }

  setSnapshot(agents: readonly AgentSnapshot[], selectedId: string | null) {
    const previous=this.agents
    this.agents = agents
    this.selectedId = selectedId
    if (this.ready) {
      // In particular, an offline agent must not freeze in a former work cel.
      for(const agent of agents)if(agent.id!==this.demo?.agentId&&previous.find(a=>a.id===agent.id)?.status!==agent.status)this.restoreCharacter(agent.id)
      this.statusRenderer?.setSnapshot(agents)
      this.redraw()
    }
  }

  setDoors(states: DoorStates) {
    this.doorStates = states
    if(this.ready) this.applyDoors()
  }

  private applyDoors() {
    for(const [id,{sprite,axis}] of this.doors){
      const frame=doorFrame(this.doorStates[id]??'closed',axis)
      if(sprite.frame.name!==frame) {
        const pivot=frames[frame].pivot
        sprite.setFrame(frame).setOrigin(pivot.x,pivot.y)
      }
    }
  }

  private redraw() {
    const g = this.selection
    const labels = this.labels
    if (!g || !labels) return
    g.clear()
    labels.removeAll(true)
    this.labelSurfaces = []
    for (const room of plan.rooms) {
      const b = room.bounds
      const agent = this.agents.find(a => a.id === room.id)
      const p = project(b.x + b.width / 2, b.y + b.height - 1.25, tile)
      if (room.id === this.selectedId) {
        g.fillStyle(0xe7a34d, 0.23).fillPoints(vertices(b), true)
        g.lineStyle(4, 0xffcd82, 1).strokePoints(vertices(b), true)
      }
      const character=this.characters.get(room.id)
      if(character) character.setAlpha(agent?.status === 'offline' && this.demo?.agentId!==room.id ? .66 : 1)
      const name = roomName(room,this.agents)
      const color=agent?statusColors[agent.status]:0xaabbd0
      const label = this.add.text(p.x,p.y,name,{
        fontFamily:'Arial, sans-serif',fontSize:'17px',color:'#e8edf4',
        backgroundColor:'#101d30',padding:{left:13,right:5,top:3,bottom:3},
        align:'center',
      }).setOrigin(.5)
      const dot=this.add.graphics().fillStyle(color,1).fillCircle(p.x-label.width/2+6,p.y,3.5)
      labels.add([label,dot])
      this.labelSurfaces.unshift({kind:'room',roomId:room.id,contains:p=>label.getBounds().contains(p.x,p.y)})
    }
    for (const garden of plan.gardens) {
      const p = project(garden.x + garden.width / 2, garden.y + garden.height / 2, tile)
      labels.add(this.add.text(p.x, p.y, garden.id === 'zen-garden' ? 'Zen Garden' : 'Green Garden', {
        fontSize: '19px', color: '#d1e3d6', backgroundColor:'#19372f', padding:{x:5,y:3},
      }).setOrigin(.5))
    }
    labels.setVisible(this.showLabels)
  }

  setMotionEnabled(enabled: boolean) {
    this.motionEnabled=enabled
    this.statusRenderer?.setMotion(enabled)
    if(!enabled&&this.ready) {
      this.setDemo(null)
      for(const id of this.characters.keys())this.restoreCharacter(id)
    }
  }

  setSignalsVisible(visible:boolean){this.showSignals=visible;this.statusRenderer?.setShown(visible)}

  setSceneVisible(visible: boolean) { this.sceneVisible=visible }

  setDemo(demo: DemoPlan | null) {
    if(this.demo&&this.ready)this.restoreCharacter(this.demo.agentId)
    this.demo=demo
    this.demoElapsed=0
    this.phase=null
    if(demo&&this.ready)this.characters.get(demo.agentId)?.setAlpha(1)
  }

  private restoreCharacter(id: string) {
    const home=this.characterHomes.get(id),sprite=this.characters.get(id)
    if(!home||!sprite)return
    const p=project(home.x,home.y,tile)
    this.registerLight(sprite,'studio-materials','office',home.frame)
    sprite.setOrigin(.5,46/48)
      .setPosition(p.x,p.y).setDepth(placementDepth(home))
      .setAlpha(this.agents.find(a=>a.id===id)?.status === 'offline' ? .66 : 1)
    const surface=this.characterSurfaces.get(id)
    if(surface)surface.depth=placementDepth(home)
    this.surfaces.sort((a,b)=>b.depth-a.depth||(a.order??0)-(b.order??0))
  }

  private characterFrame(sprite: Phaser.GameObjects.Image, base:string,direction:Direction,mode:Motion,index:number,group:LightingGroup='office') {
    const key=motionFrame(base,direction,mode,index)
    const lit=this.litSprites.get(sprite)
    if(lit?.atlas!=='cozy-motion'||lit.group!==group||sprite.frame.name!==key){
      this.registerLight(sprite,'cozy-motion',group,key)
      sprite.setOrigin(.5,46/48)
    }
  }

  update(_time: number, delta: number) {
    if(!this.ready||!this.motionEnabled||!this.sceneVisible)return
    // A resumed background tab does not teleport the walking agent.
    const dt=Math.min(100,Math.max(0,delta))
    this.elapsed+=dt
    this.weatherRenderer?.update(dt)
    this.statusRenderer?.update(dt)
    let i=0
    for(const [id,sprite] of this.characters) {
      if(this.demo?.agentId===id)continue
      const agent=this.agents.find(a=>a.id===id)
      const home=this.characterHomes.get(id)
      if(!home||!agent||agent.status==='offline')continue
      const working=agent.status==='working'
      this.characterFrame(sprite,baseFromFrame(home.frame),working?'ne':'se',working?'work':'idle',
        working?workFrameIndex(this.elapsed,i*97):idleFrameIndex(this.elapsed,i*173))
      i++
    }
    if(!this.demo)return
    const demo=this.demo
    if(!routeStillOpen(demo,this.doorStates)){
      this.setDemo(null);this.onDemoPhase('blocked');return
    }
    this.demoElapsed+=dt
    const pose=demoPose(demo,this.demoElapsed)
    const sprite=this.characters.get(demo.agentId),home=this.characterHomes.get(demo.agentId)
    if(!sprite||!home){this.setDemo(null);this.onDemoPhase('blocked');return}
    if(pose.phase==='complete'){this.setDemo(null);this.onDemoPhase('complete');return}
    const p=project(pose.x,pose.y,tile)
    const depth=placementDepth({...home,x:pose.x,y:pose.y})
    // Keep world-space interpolation continuous; Phaser handles pixel snapping
    // at integer camera zoom. Pre-rounding causes unequal diagonal steps.
    sprite.setPosition(p.x,p.y).setDepth(depth).setAlpha(1)
    this.characterFrame(sprite,demo.base,pose.direction,pose.mode,pose.frame,characterLightAt(plan,pose))
    const surface=this.characterSurfaces.get(demo.agentId)
    if(surface)surface.depth=depth
    this.surfaces.sort((a,b)=>b.depth-a.depth||(a.order??0)-(b.order??0))
    if(pose.phase!==this.phase){this.phase=pose.phase;this.onDemoPhase(pose.phase)}
  }

  private applyView(view: CameraView) {
    this.view = view
    this.cameras.main.setZoom(view.zoom).centerOn(view.center.x, view.center.y)
    this.onCamera(view)
  }

  resetView() {
    if (!this.ready) return
    const { width, height } = this.cameras.main
    this.applyView(fitCamera({ width, height }, world))
  }

  private resizeView() {
    if (!this.ready) return
    const { width, height } = this.cameras.main
    if (width <= 0 || height <= 0) return
    this.applyView(this.view ? resizeCamera(this.view, { width, height }, world) :
      fitCamera({ width, height }, world))
  }

  zoomBy(factor: number, from?: Point, to?: Point) {
    if (!this.ready || !this.view) return
    this.applyView(transformCamera(this.view, world, factor, from, to))
  }

  pan(dx: number, dy: number) {
    if (!this.ready || !this.view) return
    this.applyView(panCamera(this.view, world, dx, dy))
  }

  private actionAt(p: Point) {
    if (!this.ready || !this.view) return null
    const point=screenToWorld(this.view,p)
    if(this.showLabels) {
      const label=this.labelSurfaces.find(s=>s.contains(point))
      if(label?.roomId) return {type:'room',roomId:label.roomId} as const
    }
    return pickRoomAction(plan,point,this.surfaces)
  }

  doorAt(p: Point) {
    const action=this.actionAt(p)
    return action?.type==='door'?action.roomId:null
  }

  selectPoint(p: Point) {
    const action=this.actionAt(p)
    if(action?.type==='door') this.onDoor(action.roomId)
    else if(action?.type==='room') this.onSelect(action.roomId)
  }
}
