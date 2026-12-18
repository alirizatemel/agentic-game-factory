import type { Bounds, TileSize } from './isometric'

type Edge = 'north' | 'south' | 'east' | 'west'
type Cell = [number, number]
type Property = { name: string; value: unknown }
interface MapObject extends Bounds { name: string; type: string; properties?: Property[] }
interface MapLayer { name: string; type: string; objects?: MapObject[]; data?: number[] }
export interface TiledMap { width: number; height: number; tilewidth: number; tileheight: number; orientation: string; layers: MapLayer[] }
export interface StudioRoom {
  id: string
  kind: string
  bounds: Bounds
  door: { id: string; edge: Edge; inside: Cell; outside: Cell }
  window: { edge: Edge; start: number; end: number }
  walkAnchor: Cell
  deskAnchor: Cell
}
export interface StudioGeometry {
  width: number
  height: number
  tile: TileSize
  rooms: StudioRoom[]
  gardens: (Bounds & { id: string })[]
  corridors: Bounds[]
  walkability: readonly number[]
}
function layer(map: TiledMap, name: string, type: string): MapLayer {
  const found = map.layers.find(l => l.name === name && l.type === type)
  if (!found) throw Error('Missing Tiled layer: ' + name)
  return found
}
function value(o: MapObject, key: string): unknown {
  return o.properties?.find(p => p.name === key)?.value
}
function integer(o: MapObject, key: string): number {
  const v = value(o, key)
  if (typeof v !== 'number' || !Number.isInteger(v)) throw Error('Invalid cell property: ' + o.name + '/' + key)
  return v
}
function edge(o: MapObject): Edge {
  const e = value(o, 'edge')
  if (e !== 'north' && e !== 'south' && e !== 'east' && e !== 'west') throw Error('Invalid edge: ' + o.name)
  return e
}
export function decodeGeometry(map: TiledMap): StudioGeometry {
  if (map.orientation !== 'isometric' || map.tilewidth !== 64 || map.tileheight !== 32) throw Error('Unsupported map projection')
  const unit = map.tileheight
  const bounds = (o: MapObject): Bounds => ({ x: o.x / unit, y: o.y / unit, width: o.width / unit, height: o.height / unit })
  const objects = (name: string) => layer(map, name, 'objectgroup').objects ?? []
  const doors = objects('doors'), windows = objects('windows'), anchors = objects('anchors')
  function related(list: MapObject[], id: string, kind?: string) {
    const matches = list.filter(o => value(o, 'roomId') === id && (!kind || o.type === kind))
    if (matches.length !== 1) throw Error('Missing or duplicated room object: ' + id + '/' + kind)
    return matches[0]
  }
  function anchor(id: string, kind: string): Cell {
    const o = related(anchors, id, kind)
    return [Math.floor(o.x / unit), Math.floor(o.y / unit)]
  }
  const rooms = objects('rooms').map((o): StudioRoom => {
    const d = related(doors, o.name), w = related(windows, o.name)
    return { id: o.name, kind: o.type, bounds: bounds(o),
      door: { id: d.name, edge: edge(d), inside: [integer(d, 'insideX'), integer(d, 'insideY')],
        outside: [integer(d, 'outsideX'), integer(d, 'outsideY')] },
      window: { edge: edge(w), start: integer(w, 'start'), end: integer(w, 'end') },
      walkAnchor: anchor(o.name, 'walk'), deskAnchor: anchor(o.name, 'desk') }
  })
  const walkability = layer(map, 'walkability', 'tilelayer').data
  if (!walkability || walkability.length !== map.width * map.height) throw Error('Invalid walkability layer')
  return { width: map.width, height: map.height, tile: { width: map.tilewidth, height: map.tileheight },
    rooms, gardens: objects('gardens').map(o => ({ ...bounds(o), id: o.name })),
    corridors: objects('corridors').map(bounds), walkability }
}
