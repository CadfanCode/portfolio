import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { prefersReducedMotion } from '../scene/introFlight'
import { SKIPPER, lineText } from './config'
import { SkipperErrorBoundary } from './SkipperErrorBoundary'
import { useAttending } from './useAttending'
import { FORCED, session, useSkipperStore } from './useSkipperStore'
import { speechSeconds } from './voiceState'

// Lazy so the balloon's markup and styles are not in the initial bundle for the
// great majority of visitors, who never see this. It must not import
// `SkipperScene` or anything under it.
const SkipperBannerBody = lazy(() => import('./SkipperBannerBody').then((m) => ({ default: m.SkipperBannerBody })))

/**
 * The skipper for visitors who prefer reduced motion: no yacht, no sailing,
 * just his line as a still banner once the visitor has settled on deck. The animated
 * visit in `SkipperMount` refuses these visitors, so the two never overlap.
 */
export function SkipperBanner() {
  const mode = useSkipperStore((s) => s.mode)
  // Decided once at mount, like the visit's own gate: a change of setting mid-page
  // does not conjure him up halfway through.
  const [allowed] = useState(
    () => SKIPPER.enabled && mode !== 'off' && prefersReducedMotion() && (FORCED || !session.seen()),
  )
  return allowed ? <Waiting /> : null
}

function Waiting() {
  const idle = useAttending()
  const [ready, setReady] = useState(false)
  const [done, setDone] = useState(false)

  // Idle for the same grace period as the yacht's summons; leaving the cockpit
  // or opening anything starts the wait over.
  useEffect(() => {
    if (!idle) {
      setReady(false)
      return
    }
    const id = setTimeout(() => setReady(true), SKIPPER.timings.startDelayS * 1000)
    return () => clearTimeout(id)
  }, [idle])

  const show = ready && idle && !done
  const line = useSkipperStore((s) => s.line)
  const shown = useRef(false)

  // Shown once: the visitor leaving the cockpit (or anything else hiding it) after it
  // has appeared ends it, rather than having it pop back up on every return.
  useEffect(() => {
    if (show) shown.current = true
    else if (shown.current) setDone(true)
  }, [show])

  // And left to itself it goes after the time he would have taken: the reading time,
  // the hold, and a margin, so it never sits there for good.
  useEffect(() => {
    if (!show) return
    const reading = speechSeconds(lineText(line, SKIPPER.locale), null, SKIPPER.timings)
    const id = setTimeout(() => setDone(true), (reading + SKIPPER.timings.holdS + 10) * 1000)
    return () => clearTimeout(id)
  }, [show, line])
  useEffect(() => {
    if (show) session.mark()
  }, [show])

  if (!show) return null
  return (
    // Without the boundary a failed chunk fetch would unmount the whole portfolio.
    <SkipperErrorBoundary onError={() => setDone(true)}>
      <Suspense fallback={null}>
        <SkipperBannerBody onDone={() => setDone(true)} />
      </Suspense>
    </SkipperErrorBoundary>
  )
}
