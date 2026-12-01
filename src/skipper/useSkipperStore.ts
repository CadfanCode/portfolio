import { create } from 'zustand'
import { SKIPPER, pickLine, readMode } from './config'
import type { SkipperLine } from './config'
import { INITIAL, step } from './machine'
import type { SkipperEvent, SkipperState } from './machine'

/**
 * The machine's state as it is right now, stepped every frame by `SkipperMount`.
 * It lives outside zustand because `t` changes sixty times a second and nothing
 * but the scene's own `useFrame` wants it that often; React-facing consumers get
 * the published copy in the store below, which only moves when something they
 * can see does.
 */
let live: SkipperState = INITIAL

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
   * Its `t` and `awayS` are stale by design; read `getLiveSkipper()` for those.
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
  state: INITIAL,
  line: pickLine(SKIPPER.lines, Math.random),
  mode: typeof window === 'undefined' ? 'on' : readMode(window.location.search),
  send: (e) => {
    const next = step(live, e, SKIPPER.timings)
    const prev = live
    live = next
    if (next.phase !== prev.phase || next.seen !== prev.seen || next.farewell !== prev.farewell || next.loaded !== prev.loaded) {
      set({ state: next })
    }
  },
}))
