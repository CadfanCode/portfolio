import { AdditiveAnimationBlendMode, AnimationMixer, AnimationUtils, LoopOnce, LoopRepeat } from 'three'
import type { AnimationAction, AnimationClip, Group, Mesh } from 'three'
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
      ditherFade(m, 'solid')
    }
  })

  const mixer = new AnimationMixer(root)
  const actions: FigureRig['actions'] = {}
  for (const clip of clips) {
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

