import { PerspectiveCamera, Vector3 } from 'three'
import { describe, expect, it } from 'vitest'
import { SKIRT_R } from '../scene/archipelago/island'
import { ISLANDS } from '../scene/archipelago/layout'
import { CAMERA_STOPS } from '../scene/cameraStops'
import { WIND_DIR } from '../scene/wind'
import { fovForAspect } from '../scene/viewport'
import { YACHT } from './dims'
import { berthFor, sampleArrival, sampleDeparture } from './path'
import { tackOf } from './sailing'
import type { Berth, PathSample } from './path'

const STEP = 0.25
const ARRIVAL_S = 35
const DEPARTURE_S = 55
const EYE = CAMERA_STOPS.cockpit.position
const TARGET = CAMERA_STOPS.cockpit.target

const VIEWPORTS = [
  { name: 'landscape', w: 1920, h: 1080 },
  { name: 'portrait', w: 390, h: 844 },
] as const

/** A local yacht point (x starboard, y up, z aft) as a world point. */
function toWorld(s: { x: number; z: number; theta: number }, lx: number, ly: number, lz: number, out: Vector3) {
  const c = Math.cos(s.theta)
  const sn = Math.sin(s.theta)
  return out.set(s.x + lx * c + lz * sn, ly, s.z - lx * sn + lz * c)
}

function landingCamera(aspect: number): PerspectiveCamera {
  const cam = new PerspectiveCamera(fovForAspect(aspect), aspect, 0.1, 2000)
  cam.position.set(...EYE)
  cam.lookAt(new Vector3(...TARGET))
  cam.updateMatrixWorld()
  cam.updateProjectionMatrix()
  return cam
}

function run(berth: Berth, kind: 'arrival' | 'departure'): PathSample[] {
  const total = kind === 'arrival' ? ARRIVAL_S : DEPARTURE_S
  const fn = kind === 'arrival' ? sampleArrival : sampleDeparture
  const samples: PathSample[] = []
  for (let t = 0; t <= total + 1e-9; t += STEP) {
    samples.push({ ...fn(berth, t, { x: 0, z: 0, theta: 0, speed: 0, fade: 0 }) })
  }
  return samples
}

/** Arc length from the berth, accumulated along the sampled path. */
function arcFromBerth(samples: PathSample[], fromEnd: boolean): number[] {
  const order = fromEnd ? [...samples].reverse() : samples
  const arc = [0]
  for (let i = 1; i < order.length; i++) {
    arc.push(arc[i - 1] + Math.hypot(order[i].x - order[i - 1].x, order[i].z - order[i - 1].z))
  }
  return fromEnd ? arc.reverse() : arc
}

/** The visitor's own heel, as `worldFrame` rolls the sea about +Z through the origin. */
const HEEL = 0.083

/**
 * The top of the visitor's coachroof as it cuts the landing view, in tan space
 * (ndc scaled by tan of the half fov on each axis): nothing below this line can be
 * seen from the cockpit, and nothing left of its first point is behind it.
 */
const COACHROOF: [number, number][] = [
  [-0.695, -0.188],
  [-0.301, 0.01],
  [0.04, 0.012],
]

/** Height of the coachroof line at `xt`; minus infinity left of it, where there is nothing to hide behind. */
function coachroofY(xt: number): number {
  if (xt < COACHROOF[0][0]) return -Infinity
  for (let i = 1; i < COACHROOF.length; i++) {
    const [x0, y0] = COACHROOF[i - 1]
    const [x1, y1] = COACHROOF[i]
    if (xt <= x1) return y0 + ((y1 - y0) * (xt - x0)) / (x1 - x0)
  }
  return COACHROOF[COACHROOF.length - 1][1]
}

/** The visitor's own mast stands at about ndc.x -0.04 in the landing view, and its sails hide everything to the right of it. */
const BUBBLE_PX = { w: 280, h: 180 }

const FRAMES = [
  { name: 'landscape 1600x900', w: 1600, h: 900, near: 15, far: 18.2, min: -0.97, max: -0.08 },
  { name: 'landscape 1920x1080', w: 1920, h: 1080, near: 15, far: 18.2, min: -0.97, max: -0.08 },
  { name: 'portrait 390x844', w: 390, h: 844, near: 17, far: 20, min: -0.95, max: -0.06 },
] as const

describe.each(FRAMES)('berth framing, $name', ({ w, h, near, far, min, max }) => {
  const aspect = w / h
  const berth = berthFor(aspect)
  const cam = landingCamera(aspect)
  const p = new Vector3()
  const portrait = aspect < 1

  it('shows the visitor his side, not his bow', () => {
    const berth = berthFor(w / h)
    const toHim = Math.atan2(berth.x - CAMERA_STOPS.cockpit.position[0], -(berth.z - CAMERA_STOPS.cockpit.position[2]))
    const off = Math.abs(Math.sin(-berth.theta - toHim))
    expect(off).toBeGreaterThan(Math.sin(((w > h ? 75 : 50) * Math.PI) / 180))
  })

  it('puts the helm within the authored range of distances from the eye (landscape 15-18 m, portrait 17-20 m)', () => {
    const helm = toWorld(berth, 0, 0, YACHT.helmAft, p)
    expect(Math.hypot(helm.x - EYE[0], helm.z - EYE[2])).toBeGreaterThanOrEqual(near)
    expect(Math.hypot(helm.x - EYE[0], helm.z - EYE[2])).toBeLessThanOrEqual(far)
  })

  it('keeps the crown, stern, bubble and near-side logo ends left of the visitor\'s mast', () => {
    // Whichever flank faces the eye is the one the logo must be read from.
    const centre = toWorld(berth, 0, 0, 0, new Vector3())
    const toEye = new Vector3(EYE[0] - centre.x, 0, EYE[2] - centre.z)
    const starboard = toWorld({ ...berth, x: 0, z: 0 }, 1, 0, 0, new Vector3())
    const side = starboard.dot(toEye) > 0 ? 1 : -1
    const points: [string, number, number, number][] = [
      ['crown', 0, YACHT.headHeight, YACHT.helmAft],
      ['stern', 0, 0.5, YACHT.loa / 2],
      ['logo fore', (side * YACHT.beam) / 2, YACHT.logoY, -YACHT.logoFore],
      ['logo aft', (side * YACHT.beam) / 2, YACHT.logoY, -YACHT.logoAft],
    ]
    for (const [name, lx, ly, lz] of points) {
      const ndc = toWorld(berth, lx, ly, lz, new Vector3()).project(cam)
      expect(ndc.x, `${name} x`).toBeGreaterThanOrEqual(min)
      expect(ndc.x, `${name} x`).toBeLessThanOrEqual(max)
      expect(Math.abs(ndc.y), `${name} y`).toBeLessThan(0.95)
      expect(ndc.z, `${name} in front`).toBeLessThan(1)
    }
    // The bubble is a 280x180 px box standing on the point above the crown. On a
    // phone it is clamped into the viewport by the component, so only landscape
    // is held to it; there it may reach into the sails' side but not past +0.12.
    const bubble = toWorld(berth, 0, YACHT.headHeight + 0.6, YACHT.helmAft, new Vector3()).project(cam)
    expect(Math.abs(bubble.y)).toBeLessThan(0.95)
    if (!portrait) {
      const half = BUBBLE_PX.w / w
      expect(bubble.x - half, 'bubble left').toBeGreaterThanOrEqual(-0.97)
      expect(bubble.x + half, 'bubble right').toBeLessThanOrEqual(0.12)
      expect(bubble.y + (BUBBLE_PX.h * 2) / h, 'bubble top').toBeLessThan(1)
    }
  })

  it('still shows the logo, sheer and stern past the coachroof when the world is heeled', () => {
    const side = -1
    const tanV = Math.tan((cam.fov * Math.PI) / 360)
    const tanH = tanV * aspect
    const points: [string, number, number, number, number][] = [
      ['logo bottom fore', side * (YACHT.beam / 2), 0.23, -YACHT.logoFore, 0.012],
      ['logo bottom aft', side * (YACHT.beam / 2), 0.23, -YACHT.logoAft, 0.012],
      ['logo top fore', side * (YACHT.beam / 2), 1.07, -YACHT.logoFore, 0],
      ['logo top aft', side * (YACHT.beam / 2), 1.07, -YACHT.logoAft, 0],
      ['sheer at the helm', side * (YACHT.beam / 2), 1.0, YACHT.helmAft, 0],
      ['stern topsides', 0, 0.6, YACHT.loa / 2, 0],
    ]
    for (const roll of [0, HEEL]) {
      for (const [name, lx, ly, lz, slack] of points) {
        const world = toWorld(berth, lx, ly, lz, new Vector3())
        const heeled = new Vector3(
          world.x * Math.cos(roll) - world.y * Math.sin(roll),
          world.x * Math.sin(roll) + world.y * Math.cos(roll),
          world.z,
        )
        const ndc = heeled.project(cam)
        const label = `${name}, roll ${roll}`
        expect(ndc.x, label).toBeGreaterThanOrEqual(min)
        expect(Math.abs(ndc.y), label).toBeLessThan(0.95)
        const xt = ndc.x * tanH
        // Landscape holds the stern clear of the mast's sails by a stricter margin than ndc -0.08.
        if (!portrait && name === 'stern topsides') expect(xt, label).toBeLessThanOrEqual(-0.2)
        else expect(ndc.x, label).toBeLessThanOrEqual(max)
        expect(coachroofY(xt) - ndc.y * tanV, label).toBeLessThanOrEqual(slack)
      }
    }
  })

  if (portrait) {
    it('shows the flank at 30 degrees or more to the line of sight, with wind on the right side', () => {
      const centre = toWorld(berth, 0, 0, 0, new Vector3())
      const sx = centre.x - EYE[0]
      const sz = centre.z - EYE[2]
      const cos = Math.abs(sx * -Math.sin(berth.theta) + sz * -Math.cos(berth.theta)) / Math.hypot(sx, sz)
      expect((Math.acos(Math.min(1, cos)) * 180) / Math.PI).toBeGreaterThanOrEqual(30)
      expect(tackOf(berth.theta, WIND_DIR)).toBeGreaterThan(0.15)
    })
  }
})

describe.each(['arrival', 'departure'] as const)('%s', (kind) => {
  for (const { name, w, h } of VIEWPORTS) {
    describe(name, () => {
      const berth = berthFor(w / h)
      const samples = run(berth, kind)
      const arc = arcFromBerth(samples, kind === 'arrival')

      it('stays at or under 3.7 m/s within 60 m of the berth', () => {
        samples.forEach((s, i) => {
          if (arc[i] <= 60) expect(s.speed).toBeLessThanOrEqual(3.7)
        })
      })

      it('is stationary at the berth end', () => {
        const s = kind === 'arrival' ? samples[samples.length - 1] : samples[0]
        expect(s.speed).toBe(0)
      })

      it('moves as fast as it says it does', () => {
        for (let i = 1; i < samples.length; i++) {
          const d = Math.hypot(samples[i].x - samples[i - 1].x, samples[i].z - samples[i - 1].z) / STEP
          const v = (samples[i].speed + samples[i - 1].speed) / 2
          expect(Math.abs(d - v)).toBeLessThanOrEqual(0.1 * v + 0.05)
        }
      })

      it('is continuous in position and heading', () => {
        for (let i = 1; i < samples.length; i++) {
          expect(Math.hypot(samples[i].x - samples[i - 1].x, samples[i].z - samples[i - 1].z)).toBeLessThan(3.5)
          const dth = Math.atan2(
            Math.sin(samples[i].theta - samples[i - 1].theta),
            Math.cos(samples[i].theta - samples[i - 1].theta),
          )
          expect(Math.abs(dth)).toBeLessThan(0.12)
        }
      })

      it('keeps the hull off the visitor and out of every island', () => {
        const q = new Vector3()
        for (const s of samples) {
          for (let k = 0; k < 9; k++) {
            const lz = -YACHT.loa / 2 + (k * YACHT.loa) / 8
            toWorld(s, 0, 0, lz, q)
            const cz = Math.min(3.8, Math.max(-3.8, q.z))
            expect(Math.hypot(q.x, q.z - cz)).toBeGreaterThanOrEqual(4)
            for (const island of ISLANDS) {
              const dx = q.x - island.centre[0]
              const dz = q.z - island.centre[1]
              const cos = Math.cos(island.rotation)
              const sin = Math.sin(island.rotation)
              const r = Math.hypot((dx * cos + dz * sin) / island.a, (-dx * sin + dz * cos) / island.b)
              expect(r, `${island.id}`).toBeGreaterThan(SKIRT_R + 0.1)
            }
          }
        }
      })

      it('never surges like a motorboat', () => {
        // Open-water speed is brisk but believable, and so is how fast it is gained.
        for (const s of samples) expect(s.speed).toBeLessThanOrEqual(8)
        for (let i = 1; i < samples.length; i++) {
          expect(samples[i].speed - samples[i - 1].speed).toBeLessThanOrEqual(2.2 * 0.25)
        }
      })

      it('fades with distance from the visitor', () => {
        const dist = (s: PathSample) => Math.hypot(s.x, s.z)
        const far = kind === 'arrival' ? samples[0] : samples[samples.length - 1]
        if (kind === 'arrival') {
          expect(dist(far)).toBeGreaterThanOrEqual(135)
          expect(dist(far)).toBeLessThanOrEqual(175)
        } else {
          expect(dist(far)).toBeGreaterThan(210)
        }
        expect(far.fade).toBe(0)
        const full = kind === 'arrival' ? 100 : 145
        for (const s of samples) if (dist(s) < full) expect(s.fade).toBe(1)
      })

      it('stays in the part of the view the visitor\'s own sails leave clear', () => {
        // Bearing from the eye, 0 = dead ahead (-Z), negative to port.
        const [lo, hi] = w > h ? [-43, -6] : [-24, -5]
        const seen = samples.filter((s) => s.fade > 0.2)
        const inside = seen.filter((s) => {
          const c = toWorld(s, 0, 0, 0, new Vector3())
          const bearing = (Math.atan2(c.x - EYE[0], -(c.z - EYE[2])) * 180) / Math.PI
          return bearing >= lo && bearing <= hi
        })
        expect(inside.length / seen.length).toBeGreaterThanOrEqual(0.85)
      })

      it('never points into the wind at speed, bar the departure tack', () => {
        const limit = Math.cos((40 * Math.PI) / 180)
        let inIrons = 0
        for (const s of samples) {
          const bx = -Math.sin(s.theta)
          const bz = -Math.cos(s.theta)
          if (s.speed > 1 && -(bx * WIND_DIR.x + bz * WIND_DIR.y) > limit) inIrons += STEP
        }
        expect(inIrons).toBeLessThanOrEqual(kind === 'departure' ? 6 : 0)
      })
    })
  }
})

describe('joins and determinism', () => {
  for (const { name, w, h } of VIEWPORTS) {
    it(`arrival ends where departure starts, ${name}`, () => {
      const berth = berthFor(w / h)
      const a = sampleArrival(berth, ARRIVAL_S, { x: 0, z: 0, theta: 0, speed: 0, fade: 0 })
      const d = sampleDeparture(berth, 0, { x: 0, z: 0, theta: 0, speed: 0, fade: 0 })
      expect(d).toEqual(a)
    })
    it(`depends on the berth alone, ${name}`, () => {
      const fresh = () => ({ x: 0, z: 0, theta: 0, speed: 0, fade: 0 })
      const b1 = berthFor(w / h)
      const b2 = { ...b1 }
      for (const t of [0, 7.5, 21, 34.75]) {
        expect(sampleArrival(b1, t, fresh())).toEqual(sampleArrival(b2, t, fresh()))
        expect(sampleDeparture(b1, t, fresh())).toEqual(sampleDeparture(b2, t, fresh()))
      }
    })
  }
})
