import { Euler, Vector3 } from 'three'
import { describe, expect, it } from 'vitest'
import { WIND_DIR } from '../scene/wind'
import { berthFor, sampleDeparture } from './path'
import type { PathSample } from './path'
import { approach, fitHullPlane, heelFor, luffOf, sideOf, tackOf } from './sailing'
import type { HullPlane } from './sailing'

const HL = 4.75
const HB = 1.55

/** Where a hull-local point lands in the world, under the same Euler order the scene uses. */
function world(plane: HullPlane, theta: number, p: Vector3): Vector3 {
  return p.applyEuler(new Euler(plane.pitch, theta, plane.roll, 'YXZ'))
}

describe('fitHullPlane with order YXZ', () => {
  for (const deg of [0, 120, 200]) {
    const theta = (deg * Math.PI) / 180
    const f = [-Math.sin(theta), -Math.cos(theta)]
    const r = [Math.cos(theta), -Math.sin(theta)]
    const plane: HullPlane = { heave: 0, pitch: 0, roll: 0 }

    it(`raises the bow on a sea rising toward it, at ${deg} degrees`, () => {
      fitHullPlane((x, z) => 0.1 * (x * f[0] + z * f[1]), 0, 0, theta, HL, HB, 1, 1, plane)
      expect(world(plane, theta, new Vector3(0, 0, -HL)).y).toBeGreaterThan(0.1)
      expect(world(plane, theta, new Vector3(0, 0, HL)).y).toBeLessThan(-0.1)
    })

    it(`raises starboard on a sea rising to starboard, at ${deg} degrees`, () => {
      fitHullPlane((x, z) => 0.1 * (x * r[0] + z * r[1]), 0, 0, theta, HL, HB, 1, 1, plane)
      expect(world(plane, theta, new Vector3(HB, 0, 0)).y).toBeGreaterThan(0.05)
      expect(world(plane, theta, new Vector3(-HB, 0, 0)).y).toBeLessThan(-0.05)
    })
  }

  it('recovers the mean height and a plane exactly', () => {
    const plane: HullPlane = { heave: 0, pitch: 0, roll: 0 }
    fitHullPlane((x) => 2 + 0.1 * x, 0, 0, Math.PI / 2, HL, HB, 1, 1, plane)
    // Heading 90 degrees points the bow along -x: height falls toward it.
    expect(plane.heave).toBeCloseTo(2, 9)
    expect(plane.pitch).toBeCloseTo(-0.1, 9)
  })
})

describe('tackOf', () => {
  const s: PathSample = { x: 0, z: 0, theta: 0, speed: 0, fade: 1 }
  it('is above 0.5 at both berths', () => {
    for (const aspect of [1920 / 1080, 390 / 844]) {
      expect(tackOf(berthFor(aspect).theta, WIND_DIR)).toBeGreaterThan(0.5)
    }
  })
  it('is below -0.5 on the final departure leg', () => {
    sampleDeparture(berthFor(1920 / 1080), 40, s)
    expect(tackOf(s.theta, WIND_DIR)).toBeLessThan(-0.5)
  })
  it('is -1 to 1 and smooth through the wind', () => {
    let last = tackOf(0, WIND_DIR)
    for (let a = 0.01; a < Math.PI * 2; a += 0.01) {
      const t = tackOf(a, WIND_DIR)
      expect(Math.abs(t)).toBeLessThanOrEqual(1)
      expect(Math.abs(t - last)).toBeLessThan(0.02)
      last = t
    }
  })
})

describe('the tack helpers', () => {
  it('heels to port, positive, with the wind on the starboard side', () => {
    expect(heelFor(-0.16, 1, 3.7, 3.7)).toBeCloseTo(0.16)
    expect(heelFor(-0.16, -1, 3.7, 3.7)).toBeCloseTo(-0.16)
    expect(heelFor(-0.16, 1, 0, 3.7)).toBe(0)
  })
  it('limits how fast a swap goes', () => {
    expect(approach(-1, 1, 0.8, 1)).toBeCloseTo(-0.2)
    expect(approach(0.9, 1, 0.8, 1)).toBe(1)
  })
  it('luffs head to wind only', () => {
    expect(luffOf(0)).toBe(1)
    expect(luffOf(0.5)).toBe(0)
    expect(luffOf(-0.9)).toBe(0)
  })
  it('never lets the side reach zero', () => {
    expect(sideOf(0)).toBe(0.02)
    expect(sideOf(-0.001)).toBe(-0.02)
    expect(sideOf(0.7)).toBe(0.7)
  })
})
