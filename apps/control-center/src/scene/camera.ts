import { fitZoom } from './isometric.ts'
import type { Bounds, Point } from './isometric.ts'

export interface ViewSize { width: number; height: number }
export interface CameraView { size: ViewSize; center: Point; zoom: number; minZoom: number }
export const MAX_ZOOM = 2
export const ZOOM_STEP = 1.25
const MARGIN = 16
const clamp = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, v))
const middle = (size: ViewSize): Point => ({ x: size.width / 2, y: size.height / 2 })
const worldCenter = (world: Bounds): Point => ({ x: world.x + world.width / 2, y: world.y + world.height / 2 })

export function fitCamera(size: ViewSize, world: Bounds): CameraView {
  const zoom = fitZoom(size.width, size.height, world)
  return { size, center: worldCenter(world), zoom, minZoom: zoom }
}

function bounded(view: CameraView, world: Bounds): CameraView {
  const zoom = clamp(view.zoom, view.minZoom, MAX_ZOOM)
  if (zoom <= view.minZoom + 1e-9) return { ...view, zoom: view.minZoom, center: worldCenter(world) }
  // Keep a small screen-space margin, but never permit the whole studio to
  // disappear. Center axes that are smaller than the available viewport.
  const axis = (value: number, start: number, length: number, screen: number) => {
    const half = screen / (2 * zoom)
    const lo = start + half - MARGIN / zoom
    const hi = start + length - half + MARGIN / zoom
    return lo > hi ? start + length / 2 : clamp(value, lo, hi)
  }
  return { ...view, zoom, center: {
    x: axis(view.center.x, world.x, world.width, view.size.width),
    y: axis(view.center.y, world.y, world.height, view.size.height),
  } }
}

export function resizeCamera(view: CameraView, size: ViewSize, world: Bounds): CameraView {
  const fitted = fitCamera(size, world)
  if (view.zoom <= view.minZoom + 1e-9) return fitted
  return bounded({ ...view, size, minZoom: fitted.minZoom }, world)
}

export function screenToWorld(view: CameraView, p: Point): Point {
  const mid = middle(view.size)
  return { x: view.center.x + (p.x - mid.x) / view.zoom,
    y: view.center.y + (p.y - mid.y) / view.zoom }
}

// A world point under the old screen anchor follows the new screen anchor
// unless the fit limit or an edge of the bounded map is reached.
export function transformCamera(view: CameraView, world: Bounds, factor: number,
  from: Point = middle(view.size), to: Point = from): CameraView {
  if (!Number.isFinite(factor) || factor <= 0) return view
  const anchor = screenToWorld(view, from)
  const zoom = clamp(view.zoom * factor, view.minZoom, MAX_ZOOM)
  const mid = middle(view.size)
  return bounded({ ...view, zoom, center: {
    x: anchor.x - (to.x - mid.x) / zoom,
    y: anchor.y - (to.y - mid.y) / zoom,
  } }, world)
}

export function panCamera(view: CameraView, world: Bounds, dx: number, dy: number): CameraView {
  return transformCamera(view, world, 1, middle(view.size),
    { x: view.size.width / 2 - dx, y: view.size.height / 2 - dy })
}

export function wheelZoomFactor(delta: number, deltaMode: number, height: number): number {
  const pixels = delta * (deltaMode === 1 ? 16 : deltaMode === 2 ? height : 1)
  return Math.exp(-clamp(pixels, -240, 240) * 0.0025)
}
