import type { SkipperTimings } from './config'

/** Where the skipper's visit stands. `gone` is terminal. */
export type Phase = 'loading' | 'alongside' | 'greeting' | 'speaking' | 'waiting' | 'replying' | 'farewell' | 'departing' | 'gone'

/** Which farewell clip plays: `wave` after the link, `salute` after close, `shrug` when ignored. */
export type Farewell = 'shrug' | 'salute' | 'wave'

/** The whole visit. `t` is seconds in the current phase and resets on every phase change. */
export type SkipperState = {
  phase: Phase
  t: number
  farewell: Farewell
  /** True once the bubble has shown, so the session gate is only spent on a real greeting. */
  seen: boolean
}

/** The initial state, while his models load behind the boot title. */
export const INITIAL: SkipperState = { phase: 'loading', t: 0, farewell: 'shrug', seen: false }

/** The state of a page load that gets no visit: switched off, already seen, or reduced motion. */
export const NO_VISIT: SkipperState = { ...INITIAL, phase: 'gone' }

/** One frame's worth of facts about the world. */
export type Tick = {
  type: 'tick'
  dt: number
  /** The visitor is settled on deck or at the outside view with nothing open, so can see and hear him. */
  attending: boolean
  /** Reading time of the chosen line, which is how long `speaking` lasts. */
  speechS: number
}

/** Everything the machine reacts to. */
export type SkipperEvent = Tick | { type: 'loaded' } | { type: 'failed' } | { type: 'link' } | { type: 'close' }

/** Longest step honoured, so a backgrounded tab cannot skip the whole visit in one frame. */
const MAX_DT = 0.1

/** The bubble shows from the greeting until the farewell, but only while the visitor is attending. */
export function bubbleVisible(s: SkipperState, attending: boolean): boolean {
  return attending && (s.phase === 'greeting' || s.phase === 'speaking' || s.phase === 'waiting' || s.phase === 'replying')
}

/** Speech is only voiced while the bubble is up and a line is being read. */
export function voiceAllowed(s: SkipperState, attending: boolean): boolean {
  return attending && (s.phase === 'speaking' || s.phase === 'replying')
}

const to = (s: SkipperState, phase: Phase, extra: Partial<SkipperState> = {}): SkipperState => ({ ...s, ...extra, phase, t: 0 })

/**
 * Pure transition function. A tick allocates one new state object (a visit is a handful of
 * ticks a frame, not worth a mutable-state API); events that change nothing return `s`.
 */
export function step(s: SkipperState, e: SkipperEvent, timings: SkipperTimings): SkipperState {
  if (s.phase === 'gone') return s
  if (e.type === 'failed') return to(s, 'gone')
  if (e.type === 'loaded') return s.phase === 'loading' ? to(s, 'alongside') : s

  if (e.type === 'link' || e.type === 'close') {
    if (s.phase !== 'greeting' && s.phase !== 'speaking' && s.phase !== 'waiting') return s
    return e.type === 'link' ? to(s, 'farewell', { farewell: 'wave' }) : to(s, 'replying', { farewell: 'salute' })
  }

  // Until he has said his piece the visit waits for the visitor: below decks, in a
  // close-up or between stops the clock stands still and he keeps station alongside.
  const waits = s.phase === 'alongside' || s.phase === 'greeting' || s.phase === 'speaking' || s.phase === 'waiting'
  if (s.phase === 'loading' || (waits && !e.attending)) return s

  const t = s.t + Math.min(e.dt, MAX_DT)
  switch (s.phase) {
    case 'alongside':
      return t >= timings.startDelayS ? to(s, 'greeting', { seen: true }) : { ...s, t }
    case 'greeting':
      return t >= timings.greetS ? to(s, 'speaking') : { ...s, t }
    case 'speaking':
      return t >= e.speechS ? to(s, 'waiting') : { ...s, t }
    case 'waiting':
      return t >= timings.holdS ? to(s, 'farewell', { farewell: 'shrug' }) : { ...s, t }
    case 'replying':
      // He salutes as he says it, so there is no farewell left to play.
      return t >= timings.replyS ? to(s, 'departing') : { ...s, t }
    case 'farewell':
      return t >= timings.farewellS ? to(s, 'departing') : { ...s, t }
    case 'departing':
      return t >= timings.departS ? to(s, 'gone') : { ...s, t }
    default:
      return s
  }
}
