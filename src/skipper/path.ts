// The yacht's berth alongside and her departure from it. Pure functions of the
// clock, so the route is the same on every visit.

/** Where the yacht lies alongside the visitor. `theta` is `rotation.y`, bow -Z, as `laneHeading`. */
export type Berth = { x: number; z: number; theta: number }

/** One instant of a sailpast. `fade` is 1 when fully visible and 0 when he has dissolved into the distance. */
export type PathSample = { x: number; z: number; theta: number; speed: number; fade: number }

const deg = (d: number) => (d * Math.PI) / 180

/**
 * Abreast of the visitor to port, on the same heading as their own boat (bow -Z).
 * Port because their sails are set to starboard and would hide anything there.
 * The two cockpits are in line: hers is centred on 2.5 m abaft amidships and theirs,
 * companionway to transom, on z 2.55. The half beams are 1.55 and about 1.25, so the
 * gap between the topsides is 4 m: near enough to hail across, and with room for both
 * rigs to roll.
 */
export const BERTH: Berth = { x: -6.8, z: 0, theta: 0 }

/** Speed ceiling inside `NEAR_M` of the berth, so he never looks like he is racing the visitor. */
const NEAR_SPEED = 3.6
const NEAR_M = 61
const START_ACCEL = 0.6
/** Peak yaw rate, rad/s, of the swing onto the departure track. */
const SWING_RATE = 0.06
/** Acceleration while the bow swings away from the visitor. */
const CREEP_ACCEL = 0.3
/** Acceleration from the near-berth ceiling up to the departure's open-water speed. */
const PICKUP = 0.3
/** The departure's clock; `sampleDeparture` clamps outside it. */
const DEPARTURE_S = 55
/** Compass bearing of the open-water leg of the departure, north-north-west up the channel. */
const OPEN = 342
/** A point well inside the clear wedge of the view, 55 m out, that the departure steers through. */
const DEPART_GATE: Point = [-15, -52]
/** He is watched a long way out before fading away. */
const FADE_OUT_FROM = 150
const FADE_OUT_GONE = 210

/* -------------------------------------------------------------------------- */
/*  Curve                                                                      */
/* -------------------------------------------------------------------------- */

type Point = [number, number]

/** A polyline dense enough that heading and arc length read straight off it. */
type Track = { xs: number[]; zs: number[]; cum: number[]; head: number[]; length: number }

const wrap = (a: number) => Math.atan2(Math.sin(a), Math.cos(a))

/** Compass bearing (degrees, 0 = -Z, clockwise) to a unit step in XZ. */
const compass = (c: number): Point => [Math.sin(deg(c)), -Math.cos(deg(c))]

/**
 * Centripetal Catmull-Rom (Barry-Goldman). The authored points run from 3 m
 * apart in the turn to 100 m apart on the open leg; a uniform spline overshoots
 * badly across that, a centripetal one does not.
 */
function crSegment(p0: Point, p1: Point, p2: Point, p3: Point, n: number, into: Point[]): void {
  const knot = (a: Point, b: Point) => Math.sqrt(Math.hypot(b[0] - a[0], b[1] - a[1]))
  const t0 = 0
  const t1 = t0 + knot(p0, p1)
  const t2 = t1 + knot(p1, p2)
  const t3 = t2 + knot(p2, p3)
  const lerp = (a: Point, b: Point, ta: number, tb: number, t: number): Point => {
    const w = (t - ta) / (tb - ta)
    return [a[0] + (b[0] - a[0]) * w, a[1] + (b[1] - a[1]) * w]
  }
  for (let i = 1; i <= n; i++) {
    const t = t1 + ((t2 - t1) * i) / n
    const a1 = lerp(p0, p1, t0, t1, t)
    const a2 = lerp(p1, p2, t1, t2, t)
    const a3 = lerp(p2, p3, t2, t3, t)
    const b1 = lerp(a1, a2, t0, t2, t)
    const b2 = lerp(a2, a3, t1, t3, t)
    into.push(lerp(b1, b2, t1, t2, t))
  }
}

function buildTrack(control: Point[], theta: number): Track {
  const pts: Point[] = [control[0]]
  const last = control.length - 1
  for (let i = 0; i < last; i++) {
    const p0 = i === 0 ? mirror(control[1], control[0]) : control[i - 1]
    const p3 = i + 2 > last ? mirror(control[i], control[last]) : control[i + 2]
    const chord = Math.hypot(control[i + 1][0] - control[i][0], control[i + 1][1] - control[i][1])
    crSegment(p0, control[i], control[i + 1], p3, Math.max(6, Math.ceil(chord / 1.5)), pts)
  }
  // The spline lands within a hair of the last control point; pin both ends.
  pts[0] = control[0]
  pts[pts.length - 1] = control[last]
  const xs = pts.map((p) => p[0])
  const zs = pts.map((p) => p[1])
  const cum = [0]
  for (let i = 1; i < pts.length; i++) cum.push(cum[i - 1] + Math.hypot(xs[i] - xs[i - 1], zs[i] - zs[i - 1]))
  // Heading by forward difference, unwrapped relative to the berth so the
  // blend in `sampleDeparture` always takes the short way round.
  const head: number[] = []
  for (let i = 0; i < pts.length; i++) {
    const j = Math.min(i + 1, pts.length - 1)
    const k = j === i ? i - 1 : i
    const dx = xs[j] - xs[k]
    const dz = zs[j] - zs[k]
    head.push(theta + wrap(Math.atan2(-dx, -dz) - theta))
  }
  return { xs, zs, cum, head, length: cum[cum.length - 1] }
}

/** Reflect `p` through `about`: the phantom control point beyond an end. */
function mirror(p: Point, about: Point): Point {
  return [2 * about[0] - p[0], 2 * about[1] - p[1]]
}

/** Index of the last table entry at or before arc length `s`. */
function locate(track: Track, s: number): number {
  let lo = 0
  let hi = track.cum.length - 1
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1
    if (track.cum[mid] <= s) lo = mid
    else hi = mid
  }
  return lo
}

/* -------------------------------------------------------------------------- */
/*  Speed profile                                                              */
/* -------------------------------------------------------------------------- */

/** One constant-acceleration stretch of the clock. */
type Leg = { t0: number; s0: number; v0: number; a: number; dur: number }

type Profile = { legs: Leg[]; end: number }

function appendLeg(legs: Leg[], v0: number, a: number, dur: number): void {
  const prev = legs[legs.length - 1]
  const t0 = prev ? prev.t0 + prev.dur : 0
  const s0 = prev ? prev.s0 + prev.v0 * prev.dur + 0.5 * prev.a * prev.dur * prev.dur : 0
  legs.push({ t0, s0, v0, a, dur })
}

/** Distance covered and speed at time `t`, written into `out[0..1]` without allocating. */
function profileAt(p: Profile, t: number, out: [number, number]): void {
  const clamped = Math.min(Math.max(t, 0), p.end)
  let i = p.legs.length - 1
  while (i > 0 && p.legs[i].t0 > clamped) i--
  const leg = p.legs[i]
  const dt = Math.min(clamped - leg.t0, leg.dur)
  out[0] = leg.s0 + leg.v0 * dt + 0.5 * leg.a * dt * dt
  out[1] = Math.max(0, leg.v0 + leg.a * dt)
}

/**
 * Departure: away from rest, hold the near-berth ceiling out to 61 m, then pick
 * up to whatever open-water speed lets him be at the end of the track when the
 * clock runs out, and hold that. Peak speed rather than constant acceleration:
 * it keeps the final speed as low as the fade-out distance allows.
 */
function departureProfile(length: number, pivotS: number): Profile {
  // Creep while the bow swings round, then pick up to the ceiling.
  const creep = pivotS
  const creepSpeed = CREEP_ACCEL * creep
  const tackM = 0.5 * CREEP_ACCEL * creep * creep
  const up = (NEAR_SPEED - creepSpeed) / START_ACCEL
  const upDist = ((NEAR_SPEED + creepSpeed) / 2) * up
  const hold = (NEAR_M - tackM - upDist) / NEAR_SPEED
  const tail = DEPARTURE_S - creep - up - hold
  const rest = length - NEAR_M
  // Solving rest = v * tail - (v - NEAR_SPEED)^2 / (2 * PICKUP) for the peak v.
  const k = PICKUP * tail + NEAR_SPEED
  const peak = k - Math.sqrt(Math.max(0, k * k - 2 * PICKUP * rest - NEAR_SPEED * NEAR_SPEED))
  const pick = (peak - NEAR_SPEED) / PICKUP
  const legs: Leg[] = []
  appendLeg(legs, 0, CREEP_ACCEL, creep)
  appendLeg(legs, creepSpeed, START_ACCEL, up)
  appendLeg(legs, NEAR_SPEED, 0, hold)
  appendLeg(legs, NEAR_SPEED, PICKUP, pick)
  appendLeg(legs, peak, 0, tail - pick)
  return { legs, end: DEPARTURE_S }
}

/* -------------------------------------------------------------------------- */
/*  Authored routes                                                            */
/* -------------------------------------------------------------------------- */

/** `pivotS` is how long the departure takes to swing the bow onto the track. */
type Rig = { track: Track; profile: Profile; pivotS: number }

/**
 * Ahead off the berth, bearing a few degrees away from the visitor at once, to a gate
 * well inside the wedge of view their own sails leave clear, then a long leg
 * north-north-west up the channel. The whole of it is on the port tack with the wind
 * 50 degrees or more off the bow, so there is nothing to tack round.
 */
function departureControl(b: Berth): { points: Point[]; pivotS: number } {
  const pts: Point[] = [[b.x, b.z], DEPART_GATE]
  const go = (len: number, bearing: number) => {
    const [ux, uz] = compass(bearing)
    const [x, z] = pts[pts.length - 1]
    pts.push([x + ux * len, z + uz * len])
  }
  go(40, OPEN)
  go(80, OPEN)
  // The last leg ends just past the point he has fully faded, no further: the
  // clock then has the least ground to make up, which keeps his peak speed down.
  const [ux, uz] = compass(OPEN)
  const [ex, ez] = pts[pts.length - 1]
  const b2 = ex * ux + ez * uz
  go(-b2 + Math.sqrt(b2 * b2 - (ex * ex + ez * ez) + (FADE_OUT_GONE + 1) ** 2), OPEN)
  const out = Math.atan2(DEPART_GATE[0] - b.x, -(DEPART_GATE[1] - b.z))
  // A smoothstep's steepest slope is 1.5 times its mean, so the swing takes
  // 1.5 * angle / rate to keep its peak yaw rate at `SWING_RATE`.
  const swing = Math.abs(wrap(-out - b.theta))
  return { points: pts, pivotS: (1.5 * swing) / SWING_RATE }
}

const DEPARTURE: Rig = (() => {
  const { points, pivotS } = departureControl(BERTH)
  const track = buildTrack(points, BERTH.theta)
  return { track, profile: departureProfile(track.length, pivotS), pivotS }
})()

/* -------------------------------------------------------------------------- */
/*  Sampling                                                                   */
/* -------------------------------------------------------------------------- */

const scratch: [number, number] = [0, 0]

const smoothstep = (a: number, b: number, x: number) => {
  const u = Math.min(Math.max((x - a) / (b - a), 0), 1)
  return u * u * (3 - 2 * u)
}

/**
 * Where the yacht is `t` seconds into the departure (0..55); 0 is the berth. Writes
 * into `out` and returns it, allocating nothing.
 */
export function sampleDeparture(t: number, out: PathSample): PathSample {
  const { track, profile, pivotS } = DEPARTURE
  profileAt(profile, t, scratch)
  const s = Math.min(scratch[0], track.length)
  const i = locate(track, s)
  const j = Math.min(i + 1, track.cum.length - 1)
  const span = track.cum[j] - track.cum[i]
  const u = span > 0 ? (s - track.cum[i]) / span : 0
  out.x = track.xs[i] + (track.xs[j] - track.xs[i]) * u
  out.z = track.zs[i] + (track.zs[j] - track.zs[i]) * u
  const tangent = track.head[i] + (track.head[j] - track.head[i]) * u
  // The bow swings off the berth's heading over `pivotS` seconds of the clock.
  const w = 1 - smoothstep(0, pivotS, t)
  out.theta = tangent + w * wrap(BERTH.theta - tangent)
  out.speed = scratch[1]
  out.fade = 1 - smoothstep(FADE_OUT_FROM, FADE_OUT_GONE, Math.hypot(out.x, out.z))
  return out
}
