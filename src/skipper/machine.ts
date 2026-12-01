import type { SkipperTimings } from './config'

/** Where the skipper's visit stands. `gone` is terminal. */
export type Phase = 'idle' | 'loading' | 'approaching' | 'greeting' | 'speaking' | 'waiting' | 'farewell' | 'departing' | 'gone'

/** Which farewell clip plays: `wave` after the link, `salute` after close, `shrug` when ignored. */
export type Farewell = 'shrug' | 'salute' | 'wave'

/** The whole visit. `t` is seconds in the current phase and resets on every phase change. */
export type SkipperState = {
  phase: Phase
  t: number
  /** Seconds a held arrival has waited for the visitor to return to the cockpit. */
  awayS: number
  farewell: Farewell
  /** True once the bubble has shown, so the session gate is only spent on a real greeting. */
  seen: boolean
  /** The models are compiled and uploaded. A load that finishes while the visitor is away waits here. */
  loaded: boolean
}

/** The initial state, before the cockpit has been idle long enough. */
export const INITIAL: SkipperState = { phase: 'idle', t: 0, awayS: 0, farewell: 'shrug', seen: false, loaded: false }

/** One frame's worth of facts about the world. */
export type Tick = {
  type: 'tick'
  dt: number
  idleAtCockpit: boolean
  atOcean: boolean
  weatherOk: boolean
  /** Reading time of the chosen line, which is how long `speaking` lasts. */
  speechS: number
}

/** Everything the machine reacts to. */
export type SkipperEvent = Tick | { type: 'loaded' } | { type: 'failed' } | { type: 'link' } | { type: 'close' }

/** Longest step honoured, so a backgrounded tab cannot skip the whole visit in one frame. */
const MAX_DT = 0.1

/** Fair weather: a calm enough sea and thin enough fog for a small yacht to be seen. */
export function weatherOk(c: { sea: number; fogFill: number }): boolean {
  return c.sea <= 0.8 && c.fogFill <= 0.5
}

/** The bubble shows from the greeting until the farewell, but only while the visitor is at the cockpit. */
export function bubbleVisible(s: SkipperState, idleAtCockpit: boolean): boolean {
  return idleAtCockpit && (s.phase === 'greeting' || s.phase === 'speaking' || s.phase === 'waiting')
}

/** Speech is only voiced while the bubble is up and the line is being read. */
export function voiceAllowed(s: SkipperState, idleAtCockpit: boolean): boolean {
  return idleAtCockpit && s.phase === 'speaking'
}

const to = (s: SkipperState, phase: Phase, extra: Partial<SkipperState> = {}): SkipperState => ({ ...s, ...extra, phase, t: 0 })

/**
 * Pure transition function. A tick allocates one new state object (a visit is a handful of
 * ticks a frame, not worth a mutable-state API); non-tick events that change nothing return `s`.
 */
export function step(s: SkipperState, e: SkipperEvent, timings: SkipperTimings): SkipperState {
  if (s.phase === 'gone') return s
  if (e.type === 'failed') return to(s, 'gone')

  // He only sails in once the visitor is at the cockpit to see it: a load that finishes
  // while they are at the ocean view holds, loaded, until they are back.
  if (e.type === 'loaded') return s.phase === 'loading' && !s.loaded ? { ...s, loaded: true } : s

  if (e.type === 'link' || e.type === 'close') {
    if (s.phase !== 'greeting' && s.phase !== 'speaking' && s.phase !== 'waiting') return s
    return to(s, 'farewell', { farewell: e.type === 'link' ? 'wave' : 'salute' })
  }

  const dt = Math.min(e.dt, MAX_DT)
  const t = s.t + dt

  // Going out to the ocean view ends the visit; the arrival is abandoned where it stands.
  if (e.atOcean && s.phase !== 'idle' && s.phase !== 'loading' && s.phase !== 'departing') return to(s, 'departing')

  switch (s.phase) {
    case 'idle':
      if (!e.idleAtCockpit) return { ...s, t: 0 }
      if (t >= timings.startDelayS && e.weatherOk) return to(s, 'loading')
      return { ...s, t }
    case 'loading':
      return s.loaded && e.idleAtCockpit ? to(s, 'approaching') : s
    case 'approaching':
      if (t < timings.arriveS) return { ...s, t }
      if (e.idleAtCockpit) return to(s, 'greeting', { seen: true })
      // Arrived but nobody is looking: hold alongside rather than greet an empty cockpit.
      if (s.awayS + dt >= timings.awayWaitS) return to(s, 'departing', { seen: false })
      return { ...s, t: timings.arriveS, awayS: s.awayS + dt }
    case 'greeting':
      return t >= timings.greetS ? to(s, 'speaking') : { ...s, t }
    case 'speaking':
      return t >= e.speechS ? to(s, 'waiting') : { ...s, t }
    case 'waiting':
      return t >= timings.holdS ? to(s, 'farewell', { farewell: 'shrug' }) : { ...s, t }
    case 'farewell':
      return t >= timings.farewellS ? to(s, 'departing') : { ...s, t }
    case 'departing':
      return t >= timings.departS ? to(s, 'gone') : { ...s, t }
    default:
      return s
  }
}
