import { create } from 'zustand'
import { prefersReducedMotion } from '../scene/introFlight'
import { SKIPPER, pickLine, readMode } from './config'
import type { SkipperLine } from './config'
import { INITIAL, NO_VISIT, step } from './machine'
import type { SkipperEvent, SkipperState } from './machine'
import { makeSession } from './session'

const mode = typeof window === 'undefined' ? 'on' : readMode(window.location.search)

/** The once-per-session memory, shared by the visit and the reduced-motion banner. */
export const session = makeSession(() => sessionStorage)

/** Visits the once-per-session gate does not apply to. */
export const FORCED = SKIPPER.force || mode === 'force'

/**
 * Whether this page load gets the yacht at all, decided once and before anything is
 * fetched, so a visitor who will not see him neither downloads nor waits for him.
 */
export const VISIT_ALLOWED =
  typeof window !== 'undefined' && SKIPPER.enabled && mode !== 'off' && !prefersReducedMotion() && (FORCED || !session.seen())

/**
 * The machine's state as it is right now, stepped every frame by `SkipperMount`.
 * It lives outside zustand because `t` changes sixty times a second and nothing
 * but the scene's own `useFrame` wants it that often; React-facing consumers get
 * the published copy in the store below, which only moves when something they
 * can see does.
 */
let live: SkipperState = VISIT_ALLOWED ? INITIAL : NO_VISIT

/** The live per-frame state, for `useFrame` callbacks. Never subscribe to this; it is not reactive. */
export const getLiveSkipper = (): SkipperState => live

/**
 * The clip's length, once the voice has decoded one. `SkipperMount` keeps the
 * reading-time estimate, and this overrides it, so `speaking` lasts exactly as
 * long as the recording. A module variable like `live`: the machine reads it
 * each frame and nothing renders from it.
 */
let speechOverride: number | null = null

/** Sets, or with null clears, the clip length that overrides the reading-time estimate. */
export const setSpeechS = (s: number | null): void => {
  speechOverride = s
}

/** The clip length override, or null while the estimate stands. */
export const getSpeechS = (): number | null => speechOverride

type SkipperStore = {
  /**
   * The state as of the last *published* change of `phase`, `seen` or `farewell`.
   * Its `t` is stale by design; read `getLiveSkipper()` for that.
   */
  state: SkipperState
  /** The line he will say. Chosen once per page load, so a remount cannot reroll it. */
  line: SkipperLine
  /** `?skipper=` as read at load. */
  mode: 'on' | 'off' | 'force'
  /** Steps the machine, and publishes only if a React-visible field changed. */
  send: (e: SkipperEvent) => void
}

/**
 * The skipper's store. `Math.random` is called here, at module load, and nowhere
 * in the pure modules: `pickLine` takes it injected so it stays testable.
 */
export const useSkipperStore = create<SkipperStore>((set) => ({
  state: live,
  line: pickLine(SKIPPER.lines, Math.random),
  mode,
  send: (e) => {
    const next = step(live, e, SKIPPER.timings)
    const prev = live
    live = next
    if (next.phase !== prev.phase || next.seen !== prev.seen || next.farewell !== prev.farewell) {
      set({ state: next })
    }
  },
}))

/** Resolves once his models are ready to be drawn, or will never be. At once where there is no visit. */
export const skipperSettled = (): Promise<void> =>
  new Promise((resolve) => {
    if (live.phase !== 'loading') return resolve()
    const stop = useSkipperStore.subscribe(({ state }) => {
      if (state.phase === 'loading') return
      stop()
      resolve()
    })
  })
