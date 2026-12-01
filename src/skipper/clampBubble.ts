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
 * Keeps a screen-space box inside the viewport. `p` is the box's wanted top-left
 * corner. A point behind the camera projects mirrored through the screen centre,
 * so its x says the wrong side: he is pinned to the opposite edge, which is the
 * way the visitor would turn to find him.
 *
 * A box wider than `view - 2 * pad` pins to `pad` and overflows on the right,
 * because losing the end of a sentence is better than losing the start.
 */
export function clampBubble(
  p: { x: number; y: number; behind: boolean },
  box: { w: number; h: number },
  view: { w: number; h: number },
  pad: number,
): ClampedBubble {
  const maxX = Math.max(pad, view.w - pad - box.w)
  const maxY = Math.max(pad, view.h - pad - box.h)

  let x = p.x
  let side: ClampedBubble['side'] = null
  if (p.behind) {
    x = p.x + box.w / 2 < view.w / 2 ? maxX : pad
    side = x === pad ? 'left' : 'right'
  } else if (x < pad) {
    x = pad
    side = 'left'
  } else if (x > maxX) {
    x = maxX
    side = 'right'
  }

  const y = Math.min(Math.max(p.y, pad), maxY)
  return { x, y, clamped: side !== null || y !== p.y, side }
}
