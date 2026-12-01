import { Suspense } from 'react'
import type { ReactNode } from 'react'
import { useAfterIntro } from './useAfterIntro'
import type { DeferUntil } from './useAfterIntro'

/**
 * Mounts its children once the opening has got far enough, inside a boundary of
 * their own. Anything that suspends on a download that is not essential to the
 * opening shot belongs in one of these: it keeps the load off the boat's
 * critical path *and* keeps the suspense from reaching the world's own
 * boundary in `SceneCanvas`, which would blank the whole scene while it waited.
 * See `useAfterIntro`.
 */
export function AfterIntro({ until, children }: { until?: DeferUntil; children: ReactNode }) {
  const go = useAfterIntro(until)
  if (!go) return null
  return <Suspense fallback={null}>{children}</Suspense>
}
