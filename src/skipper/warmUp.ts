import { HalfFloatType, WebGLRenderTarget } from 'three'
import type { Camera, Group, Mesh, Object3D, Scene, Texture, WebGLRenderer } from 'three'
import { materialsOf, texturesOf } from './dispose'

/** `?perf=1`: log how long each slice of the warm-up blocked the frame. */
const PERF = typeof window !== 'undefined' && new URLSearchParams(window.location.search).get('perf') === '1'

/** A layer nothing else uses, for drawing the yacht's meshes one at a time. */
const WARM_LAYER = 7

const nextFrame = () => new Promise<void>((resolve) => requestAnimationFrame(() => resolve()))

export function timed<T>(label: string, fn: () => T): T {
  if (!PERF) return fn()
  const t0 = performance.now()
  const r = fn()
  console.info(`[skipper-warm] ${label} ${(performance.now() - t0).toFixed(1)}`)
  return r
}

/**
 * Compiles and uploads everything the visit will draw, a slice at a time, so no
 * one frame pays for all of it. Resolves once every slice is done, or as soon as
 * `cancelled` turns true after the slice in hand.
 *
 * The slices are real draws, one mesh a frame into a 1x1 target, not `compileAsync`:
 * measured, calling `compile` on the group stalled a frame for about 60 ms before
 * any program was even linked, and a draw both links the program and uploads the
 * buffers and bone texture in one go. Where the browser has no parallel shader
 * compile a link blocks for as long as the driver takes, and the cure is the same:
 * each block is one mesh long.
 *
 * The draw is made with the real scene's lights, fog and environment, because the
 * program three.js picks depends on them: the mesh goes on its own layer, a camera
 * sees only that layer, and the lights go on it too (a light off the camera's
 * layers is not counted, and the program would be the wrong variant). The target
 * is half-float, like the post stack's own, which three.js keys its programs on,
 * and the shadow maps are left alone because nothing here casts.
 */
export async function warmUp(
  gl: WebGLRenderer,
  camera: Camera,
  scene: Scene,
  group: Group,
  cancelled: () => boolean,
): Promise<void> {
  const target = new WebGLRenderTarget(1, 1, { type: HalfFloatType })
  const meshes: Mesh[] = []
  group.traverse((o) => {
    if ((o as Mesh).isMesh) meshes.push(o as Mesh)
  })
  const wasVisible = meshes.map((m) => m.visible)
  const wasGroup = group.visible
  for (const m of meshes) m.visible = false

  try {
    const lights: Object3D[] = []
    scene.traverse((o) => {
      if ((o as { isLight?: boolean }).isLight) lights.push(o)
    })
    const view = camera.clone()
    view.layers.set(WARM_LAYER)
    const autoUpdate = gl.shadowMap.autoUpdate
    gl.shadowMap.autoUpdate = false
    for (const l of lights) l.layers.enable(WARM_LAYER)
    try {
      for (const mesh of meshes) {
        await nextFrame()
        if (cancelled()) return
        const previous = gl.getRenderTarget()
        mesh.layers.enable(WARM_LAYER)
        mesh.visible = true
        group.visible = true
        gl.setRenderTarget(target)
        timed(`draw ${mesh.name}`, () => gl.render(scene, view))
        gl.setRenderTarget(previous)
        group.visible = false
        mesh.visible = false
        mesh.layers.disable(WARM_LAYER)
      }
    } finally {
      gl.shadowMap.autoUpdate = autoUpdate
      for (const l of lights) l.layers.disable(WARM_LAYER)
    }

    // Textures last and one a frame: a big one is a few milliseconds of upload.
    const textures = new Set<Texture>()
    for (const m of meshes) for (const mat of materialsOf(m)) for (const t of texturesOf(mat)) textures.add(t)
    for (const tex of textures) {
      await nextFrame()
      if (cancelled()) return
      timed('texture', () => gl.initTexture(tex))
    }
  } finally {
    meshes.forEach((m, i) => (m.visible = wasVisible[i]))
    group.visible = wasGroup
    target.dispose()
  }
}
