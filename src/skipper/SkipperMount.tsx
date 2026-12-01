import { useFrame } from '@react-three/fiber'
import { lazy, Suspense, useEffect, useMemo } from 'react'
import { useSceneStore } from '../state/useSceneStore'
import { SKIPPER, lineText } from './config'
import type { Tick } from './machine'
import { SkipperErrorBoundary } from './SkipperErrorBoundary'
import { isAttending } from './useAttending'
import { speechSeconds } from './voiceState'
import { VISIT_ALLOWED, getLiveSkipper, getSpeechS, session, useSkipperStore } from './useSkipperStore'

// Lazy so a visitor who gets no visit fetches none of it. One who does starts on it
// now, alongside the boat rather than behind it: he is there when the sea comes into view.
const loadScene = () => import('./SkipperScene')
if (VISIT_ALLOWED) loadScene().catch(() => undefined)
const SkipperScene = lazy(loadScene)
const PerfRecorder = lazy(() => import('./PerfRecorder').then((m) => ({ default: m.PerfRecorder })))

/** `?perf=1`: frame-time recording and phase logging for the benchmark script. */
const PERF = typeof window !== 'undefined' && new URLSearchParams(window.location.search).get('perf') === '1'

/** Frames longer than this are logged under `?perf=1`, in seconds. */
const HITCH_S = 0.04
/** How long a load may hang before the visit is quietly abandoned. */
const LOAD_TIMEOUT_MS = 30_000
// One tick object, mutated every frame: the machine only reads it, and a fresh
// literal sixty times a second is pointless garbage.
const tick: Tick = { type: 'tick', dt: 0, attending: false, speechS: 0 }

/**
 * Runs the skipper's visit and hosts his scene. Kept
 * small on purpose: it is in the initial bundle, and everything heavy hangs off
 * the lazy imports above.
 */
export function SkipperMount() {
  return (
    <>
      {PERF && (
        // Outside the visit's gate so `?skipper=off&perf=1` records the "before" of the same build.
        <Suspense fallback={null}>
          <PerfRecorder />
        </Suspense>
      )}
      {VISIT_ALLOWED && <Visit />}
    </>
  )
}

function Visit() {
  const phase = useSkipperStore((s) => s.state.phase)
  const seen = useSkipperStore((s) => s.state.seen)
  const line = useSkipperStore((s) => s.line)
  const send = useSkipperStore((s) => s.send)

  // Reading time of the line. The lazy voice code overrides it with the clip's own
  // length once decoded (`setSpeechS`), which is read per frame below.
  const speechS = useMemo(() => speechSeconds(lineText(line, SKIPPER.locale), null, SKIPPER.timings), [line])

  useEffect(() => {
    if (seen) session.mark()
  }, [seen])

  useEffect(() => {
    if (PERF) console.info(`[skipper-phase] ${phase} ${(performance.now() / 1000).toFixed(1)}`)
  }, [phase])

  useEffect(() => {
    if (phase !== 'loading') return
    const id = setTimeout(() => send({ type: 'failed' }), LOAD_TIMEOUT_MS)
    return () => clearTimeout(id)
  }, [phase, send])

  useFrame((_, delta) => {
    // A frame the visitor would feel, with the phase it landed in, to find what loading costs.
    if (PERF && delta > HITCH_S) {
      const live = getLiveSkipper()
      console.info(`[skipper-hitch] ${(delta * 1000).toFixed(0)} ${live.phase} ${live.t.toFixed(2)}`)
    }
    tick.dt = delta
    tick.attending = isAttending(useSceneStore.getState())
    tick.speechS = getSpeechS() ?? speechS
    send(tick)
  })

  // `gone` unmounts the scene, which disposes everything it built.
  if (phase === 'gone') return null
  return (
    <SkipperErrorBoundary onError={() => send({ type: 'failed' })}>
      <Suspense fallback={null}>
        <SkipperScene />
      </Suspense>
    </SkipperErrorBoundary>
  )
}
