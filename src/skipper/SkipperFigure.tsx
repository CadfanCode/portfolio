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
type Playback = {
  /** Body clip weights by name. Always summing to 1 once playing, whatever was interrupted. */
  weights: Record<string, number>
  settled: boolean
  last: string
  /** The additive talk's weight, independent of the body's. */
  talk: number
}

/**
 * Blends the body by hand rather than with `fadeIn`/`fadeOut`. Three's fades are
 * per action and unaware of each other, so a clip interrupted mid-fade leaves the
 * weights summing to less than one and the body sags toward the bind pose.
 */
function blendBody(p: Playback, actions: FigureRig['actions'], target: string, dt: number): void {
  const next = actions[target]
  if (!next) return
  const w = p.weights
  const first = Object.keys(w).length === 0
  if (first) {
    w[target] = 1
    next.reset().play()
  } else {
    if (!(target in w) || (w[target] ?? 0) <= 0) {
      // Starting (or restarting) a clip: from its first frame, at no weight.
      next.reset().play()
      w[target] = 0
    }
    w[target] = Math.min(1, (w[target] ?? 0) + dt / FADE_S)
    let others = 0
    for (const k in w) if (k !== target) others += w[k] ?? 0
    const room = 1 - w[target]
    for (const k in w) if (k !== target) w[k] = others > 0 ? ((w[k] ?? 0) * room) / others : 0
    if (others <= 0 && room > 0) w[target] = 1
  }
  for (const k in w) actions[k]?.setEffectiveWeight(w[k] ?? 0)
}

/** The helmsman: idles at the wheel, waves, talks, and answers the farewell. */
export function SkipperFigure({ rig }: { rig: FigureRig }) {
  const { root, mixer, actions } = rig
  const play = useRef<Playback>({ weights: {}, settled: false, last: '', talk: 0 })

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
    // Clamped like the sea's and the path's clocks: a hidden tab must not wind him forward.
    const dt = Math.min(delta, 0.1)

    const want = bodyClip()
    if (want !== p.last) {
      p.last = want
      p.settled = false
    }
    blendBody(p, actions, p.settled ? 'steer_idle' : want, dt)

    const talk = actions.talk
    if (talk) {
      const speaking = getLiveSkipper().phase === 'speaking'
      if (speaking && p.talk <= 0) talk.reset().play()
      p.talk = Math.min(1, Math.max(0, p.talk + (speaking ? dt : -dt) / FADE_S))
      if (p.talk > 0) talk.setEffectiveWeight(p.talk)
      else if (talk.isRunning()) talk.stop()
    }

    mixer.update(dt)
  })

  return <primitive object={root} position={FEET} />
}
