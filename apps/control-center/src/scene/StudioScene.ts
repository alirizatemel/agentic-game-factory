import Phaser from 'phaser'
import materialAtlas from '../../../../assets/factory/art/studio-materials.phaser.json'
import materialUrl from '../../../../assets/factory/art/studio-materials.png?url'
import { studioGeometry as plan, tiledMap, tileTextureUrl } from './factoryMap'
import type { AgentSnapshot, AgentStatus } from '../domain/snapshot'
import { contains, corners, extent, fitZoom, project, unproject } from './isometric'
import type { Bounds, Point } from './isometric'

const tile = plan.tile
const vertices = (b: Bounds) => corners(b, tile).map(p => new Phaser.Math.Vector2(p.x, p.y))
const world = extent(plan.width, plan.height, tile)
const statusColors: Record<AgentStatus, number> = {
  idle: 0x70b7f4, working: 0xffcd82, awaiting_review: 0xb9a1ff,
  failed: 0xff737d, offline: 0x647d97, paused: 0xaabbd0, budget_blocked: 0xff737d,
}

export class StudioScene extends Phaser.Scene {
  private selection?: Phaser.GameObjects.Graphics
  private labels?: Phaser.GameObjects.Container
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
    this.load.tilemapTiledJSON('factory-map', tiledMap)
    this.load.image('factory-diagnostic', tileTextureUrl)
    this.load.atlas('studio-materials', materialUrl, materialAtlas)
  }

  create() {
    // Candidate sprites are preloaded for compatibility testing only; the
    // diagnostic map remains the visual source until the composition step.
    if (!this.textures.exists('studio-materials') ||
        this.textures.get('studio-materials').getFrameNames().length !== Object.keys(materialAtlas.frames).length) {
      console.warn('Candidate material atlas failed to load completely')
    }
    // Phaser's isometric tile images start at their bounding-box left edge.
    // Offset by half a tile so the top vertex matches our projection origin.
    const map = this.make.tilemap({ key: 'factory-map' })
    const tiles = map.addTilesetImage('factory-diagnostic', 'factory-diagnostic')
    const ground = tiles && map.createLayer('floor', tiles, -tile.width / 2, 0)
    if (!ground) { this.onError(); return }
    ground.setDepth(-1)
    const floor = this.add.graphics()
    for (const room of plan.rooms) {
      floor.lineStyle(3, 0x7890a6, 1).strokePoints(vertices(room.bounds), true)
      const [x, y] = room.door.inside
      const edge = room.door.edge
      this.drawEdge(floor, edge, edge === 'east' ? x + 1 : x, y + 0.15, y + 0.85, 0xe7a34d, 6)
      const w = room.window
      const b = room.bounds
      const fixed = w.edge === 'north' ? b.y : w.edge === 'south' ? b.y + b.height : w.edge === 'west' ? b.x : b.x + b.width
      this.drawEdge(floor, w.edge, fixed, w.start + .15, w.end + .85, 0x70b7f4, 4)
    }
    this.selection = this.add.graphics().setDepth(1)
    this.labels = this.add.container().setDepth(2)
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
    })
    this.onReady()
  }

  private drawEdge(g: Phaser.GameObjects.Graphics, edge: string, fixed: number, start: number, end: number, color: number, width: number) {
    const vertical = edge === 'east' || edge === 'west'
    const a = vertical ? project(fixed, start, tile) : project(start, fixed, tile)
    const b = vertical ? project(fixed, end, tile) : project(end, fixed, tile)
    g.lineStyle(width, color, 1).lineBetween(a.x, a.y, b.x, b.y)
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
      const p = project(b.x + b.width / 2, b.y + b.height / 2, tile)
      if (room.id === this.selectedId) {
        g.fillStyle(0xe7a34d, 0.18).fillPoints(vertices(b), true)
        g.lineStyle(5, 0xffcd82, 1).strokePoints(vertices(b), true)
      }
      const name = agent?.name ?? (room.id === 'review' ? 'Director Review' : room.id === 'server' ? 'Infrastructure' : room.id)
      const label = this.add.text(p.x, p.y + 4, name, {
        fontFamily: 'Arial, sans-serif', fontSize: '20px', color: '#e8edf4',
        align: 'center', wordWrap: { width: 145 },
      }).setOrigin(0.5)
      labels.add(label)
      if (agent) g.fillStyle(statusColors[agent.status], 1).fillCircle(p.x, p.y - 24, 7)
    }
    for (const garden of plan.gardens) {
      const p = project(garden.x + garden.width / 2, garden.y + garden.height / 2, tile)
      labels.add(this.add.text(p.x, p.y, garden.id === 'zen-garden' ? 'Zen Garden' : 'Green Garden', {
        fontSize: '24px', color: '#a8c9b8',
      }).setOrigin(.5))
    }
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
