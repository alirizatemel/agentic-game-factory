import type { Point } from './isometric.ts'

export interface CameraGestureTransform { factor: number; from: Point; to: Point }
const midpoint = (a: Point, b: Point): Point => ({ x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 })
const distance = (a: Point, b: Point) => Math.hypot(a.x - b.x, a.y - b.y)

// Pointer capture and coordinates are supplied by the viewport. Keep the
// gesture state independent of Phaser so click suppression is testable.
export class CameraGesture {
  private points = new Map<number, Point>()
  private start?: Point
  private moved = false
  private multi = false
  get active() { return this.points.size > 0 }
  has(id: number) { return this.points.has(id) }

  begin(id: number, p: Point) {
    if (!this.active) {
      this.start = p
      this.moved = false
      this.multi = false
    }
    this.points.set(id, p)
    if (this.points.size > 1) this.multi = true
  }

  move(id: number, p: Point): CameraGestureTransform | undefined {
    const previous = this.points.get(id)
    if (!previous) return
    const old = [...this.points.values()]
    this.points.set(id, p)
    if (old.length > 1) {
      const next = [...this.points.values()]
      const d = distance(old[0], old[1])
      const factor = d >= 2 ? distance(next[0], next[1]) / d : 1
      return { factor: Math.max(.01, factor), from: midpoint(old[0], old[1]), to: midpoint(next[0], next[1]) }
    }
    if (this.moved || this.multi) return { factor: 1, from: previous, to: p }
    if (this.start && distance(this.start, p) > 5) {
      this.moved = true
      return { factor: 1, from: this.start, to: p }
    }
  }

  end(id: number, p: Point): Point | undefined {
    if (!this.points.has(id)) return
    const click = !this.moved && !this.multi && this.start && distance(this.start, p) <= 5
    this.points.delete(id)
    if (this.active) return
    this.start = undefined
    return click ? p : undefined
  }

  cancel(id: number) {
    if (!this.points.has(id)) return
    this.multi = true
    this.points.delete(id)
    if (!this.active) this.start = undefined
  }

  reset() { this.points.clear(); this.start = undefined; this.moved = false; this.multi = false }
}
