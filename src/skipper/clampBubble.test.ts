import { describe, expect, it } from 'vitest'
import { clampBubble } from './clampBubble'

const box = { w: 280, h: 100 }
const view = { w: 1000, h: 700 }
const PAD = 12

describe('clampBubble', () => {
  it('leaves a point well inside the view alone', () => {
    const r = clampBubble({ x: 400, y: 300, behind: false }, box, view, PAD)
    expect(r).toEqual({ x: 400, y: 300, clamped: false, side: null })
  })

  it('pins a box off the left edge to the padding', () => {
    const r = clampBubble({ x: -200, y: 300, behind: false }, box, view, PAD)
    expect(r).toMatchObject({ x: PAD, y: 300, clamped: true, side: 'left' })
  })

  it('pins a box off the right edge so its far side clears the padding', () => {
    const r = clampBubble({ x: 1200, y: 300, behind: false }, box, view, PAD)
    expect(r).toMatchObject({ x: 1000 - PAD - 280, clamped: true, side: 'right' })
  })

  it('mirrors a point behind the camera to the opposite edge', () => {
    // Projected left of centre: he is really somewhere to the right.
    const left = clampBubble({ x: 100, y: 300, behind: true }, box, view, PAD)
    expect(left).toMatchObject({ x: 1000 - PAD - 280, clamped: true, side: 'right' })
    const right = clampBubble({ x: 700, y: 300, behind: true }, box, view, PAD)
    expect(right).toMatchObject({ x: PAD, clamped: true, side: 'left' })
  })

  it('pins a box above the top to the padding, with no side', () => {
    const r = clampBubble({ x: 400, y: -50, behind: false }, box, view, PAD)
    expect(r).toEqual({ x: 400, y: PAD, clamped: true, side: null })
  })

  it('pins a box below the bottom so it clears the padding', () => {
    const r = clampBubble({ x: 400, y: 900, behind: false }, box, view, PAD)
    expect(r).toMatchObject({ y: 700 - PAD - 100, clamped: true })
  })

  it('re-clamps when the view shrinks', () => {
    const p = { x: 600, y: 300, behind: false }
    expect(clampBubble(p, box, view, PAD).clamped).toBe(false)
    const narrow = clampBubble(p, box, { w: 390, h: 700 }, PAD)
    expect(narrow).toMatchObject({ x: 390 - PAD - 280, clamped: true, side: 'right' })
  })

  it('pins a box wider than the view to the padding', () => {
    const r = clampBubble({ x: 30, y: 300, behind: false }, { w: 400, h: 100 }, { w: 320, h: 700 }, PAD)
    expect(r.x).toBe(PAD)
    expect(r.clamped).toBe(true)
  })
})
