export interface Point { x: number; y: number }
export interface Bounds { x: number; y: number; width: number; height: number }
export interface TileSize { width: number; height: number }

export function project(x: number, y: number, tile: TileSize): Point {
  return { x: (x - y) * tile.width / 2, y: (x + y) * tile.height / 2 }
}

export function unproject(x: number, y: number, tile: TileSize): Point {
  return { x: x / tile.width + y / tile.height, y: y / tile.height - x / tile.width }
}

export function corners(b: Bounds, tile: TileSize): Point[] {
  return [project(b.x, b.y, tile), project(b.x + b.width, b.y, tile),
    project(b.x + b.width, b.y + b.height, tile), project(b.x, b.y + b.height, tile)]
}

export function contains(b: Bounds, p: Point): boolean {
  return p.x >= b.x && p.x < b.x + b.width && p.y >= b.y && p.y < b.y + b.height
}

export function extent(width: number, height: number, tile: TileSize): Bounds {
  return { x: -height * tile.width / 2, y: 0, width: (width + height) * tile.width / 2,
    height: (width + height) * tile.height / 2 }
}

export function fitZoom(viewWidth: number, viewHeight: number, bounds: Bounds): number {
  return Math.max(0.05, Math.min(1, (viewWidth - 32) / bounds.width, (viewHeight - 32) / bounds.height))
}
