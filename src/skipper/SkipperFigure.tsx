import { useFrame } from '@react-three/fiber'
import { useEffect, useRef } from 'react'
import type { AnimationAction } from 'three'
import { YACHT } from './dims'
import { fadeUniform } from './ditherFade'
import { ONE_SHOTS } from './prepareFigure'
import type { FigureRig } from './prepareFigure'
import { getLiveSkipper } from './useSkipperStore'

/** Cross-fade between clips, in seconds. */
const FADE_S = 0.3
/** Where his feet are in the yacht's frame: the cockpit sole, at the helm. */
const FEET: [number, number, number] = [0, 0.8, YACHT.helmAft]

/** The clip the body should be playing: the wave, then the farewell, otherwise his hands on the wheel. */
function bodyClip(): string {
  const s = getLiveSkipper()
  if (s.phase === 'greeting') return 'wave'
  if (s.phase === 'farewell') return s.farewell
  return 'steer_idle'
}

/** Playback bookkeeping, mutated every frame and so kept out of React state. */
type Playback = { current: string; settled: boolean; talking: boolean; last: string }

/** The helmsman: idles at the wheel, waves, talks, and answers the farewell. */
export function SkipperFigure({ rig }: { rig: FigureRig }) {
  const { root, mixer, actions } = rig
  const play = useRef<Playback>({ current: '', settled: false, talking: false, last: '' })

  useEffect(() => {
    // The one-shot is over: hands back on the wheel until the phase moves on.
    const onFinished = (e: { action?: AnimationAction }) => {
      if (ONE_SHOTS.some((n) => actions[n] === e.action)) play.current.settled = true
    }
    mixer.addEventListener('finished', onFinished)
    return () => mixer.removeEventListener('finished', onFinished)
  }, [mixer, actions])

  useFrame((_, delta) => {
    const p = play.current
    if (fadeUniform.value <= 0) return

    const want = bodyClip()
    if (want !== p.last) {
      p.last = want
      p.settled = false
    }
    const target = p.settled ? 'steer_idle' : want
    if (target !== p.current) {
      const next = actions[target]
      if (next) {
        const prev = actions[p.current]
        // The first clip starts at full weight; every later one fades over the one it replaces.
        if (prev) next.reset().fadeIn(FADE_S).play()
        else next.reset().play()
        prev?.fadeOut(FADE_S)
        p.current = target
      }
    }

    const talk = getLiveSkipper().phase === 'speaking'
    if (talk !== p.talking) {
      p.talking = talk
      const action = actions.talk
      if (action) {
        if (talk) action.reset().fadeIn(FADE_S).play()
        else action.fadeOut(FADE_S)
      }
    }

    // Clamped like the sea's and the path's clocks: a hidden tab must not wind him forward.
    mixer.update(Math.min(delta, 0.1))
  })

  return <primitive object={root} position={FEET} />
}
