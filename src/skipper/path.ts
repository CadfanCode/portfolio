// The yacht's two sailpasts: a half-minute arrival and a forty-second
// departure. Both are pure functions of the berth and the clock -- the berth
// is chosen once from the aspect ratio, so a phone rotated mid-visit cannot
// make the skipper jump (the caller keeps the berth it started with).

/** Where the yacht lies alongside the visitor. `theta` is `rotation.y`, bow -Z, as `laneHeading`. */
export type Berth = { x: number; z: number; theta: number }

/** One instant of a sailpast. `fade` is 1 when fully visible and 0 when he has dissolved into the distance. */
export type PathSample = { x: number; z: number; theta: number; speed: number; fade: number }

const deg = (d: number) => (d * Math.PI) / 180

/**
 * The two berths, solved against the cockpit camera's resting view (eye
 * [0.34, 1.62, 3.15], a few degrees to port of dead ahead): the skipper's crown,
 * his speech bubble and both ends of the port-side logo sit inside the frame at
 * 16:9 and at 390x844, and the helm is 14 m (landscape) or 17 m (portrait) from
 * the eye. The bow points west-south-west so the port flank, which carries the
 * logo, is the one facing the visitor. In portrait the hull is foreshortened a
 * little more so it does not run off the narrow frame.
 */
const LANDSCAPE: Berth = { x: -4.16, z: -9.24, theta: deg(120) }
const PORTRAIT: Berth = { x: -2.74, z: -11.85, theta: deg(132) }

/** The berth for a viewport aspect: landscape from 1:1 upwards. */
export function berthFor(aspect: number): Berth {
  return aspect >= 1 ? LANDSCAPE : PORTRAIT
}

/** Speed ceiling inside `NEAR_M` of the berth, so he never looks like he is racing the visitor. */
const NEAR_SPEED = 3.6
const NEAR_M = 61
/** Open-water speed on the way in: brisker than a real yacht, far enough out that it cannot be judged. */
const FAR_SPEED = 6.5
const STOP_DECEL = 0.6
const RAMP_DECEL = 0.5
const START_ACCEL = 2
/** Acceleration from the near-berth ceiling up to the departure's open-water speed. */
const PICKUP = 1.5
/** The arrival and departure clocks; `sampleArrival` and `sampleDeparture` clamp outside them. */
const ARRIVAL_S = 35
const DEPARTURE_S = 40
/** Compass bearing of the open-water leg of the departure, north-north-west up the channel. */
const OPEN = 352
/** Distance from the berth over which heading is blended to the berth's own. */
const SETTLE_M = 10
/** He fades in over these distances from the visitor on the way in ... */
const FADE_IN_FULL = 100
const FADE_IN_FROM = 150
/** ... and is watched much further on the way out before fading away. */
const FADE_OUT_FROM = 190
const FADE_OUT_GONE = 250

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
  // The spline lands within a hair of the last control point; pin it so the
  // arrival's end is the berth to the bit.
  pts[0] = control[0]
  pts[pts.length - 1] = control[last]
  const xs = pts.map((p) => p[0])
  const zs = pts.map((p) => p[1])
  const cum = [0]
  for (let i = 1; i < pts.length; i++) cum.push(cum[i - 1] + Math.hypot(xs[i] - xs[i - 1], zs[i] - zs[i - 1]))
  // Heading by forward difference, unwrapped relative to the berth so the
  // blend in `headingAt` always takes the short way round.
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

/** `rests` is whether the profile ends stationary (arrival) rather than under way (departure). */
type Profile = { legs: Leg[]; end: number; rests: boolean }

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
  out[1] = p.rests && clamped >= p.end ? 0 : Math.max(0, leg.v0 + leg.a * dt)
}

/**
 * Arrival: cruise, ease down to the near-berth ceiling before the 60 m mark,
 * hold it, then stop at constant deceleration. The open-water cruise lasts
 * exactly as long as the track needs.
 */
function arrivalProfile(length: number): Profile {
  const stop = NEAR_SPEED / STOP_DECEL
  const stopDist = (NEAR_SPEED * stop) / 2
  const ramp = (FAR_SPEED - NEAR_SPEED) / RAMP_DECEL
  const rampDist = ((FAR_SPEED + NEAR_SPEED) / 2) * ramp
  const hold = (NEAR_M - stopDist) / NEAR_SPEED
  const cruise = Math.max(0, (length - NEAR_M - rampDist) / FAR_SPEED)
  const legs: Leg[] = []
  appendLeg(legs, FAR_SPEED, 0, cruise)
  appendLeg(legs, FAR_SPEED, -RAMP_DECEL, ramp)
  appendLeg(legs, NEAR_SPEED, 0, hold)
  appendLeg(legs, NEAR_SPEED, -STOP_DECEL, stop)
  return { legs, end: cruise + ramp + hold + stop, rests: true }
}

/**
 * Departure: away from rest, hold the near-berth ceiling out to 61 m, then pick
 * up to whatever open-water speed lets him be at the end of the track when the
 * clock runs out, and hold that. Peak speed rather than constant acceleration:
 * it keeps the final speed as low as the 250 m target allows.
 */
function departureProfile(length: number): Profile {
  const up = NEAR_SPEED / START_ACCEL
  const upDist = (NEAR_SPEED * up) / 2
  const hold = (NEAR_M - upDist) / NEAR_SPEED
  const tail = DEPARTURE_S - up - hold
  const rest = length - NEAR_M
  // Solving rest = v * tail - (v - NEAR_SPEED)^2 / (2 * PICKUP) for the peak v.
  const k = PICKUP * tail + NEAR_SPEED
  const peak = k - Math.sqrt(Math.max(0, k * k - 2 * PICKUP * rest - NEAR_SPEED * NEAR_SPEED))
  const pick = (peak - NEAR_SPEED) / PICKUP
  const legs: Leg[] = []
  appendLeg(legs, 0, START_ACCEL, up)
  appendLeg(legs, NEAR_SPEED, 0, hold)
  appendLeg(legs, NEAR_SPEED, PICKUP, pick)
  appendLeg(legs, peak, 0, tail - pick)
  return { legs, end: DEPARTURE_S, rests: false }
}

/* -------------------------------------------------------------------------- */
/*  Authored routes                                                            */
/* -------------------------------------------------------------------------- */

type Rig = { track: Track; profile: Profile }

const rigs = new Map<string, { arrival: Rig; departure: Rig }>()

/** The yacht's bow compass bearing for a `rotation.y`, 0..360. */
const bowCompass = (theta: number) => (((-theta * 180) / Math.PI) % 360 + 360) % 360

/**
 * Down the channel between the near skerry and the big island on a reach, then
 * rounding up through the last 40 m so the wind is forward of the beam as he
 * comes to rest. Every point past the first is placed relative to the berth, so
 * the approach follows wherever the berth is.
 */
function arrivalControl(b: Berth): Point[] {
  const c = bowCompass(b.theta)
  const back = (dist: number, bearing: number): Point => {
    const [dx, dz] = compass(bearing)
    return [b.x - dx * dist, b.z - dz * dist]
  }
  return [[12, -152], [10, -105], back(60, c - 55), back(36, c - 45), back(15, c - 25), back(5, c - 8), [b.x, b.z]]
}

/**
 * Off the berth on the starboard tack: a few metres on his berthing heading,
 * a tight turn to starboard through the wind (the only time the bow is allowed
 * to point into it), then a long leg north-north-west up the open channel.
 */
function departureControl(b: Berth): Point[] {
  const c = bowCompass(b.theta)
  const pts: Point[] = [[b.x, b.z]]
  const go = (len: number, bearing: number) => {
    const [dx, dz] = compass(bearing)
    const [x, z] = pts[pts.length - 1]
    pts.push([x + dx * len, z + dz * len])
  }
  // The turn is spread over `OPEN` so its rate is set by how far round he has
  // to go; the long legs after it are absolute, so both berths leave on the
  // same line and neither can drift towards the near skerry.
  const sweep = wrap(deg(OPEN) - deg(c))
  const steps = [0, 0.17, 0.38, 0.6, 0.82, 0.95]
  const lens = [4, 6, 6, 6, 6, 6]
  steps.forEach((f, i) => go(lens[i], c + (sweep * f * 180) / Math.PI))
  go(40, OPEN)
  go(80, OPEN + 1)
  go(105, OPEN + 2)
  return pts
}

function rigsFor(berth: Berth) {
  const key = `${berth.x},${berth.z},${berth.theta}`
  let pair = rigs.get(key)
  if (!pair) {
    const arrivalTrack = buildTrack(arrivalControl(berth), berth.theta)
    const departureTrack = buildTrack(departureControl(berth), berth.theta)
    pair = {
      arrival: { track: arrivalTrack, profile: arrivalProfile(arrivalTrack.length) },
      departure: { track: departureTrack, profile: departureProfile(departureTrack.length) },
    }
    rigs.set(key, pair)
  }
  return pair
}

/* -------------------------------------------------------------------------- */
/*  Sampling                                                                   */
/* -------------------------------------------------------------------------- */

const scratch: [number, number] = [0, 0]

const smoothstep = (a: number, b: number, x: number) => {
  const u = Math.min(Math.max((x - a) / (b - a), 0), 1)
  return u * u * (3 - 2 * u)
}

function sampleRig(rig: Rig, berth: Berth, t: number, fromEnd: boolean, out: PathSample): PathSample {
  const { track, profile } = rig
  profileAt(profile, t, scratch)
  const s = Math.min(scratch[0], track.length)
  const i = locate(track, s)
  const j = Math.min(i + 1, track.cum.length - 1)
  const span = track.cum[j] - track.cum[i]
  const u = span > 0 ? (s - track.cum[i]) / span : 0
  // The ends are returned verbatim rather than interpolated, so arrival's last
  // sample and departure's first are bit-identical and the hand-off cannot jump.
  const atStart = s <= 0
  const atEnd = s >= track.length - 1e-6
  out.x = atStart ? track.xs[0] : atEnd ? track.xs[j] : track.xs[i] + (track.xs[j] - track.xs[i]) * u
  out.z = atStart ? track.zs[0] : atEnd ? track.zs[j] : track.zs[i] + (track.zs[j] - track.zs[i]) * u
  const tangent = track.head[i] + (track.head[j] - track.head[i]) * u
  // Settling onto the berth's own heading over the last (or first) 10 m is what
  // makes the two sailpasts meet exactly, and what rounds him up at the end.
  const toBerth = fromEnd ? track.length - s : s
  const w = 1 - smoothstep(0, SETTLE_M, toBerth)
  out.theta = w >= 1 ? berth.theta : tangent + w * wrap(berth.theta - tangent)
  out.speed = scratch[1]
  const away = Math.hypot(out.x, out.z)
  out.fade = 1 - (fromEnd ? smoothstep(FADE_IN_FULL, FADE_IN_FROM, away) : smoothstep(FADE_OUT_FROM, FADE_OUT_GONE, away))
  return out
}

/**
 * Where the yacht is `t` seconds into the arrival (0..35). Writes into `out`
 * and returns it; allocates nothing once the berth's track has been built.
 */
export function sampleArrival(berth: Berth, t: number, out: PathSample): PathSample {
  return sampleRig(rigsFor(berth).arrival, berth, Math.min(t, ARRIVAL_S), true, out)
}

/** Where the yacht is `t` seconds into the departure (0..40); see `sampleArrival`. */
export function sampleDeparture(berth: Berth, t: number, out: PathSample): PathSample {
  return sampleRig(rigsFor(berth).departure, berth, t, false, out)
}
