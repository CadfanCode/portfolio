// The yacht's two sailpasts: a half-minute arrival and a just-under-a-minute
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
 * [0.34, 1.62, 3.15], a few degrees to port of dead ahead). The visitor's own
 * mast stands at about ndc.x -0.04 there and its sails hide everything to the
 * right of it, and their heel (the world rolls 0.083 rad) plus the coachroof hide
 * the low part of anything left of that: the logo's bottom edge, the sheer at the
 * helm and the stern's topsides all have to clear that silhouette, which is what
 * pushes the berths this far out.
 *
 * Landscape: helm 18 m from the eye at bearing -23 degrees, bow 240 (WSW), within
 * a few degrees of dead broadside, so the whole hull logo faces the visitor.
 * Portrait: helm 19.95 m out at bearing -10, bow 219, 56 degrees off the line of
 * sight; the logo's bottom edge only just clears the coachroof there and the bubble
 * is clamped by the component.
 */
const LANDSCAPE: Berth = { x: -9.25, z: -11.94, theta: deg(120) }
const PORTRAIT: Berth = { x: -4.981, z: -14.204, theta: deg(141) }

/** The berth for a viewport aspect: landscape from 1:1 upwards. */
export function berthFor(aspect: number): Berth {
  return aspect >= 1 ? LANDSCAPE : PORTRAIT
}

/** Speed ceiling inside `NEAR_M` of the berth, so he never looks like he is racing the visitor. */
const NEAR_SPEED = 3.6
const NEAR_M = 61
/** Open-water speed on the way in: brisker than a real yacht, far enough out that it cannot be judged. */
const FAR_SPEED = 7.5
const STOP_DECEL = 0.6
const RAMP_DECEL = 0.5
const START_ACCEL = 2
/** Peak yaw rate, rad/s, of the swing through the tack. The continuity test allows 0.48. */
const TACK_RATE = 0.42
/** Acceleration while the bow swings: he is head to wind with no way on. */
const CREEP_ACCEL = 0.12
/** Acceleration from the near-berth ceiling up to the departure's open-water speed. */
const PICKUP = 0.3
/** The arrival and departure clocks; `sampleArrival` and `sampleDeparture` clamp outside them. */
const ARRIVAL_S = 35
const DEPARTURE_S = 55
/** Compass bearing of the open-water leg of the departure, north-north-west up the channel. */
const OPEN = 342
/** Where the arrival starts: broad on the port bow of the near skerry, clear of it and of the big island. */
const ARRIVE_FROM: Point = [-50, -145]
/** Turn radius of the arrival's round-up, metres. */
const ARRIVE_R = 11
/** A point well inside the clear wedge of the view, 55 m out, that the departure steers through. */
const DEPART_GATE: Point = [-15, -52]
/** Distance from the berth over which heading is blended to the berth's own. */
const SETTLE_M = 10
/** He fades in over these distances from the visitor on the way in ... */
const FADE_IN_FULL = 100
const FADE_IN_FROM = 150
/** ... and is watched much further on the way out before fading away. */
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
  return { legs, end: DEPARTURE_S, rests: false }
}

/* -------------------------------------------------------------------------- */
/*  Authored routes                                                            */
/* -------------------------------------------------------------------------- */

/** `pivotS` is how long the departure takes to swing the bow onto the track; 0 for the arrival. */
type Rig = { track: Track; profile: Profile; pivotS: number }

const rigs = new Map<string, { arrival: Rig; departure: Rig }>()

/** The yacht's bow compass bearing for a `rotation.y`, 0..360. */
const bowCompass = (theta: number) => (((-theta * 180) / Math.PI) % 360 + 360) % 360

/**
 * Points on a circle: from `from`, travelling on compass bearing `h0`, turning
 * until the bearing is `h1`, clockwise (to starboard) if `dir` is 1 and
 * anticlockwise if -1, at radius `r`. Returns the points after `from`, one every
 * ~15 degrees, the last at `h1`.
 */
function turn(from: Point, h0: number, h1: number, r: number, dir: 1 | -1): Point[] {
  const [nx, nz] = compass(h0 + 90 * dir)
  const cx = from[0] + nx * r
  const cz = from[1] + nz * r
  const sweep = (((dir * (h1 - h0)) % 360) + 360) % 360
  const n = Math.max(1, Math.ceil(sweep / 15))
  const out: Point[] = []
  for (let i = 1; i <= n; i++) {
    const [ex, ez] = compass(h0 + dir * ((sweep * i) / n + 90))
    out.push([cx - ex * r, cz - ez * r])
  }
  return out
}

/**
 * Down the open water west of the near skerry on a broad reach with the wind
 * well abaft the beam, then a turn to starboard onto the berth's own heading,
 * which rounds him up into the wind as he comes to rest. Every point after the
 * first is placed from the berth, so the approach follows wherever it is.
 *
 * The turn is as wide as it is for a reason: it swings the track east of the
 * berth by about `ARRIVE_R`, and the visitor's own sails hide everything right
 * of about -6 degrees from the eye, so a wider turn would be done out of sight.
 */
function arrivalControl(b: Berth): Point[] {
  const c = bowCompass(b.theta)
  const [rx, rz] = compass(c + 90)
  const centre: Point = [b.x + rx * ARRIVE_R, b.z + rz * ARRIVE_R]
  // The straight run must leave the start on the bearing the turn begins on, and
  // where the turn begins depends on that bearing, so settle it by iteration.
  let heading = (Math.atan2(b.x - ARRIVE_FROM[0], -(b.z - ARRIVE_FROM[1])) * 180) / Math.PI
  let start: Point = ARRIVE_FROM
  for (let i = 0; i < 8; i++) {
    const [sx, sz] = compass(heading + 90)
    start = [centre[0] - sx * ARRIVE_R, centre[1] - sz * ARRIVE_R]
    heading = (Math.atan2(start[0] - ARRIVE_FROM[0], -(start[1] - ARRIVE_FROM[1])) * 180) / Math.PI
  }
  const mid: Point = [(ARRIVE_FROM[0] + start[0]) / 2, (ARRIVE_FROM[1] + start[1]) / 2]
  return [ARRIVE_FROM, mid, start, ...turn(start, heading, c, ARRIVE_R, 1).slice(0, -1), [b.x, b.z]]
}

/**
 * Off the berth on the starboard tack. He does not sail round a tight circle:
 * that swings him west, out of the narrow wedge of view the visitor's own sails
 * leave clear. He swings the bow through the wind where he lies, barely moving,
 * with the track already running straight for the gate, a point well inside the
 * wedge 55 m out; the heading catches up with the track over `pivotS` seconds,
 * which is the whole of the tack. Then a long leg north-north-west.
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
  // 1.5 * angle / rate to keep its peak yaw rate at `TACK_RATE`.
  const swing = Math.abs(wrap(-out - b.theta))
  return { points: pts, pivotS: (1.5 * swing) / TACK_RATE }
}

function rigsFor(berth: Berth) {
  const key = `${berth.x},${berth.z},${berth.theta}`
  let pair = rigs.get(key)
  if (!pair) {
    const arrivalTrack = buildTrack(arrivalControl(berth), berth.theta)
    const departure = departureControl(berth)
    const departureTrack = buildTrack(departure.points, berth.theta)
    pair = {
      arrival: { track: arrivalTrack, profile: arrivalProfile(arrivalTrack.length), pivotS: 0 },
      departure: {
        track: departureTrack,
        profile: departureProfile(departureTrack.length, departure.pivotS),
        pivotS: departure.pivotS,
      },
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
  // Arriving, the heading settles onto the berth's own over the last 10 m, which
  // is what rounds him up. Leaving, it swings off it over `pivotS` seconds of
  // the clock rather than of the track, so he can turn without travelling.
  const w = fromEnd ? 1 - smoothstep(0, SETTLE_M, track.length - s) : 1 - smoothstep(0, rig.pivotS, t)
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

/** Where the yacht is `t` seconds into the departure (0..55); see `sampleArrival`. */
export function sampleDeparture(berth: Berth, t: number, out: PathSample): PathSample {
  return sampleRig(rigsFor(berth).departure, berth, t, false, out)
}
