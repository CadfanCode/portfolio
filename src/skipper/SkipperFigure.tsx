import { useFrame } from '@react-three/fiber'
import { useEffect, useMemo, useRef } from 'react'
import { Quaternion, Vector3 } from 'three'
import type { AnimationAction, Object3D } from 'three'
import { YACHT } from './dims'
import { fadeUniform } from './ditherFade'
import { ONE_SHOTS } from './prepareFigure'
import type { FigureRig } from './prepareFigure'
import { getLiveSkipper } from './useSkipperStore'

/** Cross-fade between clips, in seconds. */
const FADE_S = 0.3
/** Where his feet are in the yacht's frame: the cockpit sole, at the helm. */
const FEET: [number, number, number] = [0, 0.8, YACHT.helmAft]

const MIRROR: [number, number, number] = [-1, 1, 1]

/** The clip the body should be playing: the wave, then the farewell, otherwise his hands on the wheel. */
function bodyClip(): string {
  const s = getLiveSkipper()
  if (s.phase === 'greeting') return 'wave'
  if (s.phase === 'farewell' || s.phase === 'replying') return s.farewell
  return 'steer_idle'
}

/** How much further round he turns toward the visitor than the clips take him, shared down the back. */
const FACING: readonly [bone: string, share: number][] = [
  ['spine_02', 0.15],
  ['spine_03', 0.2],
  ['neck_01', 0.3],
  ['head', 0.35],
]
/** The whole extra turn in radians, while at the wheel and while a clip is already turning him. */
const FACE_IDLE = 1.15
const FACE_CLIP = 0.35
const FACE_RATE = 1.8
const UP = new Vector3(0, 1, 0)
const parentQ = new Quaternion()
const turnQ = new Quaternion()

/** Turns a bone about the figure's own vertical, on top of whatever pose the mixer has just set. */
function turnBone(bone: Object3D, root: Object3D, angle: number): void {
  parentQ.identity()
  for (let n = bone.parent; n && n !== root; n = n.parent) parentQ.premultiply(n.quaternion)
  turnQ.setFromAxisAngle(UP, angle)
  // parent^-1 * turn * parent: the turn as the bone's own parent sees it.
  bone.quaternion.premultiply(parentQ).premultiply(turnQ).premultiply(parentQ.invert())
}

/** Playback bookkeeping, mutated every frame and so kept out of React state. */
type Playback = {
  /** Body clip weights by name. Always summing to 1 once playing, whatever was interrupted. */
  weights: Record<string, number>
  settled: boolean
  last: string
  /** The additive talk's weight, independent of the body's. */
  talk: number
  /** Radians of extra turn toward the visitor right now. */
  face: number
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
  const play = useRef<Playback>({ weights: {}, settled: false, last: '', talk: 0, face: 0 })
  const bones = useMemo(() => FACING.map(([name, share]) => ({ bone: root.getObjectByName(name), share, pose: new Quaternion(), turned: false })), [root])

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

    const phase = getLiveSkipper().phase
    const want = bodyClip()
    if (want !== p.last) {
      p.last = want
      p.settled = false
    }
    blendBody(p, actions, p.settled ? 'steer_idle' : want, dt)

    const talk = actions.talk
    if (talk) {
      const speaking = phase === 'speaking' || phase === 'replying'
      if (speaking && p.talk <= 0) talk.reset().play()
      p.talk = Math.min(1, Math.max(0, p.talk + (speaking ? dt : -dt) / FADE_S))
      if (p.talk > 0) talk.setEffectiveWeight(p.talk)
      else if (talk.isRunning()) talk.stop()
    }

    // The mixer rewrites a bone only when its clip moves it, so the turn is taken off
    // first, or it would pile up frame on frame in a bone that is holding still.
    for (const b of bones) if (b.turned) b.bone?.quaternion.copy(b.pose)
    mixer.update(dt)

    const facing = phase === 'greeting' || phase === 'speaking' || phase === 'waiting' || phase === 'replying' || phase === 'farewell'
    const goal = !facing ? 0 : want !== 'steer_idle' && !p.settled ? FACE_CLIP : FACE_IDLE
    p.face += Math.max(-FACE_RATE * dt, Math.min(FACE_RATE * dt, goal - p.face))
    for (const b of bones) {
      b.turned = p.face > 0
      if (!b.turned || !b.bone) continue
      b.pose.copy(b.bone.quaternion)
      turnBone(b.bone, root, p.face * b.share)
    }
  })

  // Mirrored: the clips were authored to a visitor on his port side, and this one is to
  // starboard. There is no lettering on him to come out backwards.
  return <primitive object={root} position={FEET} scale={MIRROR} />
}
