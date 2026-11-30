import { lazy, Suspense, useEffect, useState } from 'react'
import { prefersReducedMotion } from '../scene/introFlight'
import { SKIPPER } from './config'
import { SkipperErrorBoundary } from './SkipperErrorBoundary'
import { makeSession } from './session'
import { useCockpitIdle } from './useCockpitIdle'
import { useSkipperStore } from './useSkipperStore'

// Lazy so the balloon's markup and styles are not in the initial bundle for the
// great majority of visitors, who never see this. It must not import
// `SkipperScene` or anything under it.
const SkipperBannerBody = lazy(() => import('./SkipperBannerBody').then((m) => ({ default: m.SkipperBannerBody })))

const session = makeSession(() => sessionStorage)

/**
 * The skipper for visitors who prefer reduced motion: no yacht, no sailing,
 * just his line as a still banner once the cockpit has sat idle. The animated
 * visit in `SkipperMount` refuses these visitors, so the two never overlap.
 */
export function SkipperBanner() {
  const mode = useSkipperStore((s) => s.mode)
  const force = SKIPPER.force || mode === 'force'
  // Decided once at mount, like the visit's own gate: a change of setting mid-page
  // does not conjure him up halfway through.
  const [allowed] = useState(
    () => SKIPPER.enabled && mode !== 'off' && prefersReducedMotion() && (force || !session.seen()),
  )
  return allowed ? <Waiting /> : null
}

function Waiting() {
  const idle = useCockpitIdle()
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
