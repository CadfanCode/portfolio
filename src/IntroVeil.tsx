import { useEffect, useRef, useState } from 'react'
import { bootHold, bootLeave } from './bootProgress'
import { TITLE_FADE_OUT_START } from './scene/introFlight'
import { useSceneStore } from './state/useSceneStore'
import './IntroVeil.css'

/**
 * Matches the CSS transitions' duration plus their 0.15 s delay, so the unmount
 * waits for the fade.
 */
const FADE_MS = 1250

/**
 * A plain DOM veil over the whole page, opaque while `intro === 'pending'`, and
 * the React half of the handover from the boot title.
 *
 * `<Suspense fallback={null}>` around `PortfolioWorld` means the canvas is
 * blank while the boat's GLB downloads. The visitor does not look at the veil
 * for that, though: `index.html` carries a static copy of the title card above
 * it (`#boot`), painted before any script ran, and that is what they read. This
 * component's job is to end it. Once the intro leaves `'pending'` the 3D title
 * is already at full opacity underneath, at the same place and size, so the boot
 * title and the veil dissolve together over it and the eye follows one title
 * turning into the 3D one. Both are then removed; `IntroClouds`' own whiteout
 * quad carries the rest of the descent.
 *
 * `#boot` lives outside `#root` so the page can paint it first, which puts it
 * outside React's reach too: this adds a class to it and removes it by hand,
 * the one place the app touches the DOM that way. The 0.15 s delay on both
 * fades is there so the canvas has certainly drawn a frame of the title before
 * either starts to thin.
 */
export function IntroVeil() {
  const intro = useSceneStore((s) => s.intro)
  const [mounted, setMounted] = useState(true)
  const timeout = useRef<ReturnType<typeof setTimeout>>(undefined)

  useEffect(() => {
    if (intro === 'pending') return
    document.getElementById('boot')?.classList.add('boot-leaving')
    timeout.current = setTimeout(() => {
      document.getElementById('boot')?.remove()
      setMounted(false)
    }, FADE_MS)
    return () => clearTimeout(timeout.current)
  }, [intro])

  // The loading bar outlives the boot title: it fills through the title hold and goes
  // with the title, or at once when the visitor skips ahead.
  useEffect(() => {
    if (intro === 'pending') return
    if (intro !== 'holding') return bootLeave()
    const left = Math.max(TITLE_FADE_OUT_START - useSceneStore.getState().holdHead, 0)
    bootHold(left)
    const id = setTimeout(bootLeave, left * 1000)
    return () => clearTimeout(id)
  }, [intro])

  if (!mounted) return null

  return <div className="intro-veil" style={{ opacity: intro === 'pending' ? 1 : 0 }} />
}
