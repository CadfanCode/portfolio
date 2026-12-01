import { Vector3 } from 'three'
import { describe, expect, it } from 'vitest'
import { SKIRT_R } from '../scene/archipelago/island'
import { ISLANDS } from '../scene/archipelago/layout'
import { CAMERA_STOPS } from '../scene/cameraStops'
import { INTRO_PATH } from '../scene/introFlight'
import { WIND_DIR } from '../scene/wind'
import { YACHT } from './dims'
import { BERTH, sampleDeparture } from './path'
import type { PathSample } from './path'

const STEP = 0.25
const DEPARTURE_S = 55
/** The visitor's own boat: half length and half beam. */
const OWN = { hl: 3.81, hb: 1.25 }

const samples: PathSample[] = []
for (let t = 0; t <= DEPARTURE_S + 1e-9; t += STEP) {
  samples.push({ ...sampleDeparture(t, { x: 0, z: 0, theta: 0, speed: 0, fade: 0 }) })
}

/** A local yacht point (x starboard, y up, z aft) as a world point. */
function toWorld(s: { x: number; z: number; theta: number }, lx: number, ly: number, lz: number, out: Vector3) {
  const c = Math.cos(s.theta)
  const sn = Math.sin(s.theta)
  return out.set(s.x + lx * c + lz * sn, ly, s.z - lx * sn + lz * c)
}

describe('the berth', () => {
  it('is parallel to the visitor and a few metres off their port side', () => {
    expect(BERTH.theta).toBe(0)
    const gap = -BERTH.x - YACHT.beam / 2 - OWN.hb
    expect(gap).toBeGreaterThanOrEqual(3)
    expect(gap).toBeLessThanOrEqual(5)
  })
  it('has the helm in line with the visitor in their cockpit', () => {
    expect(Math.abs(BERTH.z + YACHT.helmAft - CAMERA_STOPS.cockpit.position[2])).toBeLessThan(0.5)
  })
  it('is clear of the opening flight and of the outside view\'s orbit', () => {
    const q = new Vector3()
    for (const w of INTRO_PATH) {
      q.set(...w.position)
      if (q.y < YACHT.mastTop + 1) expect(q.x - BERTH.x).toBeGreaterThan(YACHT.beam / 2 + 3)
    }
    const { position, target, polarRange } = CAMERA_STOPS.ocean
    const r = Math.hypot(position[0] - target[0], position[1] - target[1], position[2] - target[2])
    for (let polar = polarRange[0]; polar <= polarRange[1]; polar += 0.02) {
      for (let az = 0; az < Math.PI * 2; az += 0.05) {
        q.set(target[0] + r * Math.sin(polar) * Math.sin(az), target[1] + r * Math.cos(polar), target[2] + r * Math.sin(polar) * Math.cos(az))
        const along = Math.max(Math.abs(q.z - BERTH.z) - YACHT.loa / 2, 0)
        if (q.y < YACHT.mastTop) expect(Math.hypot(q.x - BERTH.x, along)).toBeGreaterThan(3)
      }
    }
  })
})

describe('the departure', () => {
  it('starts at rest at the berth, to the bit', () => {
    expect(samples[0]).toEqual({ ...BERTH, speed: 0, fade: 1 })
  })

  it('stays at or under 3.7 m/s within 60 m and never surges like a motorboat', () => {
    let arc = 0
    for (let i = 1; i < samples.length; i++) {
      arc += Math.hypot(samples[i].x - samples[i - 1].x, samples[i].z - samples[i - 1].z)
      if (arc <= 60) expect(samples[i].speed).toBeLessThanOrEqual(3.7)
      expect(samples[i].speed).toBeLessThanOrEqual(9)
      expect(samples[i].speed - samples[i - 1].speed).toBeLessThanOrEqual(0.7 * STEP)
    }
  })

  it('moves as fast as it says it does, with no jump in position or heading', () => {
    for (let i = 1; i < samples.length; i++) {
      const d = Math.hypot(samples[i].x - samples[i - 1].x, samples[i].z - samples[i - 1].z)
      const v = (samples[i].speed + samples[i - 1].speed) / 2
      expect(Math.abs(d / STEP - v)).toBeLessThanOrEqual(0.1 * v + 0.05)
      expect(Math.abs(samples[i].theta - samples[i - 1].theta)).toBeLessThan(0.05)
    }
  })

  it('opens the gap to the visitor and keeps out of every island', () => {
    const q = new Vector3()
    for (const s of samples) {
      for (let k = 0; k < 9; k++) {
        const lz = -YACHT.loa / 2 + (k * YACHT.loa) / 8
        toWorld(s, YACHT.beam / 2, 0, lz, q)
        const cz = Math.min(OWN.hl, Math.max(-OWN.hl, q.z))
        expect(Math.hypot(q.x, q.z - cz) - OWN.hb).toBeGreaterThanOrEqual(3)
        for (const island of ISLANDS) {
          const dx = q.x - island.centre[0]
          const dz = q.z - island.centre[1]
          const cos = Math.cos(island.rotation)
          const sin = Math.sin(island.rotation)
          const r = Math.hypot((dx * cos + dz * sin) / island.a, (-dx * sin + dz * cos) / island.b)
          expect(r, island.id).toBeGreaterThan(SKIRT_R + 0.1)
        }
      }
    }
  })

  it('fades with distance from the visitor, and only then', () => {
    for (const s of samples) if (Math.hypot(s.x, s.z) < 145) expect(s.fade).toBe(1)
    expect(samples[samples.length - 1].fade).toBe(0)
  })

  it('never points into the wind', () => {
    const limit = Math.cos((40 * Math.PI) / 180)
    for (const s of samples) {
      expect(Math.sin(s.theta) * WIND_DIR.x + Math.cos(s.theta) * WIND_DIR.y).toBeLessThan(limit)
    }
  })
})
