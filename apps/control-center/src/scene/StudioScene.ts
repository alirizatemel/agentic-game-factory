import Phaser from 'phaser'
import materialAtlas from '../../../../assets/factory/art/studio-materials.phaser.json'
import materialUrl from '../../../../assets/factory/art/studio-materials.png?url'
import { studioGeometry as plan } from './factoryMap'
import { buildComposition, placementDepth } from './studioComposition'
import type { Placement } from './studioComposition'
import type { AgentSnapshot, AgentStatus } from '../domain/snapshot'
import { contains, corners, extent, fitZoom, project, unproject } from './isometric'
import type { Bounds, Point } from './isometric'

const tile = plan.tile
const vertices = (b: Bounds) => corners(b, tile).map(p => new Phaser.Math.Vector2(p.x, p.y))
const groundExtent = extent(plan.width, plan.height, tile)
// Native 64px walls plus platform thickness and projected swing headroom.
const world = { x: groundExtent.x - 16, y: groundExtent.y - 72,
  width: groundExtent.width + 32, height: groundExtent.height + 88 }
const composition = buildComposition(plan)
const frames = materialAtlas.frames as Record<string, {pivot:{x:number;y:number}}>
const statusColors: Record<AgentStatus, number> = {
  idle: 0x70b7f4, working: 0xffcd82, awaiting_review: 0xb9a1ff,
  failed: 0xff737d, offline: 0x647d97, paused: 0xaabbd0, budget_blocked: 0xff737d,
}

export class StudioScene extends Phaser.Scene {
  private selection?: Phaser.GameObjects.Graphics
  private labels?: Phaser.GameObjects.Container
  private showLabels = true
  private characters = new Map<string, Phaser.GameObjects.Image>()
  private agents: readonly AgentSnapshot[] = []
  private selectedId: string | null = null
  private baseZoom = 1
  private start?: Point
  private last?: Point
  private dragged = false
  private ready = false

  constructor(private readonly onSelect: (id: string) => void, private readonly onReady: () => void, private readonly onError: () => void) {
    super('studio')
  }

  preload() {
    this.load.atlas('studio-materials', materialUrl, materialAtlas)
  }

  create() {
    if (!this.textures.exists('studio-materials') ||
        this.textures.get('studio-materials').getFrameNames().length !== Object.keys(materialAtlas.frames).length) {
      this.onError(); return
    }
    // A subtle foundation under the exact footprints, drawn below the
    // native atlas floor. No tile/door/room coordinates are changed.
    const foundation = this.add.graphics().setDepth(-20000)
    for (const bounds of [...plan.rooms.map(r=>r.bounds), ...plan.corridors, ...plan.gardens]) {
      const points = vertices(bounds)
      foundation.fillStyle(0x172234).fillPoints(points.map(p=>new Phaser.Math.Vector2(p.x,p.y+8)),true)
      for (const i of [1,2]) {
        const a=points[i], b=points[i+1]
        foundation.fillStyle(i===1?0x29384b:0x202d40).fillPoints([a,b,
          new Phaser.Math.Vector2(b.x,b.y+8),new Phaser.Math.Vector2(a.x,a.y+8)],true)
      }
    }
    for (const item of composition) {
      const point = project(item.x,item.y,tile)
      if(item.kind==='cutaway') { this.cutaway(item); continue }
      const pivot=frames[item.frame]?.pivot
      if(!pivot) { this.onError(); return }
      const sprite=this.add.image(point.x,point.y,'studio-materials',item.frame)
        .setOrigin(pivot.x,pivot.y).setDepth(placementDepth(item))
      if(item.kind==='character' && item.roomId) this.characters.set(item.roomId,sprite)
    }
    this.selection = this.add.graphics().setDepth(-9000)
    this.labels = this.add.container().setDepth(100000)
    this.ready = true
    this.redraw()
    this.resetView()
    this.scale.on('resize', this.resetView, this)
    this.input.on('pointerdown', (p: Phaser.Input.Pointer) => {
      this.start = this.last = { x: p.x, y: p.y }
      this.dragged = false
    })
    this.input.on('pointermove', (p: Phaser.Input.Pointer) => {
      if (!p.isDown || !this.start || !this.last) return
      if (Math.hypot(p.x - this.start.x, p.y - this.start.y) > 5) this.dragged = true
      if (this.dragged) this.pan(this.last.x - p.x, this.last.y - p.y)
      this.last = { x: p.x, y: p.y }
    })
    this.input.on('pointerup', (p: Phaser.Input.Pointer) => {
      if (this.start && !this.dragged) {
        const point = this.cameras.main.getWorldPoint(p.x, p.y)
        const logical = unproject(point.x, point.y, tile)
        const room = plan.rooms.find(r => r.kind === 'agent' && contains(r.bounds, logical))
        if (room && this.agents.some(a => a.id === room.id)) this.onSelect(room.id)
      }
      this.start = this.last = undefined
    })
    this.input.on('pointerupoutside', () => { this.start = this.last = undefined })
    this.events.once('shutdown', () => {
      this.ready = false
      this.scale.off('resize', this.resetView, this)
      this.selection = undefined
      this.labels = undefined
      this.characters.clear()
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
    g.fillStyle(0x26394e).fillPoints([pt(a),pt(b),pt(b,0,-12),pt(a,0,-12)],true)
    g.fillStyle(0x53677b).fillPoints([pt(a,0,-12),pt(b,0,-12),pt(b,axis?3:-3,-14),pt(a,axis?3:-3,-14)],true)
    g.lineStyle(1,0x162439).lineBetween(a.x,a.y,b.x,b.y)
  }

  setLabelsVisible(visible: boolean) {
    this.showLabels=visible
    this.labels?.setVisible(visible)
  }

  setSnapshot(agents: readonly AgentSnapshot[], selectedId: string | null) {
    this.agents = agents
    this.selectedId = selectedId
    if (this.ready) this.redraw()
  }

  private redraw() {
    const g = this.selection
    const labels = this.labels
    if (!g || !labels) return
    g.clear()
    labels.removeAll(true)
    for (const room of plan.rooms) {
      const b = room.bounds
      const agent = this.agents.find(a => a.id === room.id)
      const p = project(b.x + b.width / 2, b.y + b.height - 1.25, tile)
      if (room.id === this.selectedId) {
        g.fillStyle(0xe7a34d, 0.23).fillPoints(vertices(b), true)
        g.lineStyle(4, 0xffcd82, 1).strokePoints(vertices(b), true)
      }
      const character=this.characters.get(room.id)
      if(character) character.setAlpha(agent?.status === 'offline' ? .66 : 1)
      const name = agent?.name ?? (room.id === 'review' ? 'Director Review' : room.id === 'server' ? 'Infrastructure' : room.id)
      const color=agent?statusColors[agent.status]:0xaabbd0
      const label = this.add.text(p.x,p.y,name,{
        fontFamily:'Arial, sans-serif',fontSize:'17px',color:'#e8edf4',
        backgroundColor:'#101d30',padding:{left:13,right:5,top:3,bottom:3},
        align:'center',
      }).setOrigin(.5)
      const dot=this.add.graphics().fillStyle(color,1).fillCircle(p.x-label.width/2+6,p.y,3.5)
      labels.add([label,dot])
    }
    for (const garden of plan.gardens) {
      const p = project(garden.x + garden.width / 2, garden.y + garden.height / 2, tile)
      labels.add(this.add.text(p.x, p.y, garden.id === 'zen-garden' ? 'Zen Garden' : 'Green Garden', {
        fontSize: '19px', color: '#d1e3d6', backgroundColor:'#19372f', padding:{x:5,y:3},
      }).setOrigin(.5))
    }
    labels.setVisible(this.showLabels)
  }

  resetView() {
    if (!this.ready) return
    const cam = this.cameras.main
    this.baseZoom = fitZoom(cam.width, cam.height, world)
    cam.setZoom(this.baseZoom).centerOn(world.x + world.width / 2, world.y + world.height / 2)
  }

  zoomBy(factor: number) {
    if (!this.ready) return
    const cam = this.cameras.main
    const z = Math.max(this.baseZoom, Math.min(2, cam.zoom * factor))
    const center = { x: cam.scrollX + cam.width / 2, y: cam.scrollY + cam.height / 2 }
    cam.setZoom(z).centerOn(center.x, center.y)
    this.pan(0, 0)
  }

  pan(dx: number, dy: number) {
    if (!this.ready) return
    const cam = this.cameras.main
    const center = { x: cam.scrollX + cam.width / 2, y: cam.scrollY + cam.height / 2 }
    const halfW = cam.width / (2 * cam.zoom)
    const halfH = cam.height / (2 * cam.zoom)
    const clamp = (v: number, min: number, max: number) => min > max ? (min + max) / 2 : Math.max(min, Math.min(max, v))
    cam.centerOn(
      clamp(center.x + dx / cam.zoom, world.x - 16 + halfW, world.x + world.width + 16 - halfW),
      clamp(center.y + dy / cam.zoom, world.y - 16 + halfH, world.y + world.height + 16 - halfH),
    )
  }
}
