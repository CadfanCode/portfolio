import { useFrame } from '@react-three/fiber'
import { lazy, Suspense, useEffect, useMemo, useRef, useState } from 'react'
import { prefersReducedMotion } from '../scene/introFlight'
import { sampleConditions } from '../scene/conditions'
import { useSceneStore } from '../state/useSceneStore'
import { SKIPPER, lineText } from './config'
import { weatherOk } from './machine'
import type { Tick } from './machine'
import { SkipperErrorBoundary } from './SkipperErrorBoundary'
import { makeSession } from './session'
import { speechSeconds } from './voiceState'
import { getSpeechS, useSkipperStore } from './useSkipperStore'

// Lazy so that neither the yacht, its path nor the recorder is fetched before
// they are needed. `path.ts` is reached only through `SkipperScene`, which is
// what keeps it out of the initial chunk.
const SkipperScene = lazy(() => import('./SkipperScene'))
const PerfRecorder = lazy(() => import('./PerfRecorder').then((m) => ({ default: m.PerfRecorder })))

/** `?perf=1`: frame-time recording and phase logging for the benchmark script. */
const PERF = typeof window !== 'undefined' && new URLSearchParams(window.location.search).get('perf') === '1'

/** How long a load may hang before the visit is quietly abandoned. */
const LOAD_TIMEOUT_MS = 30_000
/** How often weather is looked up. Twice a second is plenty for a front that takes minutes to move. */
const WEATHER_POLL_MS = 500

const session = makeSession(() => sessionStorage)

// One tick object, mutated every frame: the machine only reads it, and a fresh
// literal sixty times a second is pointless garbage.
const tick: Tick = { type: 'tick', dt: 0, idleAtCockpit: false, atOcean: false, weatherOk: false, speechS: 0 }

/**
 * Summons the skipper when the cockpit has sat idle, and hosts his scene. Kept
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
      <Visit />
    </>
  )
}

function Visit() {
  const mode = useSkipperStore((s) => s.mode)
  const force = SKIPPER.force || mode === 'force'
  // Decided once at mount: a visit already seen this session must not start.
  const [allowed] = useState(
    () => SKIPPER.enabled && mode !== 'off' && !prefersReducedMotion() && (force || !session.seen()),
  )
  return allowed ? <Running force={force} /> : null
}

function Running({ force }: { force: boolean }) {
  const phase = useSkipperStore((s) => s.state.phase)
  const seen = useSkipperStore((s) => s.state.seen)
  const line = useSkipperStore((s) => s.line)
  const send = useSkipperStore((s) => s.send)

  // Reading time of the line. The lazy voice code overrides it with the clip's own
  // length once decoded (`setSpeechS`), which is read per frame below.
  const speechS = useMemo(() => speechSeconds(lineText(line, SKIPPER.locale), null, SKIPPER.timings), [line])

  const clock = useRef(0)
  const weather = useRef(force)

  // Weather is looked up off the frame loop: `sampleConditions` hands back one
  // shared object and re-resolves whenever its time argument changes, so calling it
  // at two times a frame would thrash its cache. Only the verdict is kept, and only
  // while the machine is still deciding whether to start.
  useEffect(() => {
    if (force || phase !== 'idle') return
    const look = () => {
      const now = weatherOk(sampleConditions(clock.current))
      const later = weatherOk(sampleConditions(clock.current + SKIPPER.timings.arriveS))
      weather.current = now && later
    }
    look()
    const id = setInterval(look, WEATHER_POLL_MS)
    return () => clearInterval(id)
  }, [force, phase])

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

  useFrame((state, delta) => {
    clock.current = state.clock.elapsedTime
    const s = useSceneStore.getState()
    tick.dt = delta
    tick.idleAtCockpit =
      s.intro === 'done' && s.scene === 'cockpit' && !s.isTransitioning && s.focus === null && s.activeExhibitId === null
    tick.atOcean = s.scene === 'ocean' && s.intro === 'done'
    tick.weatherOk = weather.current
    tick.speechS = getSpeechS() ?? speechS
    send(tick)
  })

  // `gone` unmounts the scene, which disposes everything it built.
  if (phase === 'idle' || phase === 'gone') return null
  return (
    <SkipperErrorBoundary onError={() => send({ type: 'failed' })}>
      <Suspense fallback={null}>
        <SkipperScene />
      </Suspense>
    </SkipperErrorBoundary>
  )
}
