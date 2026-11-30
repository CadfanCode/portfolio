/** The fitted attitude of a hull on the sea, in the Euler order `YXZ`. */
export type HullPlane = {
  /** Mean sea height under the footprint, metres. */
  heave: number
  /** Rotation about the hull's own X: positive lifts the bow. */
  pitch: number
  /** Rotation about the hull's own Z: positive raises starboard, which is to say leans to port. */
  roll: number
}

/** The sea's height at a world point. Injected, so this module stays free of the wave code. */
export type HeightAt = (x: number, z: number) => number

/**
 * Fits a plane to the sea under the hull from a 3x3 grid across the footprint: the
 * mean for heave, least-squares slopes for pitch and roll. Nine samples rather than
 * the old four, so a wave shorter than the hull no longer reads as a lean it does
 * not have. `theta` is the heading, the bow pointing along (-sin, -cos) in x, z.
 * Allocates nothing: `out` is written and returned.
 */
export function fitHullPlane(
  height: HeightAt,
  x: number,
  z: number,
  theta: number,
  halfLength: number,
  halfBeam: number,
  pitchGain: number,
  rollGain: number,
  out: HullPlane,
): HullPlane {
  const fx = -Math.sin(theta)
  const fz = -Math.cos(theta)
  const rx = Math.cos(theta)
  const rz = -Math.sin(theta)
  let sum = 0
  let along = 0
  let across = 0
  for (let i = -1; i <= 1; i++) {
    for (let j = -1; j <= 1; j++) {
      const a = i * halfLength
      const b = j * halfBeam
      const h = height(x + fx * a + rx * b, z + fz * a + rz * b)
      sum += h
      along += h * i
      across += h * j
    }
  }
  // Each of the three rows of the grid carries the same three offsets, so the
  // least-squares slope is the weighted sum over the squared offsets: 6 * L^2.
  out.heave = sum / 9
  out.pitch = (along / (6 * halfLength)) * pitchGain
  out.roll = (across / (6 * halfBeam)) * rollGain
  return out
}

/**
 * Which side the wind is on, from -1 to 1, smooth through the wind rather than
 * switching: +1 is wind from starboard (sails out to port, the side they are
 * authored on, heeling to port), -1 is wind from port. `wind` is the direction it
 * blows toward in world x, z, as `WIND_DIR` is; the heading is as in `fitHullPlane`.
 */
export function tackOf(theta: number, wind: { x: number; y: number }): number {
  // Starboard is (cos, -sin); wind blowing toward port has a negative component along it.
  const toStarboard = wind.x * Math.cos(theta) - wind.y * Math.sin(theta)
  return Math.max(-1, Math.min(1, -toStarboard))
}

/** How fast the sails swap sides, in tack units per second: -1 to 1 in 2.5 s. */
export const TACK_RATE = 2 / 2.5

/** Moves `current` toward `target` by at most `rate * dt`, so a gybe is a swing and not a pop. */
export function approach(current: number, target: number, rate: number, dt: number): number {
  const step = rate * dt
  return current + Math.max(-step, Math.min(step, target - current))
}

/**
 * Heel in radians about the hull's +Z, where positive leans to port. It leans away
 * from the wind, so wind from starboard (tack +1) is positive; the size is the
 * weather's, and it eases in with speed because a yacht that is stopped is upright.
 */
export function heelFor(heelMagnitude: number, tack: number, speed: number, fullSpeed: number): number {
  return Math.abs(heelMagnitude) * tack * Math.min(Math.max(speed / fullSpeed, 0), 1)
}

/** 0 with the wind well on a side, rising to 1 head to wind: the sails spill and shake. */
export function luffOf(tack: number): number {
  return Math.max(0, 1 - Math.abs(tack) / 0.5)
}

/** A tack kept off exactly zero, so a mirrored scale never collapses to a degenerate matrix. */
export function sideOf(tack: number): number {
  return Math.abs(tack) < 0.02 ? (tack < 0 ? -0.02 : 0.02) : tack
}
