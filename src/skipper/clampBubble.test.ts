import { describe, expect, it } from 'vitest'
import { clampBubble, projectClamped } from './clampBubble'

const box = { w: 280, h: 100 }
const view = { w: 1000, h: 700 }
const PAD = 12

describe('clampBubble', () => {
  it('leaves a point well inside the view alone', () => {
    const r = clampBubble({ x: 400, y: 300 }, box, view, PAD)
    expect(r).toEqual({ x: 400, y: 300, clamped: false, side: null })
  })

  it('pins a box off the left edge to the padding', () => {
    const r = clampBubble({ x: -200, y: 300 }, box, view, PAD)
    expect(r).toMatchObject({ x: PAD, y: 300, clamped: true, side: 'left' })
  })

  it('pins a box off the right edge so its far side clears the padding', () => {
    const r = clampBubble({ x: 1200, y: 300 }, box, view, PAD)
    expect(r).toMatchObject({ x: 1000 - PAD - 280, clamped: true, side: 'right' })
  })

  it('pins a box above the top to the padding, with no side', () => {
    const r = clampBubble({ x: 400, y: -50 }, box, view, PAD)
    expect(r).toEqual({ x: 400, y: PAD, clamped: true, side: null })
  })

  it('pins a box below the bottom so it clears the padding', () => {
    const r = clampBubble({ x: 400, y: 900 }, box, view, PAD)
    expect(r).toMatchObject({ y: 700 - PAD - 100, clamped: true })
  })

  it('re-clamps when the view shrinks', () => {
    const p = { x: 600, y: 300 }
    expect(clampBubble(p, box, view, PAD).clamped).toBe(false)
    const narrow = clampBubble(p, box, { w: 390, h: 700 }, PAD)
    expect(narrow).toMatchObject({ x: 390 - PAD - 280, clamped: true, side: 'right' })
  })

  it('pins a box wider than the view to the padding', () => {
    const r = clampBubble({ x: 30, y: 300 }, { w: 400, h: 100 }, { w: 320, h: 700 }, PAD)
    expect(r.x).toBe(PAD)
    expect(r.clamped).toBe(true)
  })
})

describe('projectClamped', () => {
  const tanV = Math.tan((50 * Math.PI) / 360)
  const project = (x: number, y: number, z: number) => projectClamped({ x, y, z }, tanV, 16 / 9)

  it('is the ordinary projection inside the frame', () => {
    const r = project(1, 1, -10)
    expect(r.x).toBeCloseTo(1 / (10 * tanV * (16 / 9)))
    expect(r.y).toBeCloseTo(1 / (10 * tanV))
    expect(r.off).toBeNull()
  })

  it('brings a point abeam or behind to its own side at a steady height', () => {
    for (const z of [-0.1, 0, 0.1, 5]) {
      const left = project(-7, 1.7, z)
      expect(left).toMatchObject({ off: 'left' })
      expect(left.x).toBeCloseTo(-1)
      expect(left.y).toBeCloseTo(project(-7, 1.7, 0).y)
      expect(project(7, 1.7, z)).toMatchObject({ off: 'right' })
    }
  })

  it('does not jump as the point leaves the frame', () => {
    const edge = 7 / (tanV * (16 / 9))
    const inside = project(-7, 1.7, -edge - 0.01)
    const outside = project(-7, 1.7, -edge + 0.01)
    expect(Math.abs(inside.x - outside.x)).toBeLessThan(0.01)
    expect(Math.abs(inside.y - outside.y)).toBeLessThan(0.01)
  })
})
