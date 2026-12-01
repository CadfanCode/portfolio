/** Where the bubble ended up, and whether the viewport had to move it. */
export type ClampedBubble = {
  x: number
  y: number
  /** True when the box was moved at all, which is when its tail no longer points at him. */
  clamped: boolean
  /** The edge it was pushed against horizontally, if any. */
  side: 'left' | 'right' | null
}

/**
 * Where a camera-space point lands on screen, in ndc, with a point outside the view to
 * the side brought to the edge the visitor would turn toward to find it. A plain
 * projection blows up as the point comes abeam and mirrors once it is behind; holding
 * its depth to at least that of the frame's own side edge does neither, and is continuous
 * as he leaves the frame. `off` is the side he is out of view on, or null.
 */
export function projectClamped(
  p: { x: number; y: number; z: number },
  tanV: number,
  aspect: number,
): { x: number; y: number; off: 'left' | 'right' | null } {
  const edge = Math.abs(p.x) / (tanV * aspect)
  const off = -p.z >= edge ? null : p.x < 0 ? 'left' : 'right'
  const depth = Math.max(-p.z, edge, 1e-3)
  return { x: p.x / (depth * tanV * aspect), y: p.y / (depth * tanV), off }
}

/**
 * Keeps a screen-space box inside the viewport. `p` is the box's wanted top-left corner.
 *
 * A box wider than `view - 2 * pad` pins to `pad` and overflows on the right,
 * because losing the end of a sentence is better than losing the start.
 */
export function clampBubble(
  p: { x: number; y: number },
  box: { w: number; h: number },
  view: { w: number; h: number },
  pad: number,
): ClampedBubble {
  const maxX = Math.max(pad, view.w - pad - box.w)
  const maxY = Math.max(pad, view.h - pad - box.h)

  let x = p.x
  let side: ClampedBubble['side'] = null
  if (x < pad) {
    x = pad
    side = 'left'
  } else if (x > maxX) {
    x = maxX
    side = 'right'
  }

  const y = Math.min(Math.max(p.y, pad), maxY)
  return { x, y, clamped: side !== null || y !== p.y, side }
}
