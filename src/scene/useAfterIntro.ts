import { useEffect, useState } from 'react'
import { useSceneStore } from '../state/useSceneStore'

/**
 * Runs `fn` when the main thread next has nothing better to do, and returns
 * its canceller. `requestIdleCallback` is missing on Safari, where a short
 * timeout does the same job; `timeout` bounds how long a busy page can starve it.
 */
export function whenIdle(fn: () => void, timeout = 1500): () => void {
  if (typeof requestIdleCallback === 'function') {
    const handle = requestIdleCallback(fn, { timeout })
    return () => cancelIdleCallback(handle)
  }
  const handle = setTimeout(fn, 200)
  return () => clearTimeout(handle)
}

/**
 * When deferred content may start. `'title'`: once the boat is in and the title
 * hold has begun, for small things that must already be there when the descent
 * reveals them (the parrot, the traffic). `'landed'`: after the flight, for things
 * nobody can see before then (the cabin's pictures, the About book's photos).
 */
export type DeferUntil = 'title' | 'landed'

/**
 * True from the first idle moment after the opening has reached `until`.
 *
 * Nothing that is not the boat, the sea and the sky should queue behind the
 * boat's own GLB on a slow link, and nothing big should decode on the main thread
 * during the descent.
 *
 * A component that mounts after that point starts as `true`, so only the
 * ones present at boot wait.
 */
export function useAfterIntro(until: DeferUntil = 'landed'): boolean {
  const done = useSceneStore((s) => (until === 'title' ? s.intro !== 'pending' : s.intro === 'done'))
  const [go, setGo] = useState(done)

  useEffect(() => {
    if (!done || go) return
    return whenIdle(() => setGo(true))
  }, [done, go])

  return go
}
