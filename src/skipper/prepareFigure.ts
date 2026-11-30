import {
  AdditiveAnimationBlendMode,
  AnimationMixer,
  AnimationUtils,
  InterpolateLinear,
  LoopOnce,
  LoopRepeat,
  QuaternionKeyframeTrack,
  VectorKeyframeTrack,
} from 'three'
import type { AnimationAction, AnimationClip, Group, KeyframeTrack, Mesh } from 'three'
import { materialsOf } from './dispose'
import { ditherFade } from './ditherFade'

/** The figure's clips as actions on one mixer. A clip the file lacks is simply absent. */
export type FigureRig = {
  root: Group
  mixer: AnimationMixer
  actions: Partial<Record<string, AnimationAction>>
}

/** Materials patched and clips made additive so far: both must happen once per object, however often this runs. */
const patched = new WeakSet<object>()
const additive = new WeakSet<AnimationClip>()

/** The only bones the `talk` clip may move, as rotation tracks. */
const TALK_TRACKS = ['neck_01.quaternion', 'head.quaternion', 'spine_03.quaternion']

/**
 * The exporter writes every track as CUBICSPLINE, which stores an in-tangent, the
 * value and an out-tangent per key, and the Meshopt quaternion filter turns the
 * zero tangents of a rotation into unit quaternions. Played as they are, the
 * tangents fling the body about, and `makeClipAdditive` reads them as keys. The
 * value of each key is all the clip needs, as a plain linear track.
 */
function linearise(clip: AnimationClip): void {
  clip.tracks = clip.tracks.map((t): KeyframeTrack => {
    // The loader assigns this factory to the track itself, flagged, rather than subclassing.
    const factory = (t as unknown as { createInterpolant?: { isInterpolantFactoryMethodGLTFCubicSpline?: boolean } }).createInterpolant
    const spline = factory?.isInterpolantFactoryMethodGLTFCubicSpline === true
    if (!spline) return t
    // A spline track reports three times its real value size.
    const size = t.getValueSize() / 3
    const values = new Float32Array(t.times.length * size)
    for (let i = 0; i < t.times.length; i++) {
      for (let k = 0; k < size; k++) values[i * size + k] = t.values[(i * 3 + 1) * size + k]
    }
    return size === 4
      ? new QuaternionKeyframeTrack(t.name, t.times, values, InterpolateLinear)
      : new VectorKeyframeTrack(t.name, t.times, values, InterpolateLinear)
  })
  // `talk` is authored as a pose of three bones; anything else it carries would drag the body with it.
  if (clip.name === 'talk') clip.tracks = clip.tracks.filter((t) => TALK_TRACKS.includes(t.name))
}

/** The clips that play once and hold their last pose, rather than looping. */
export const ONE_SHOTS = ['wave', 'shrug', 'salute']

/**
 * Readies the loaded skipper: fade shader, no raycasting, and the clips as
 * actions. `talk` is authored as a pose of the neck, head and spine only, so it is
 * made additive against its own first frame and plays on top of whatever the body
 * is doing, rather than replacing it.
 */
export function prepareFigure(root: Group, clips: AnimationClip[]): FigureRig {
  const cached = root.userData.skipperRig as FigureRig | undefined
  if (cached) return cached

  const done = new Set<unknown>()
  root.traverse((o) => {
    const mesh = o as Mesh
    if (!mesh.isMesh) return
    mesh.raycast = () => {}
    mesh.castShadow = false
    mesh.receiveShadow = false
    mesh.renderOrder = -3
    // A skinned mesh's bounds are those of the bind pose, so a posed arm would be culled with it.
    mesh.frustumCulled = false
    for (const m of materialsOf(mesh)) {
      if (done.has(m)) continue
      done.add(m)
      if (patched.has(m)) continue
      patched.add(m)
      ditherFade(m, 'figure')
    }
  })

  const mixer = new AnimationMixer(root)
  const actions: FigureRig['actions'] = {}
  for (const clip of clips) {
    linearise(clip)
    if (clip.name === 'talk' && !additive.has(clip)) {
      additive.add(clip)
      AnimationUtils.makeClipAdditive(clip, 0, clip)
    }
    const action = mixer.clipAction(clip)
    if (clip.name === 'talk') action.blendMode = AdditiveAnimationBlendMode
    if (ONE_SHOTS.includes(clip.name)) {
      action.setLoop(LoopOnce, 1)
      action.clampWhenFinished = true
    } else {
      action.setLoop(LoopRepeat, Infinity)
    }
    actions[clip.name] = action
  }
  const rig = { root, mixer, actions }
  root.userData.skipperRig = rig
  return rig
}

