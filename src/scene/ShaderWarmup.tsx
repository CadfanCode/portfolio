import { useThree } from '@react-three/fiber'
import { useEffect } from 'react'
import { HalfFloatType, WebGLRenderTarget } from 'three'
import type { Material, Object3D, Texture } from 'three'
import { bootBuilt, bootTextures } from '../bootProgress'
import { skipperSettled } from '../skipper'
import { useSceneStore } from '../state/useSceneStore'

/** Longest the opening may be held for the warm-up before it starts anyway. */
const TIMEOUT_MS = 6000

/** Main-thread time a frame may spend uploading textures, leaving the rest to the page. */
const UPLOAD_BUDGET_MS = 6

/**
 * Every texture the scene's materials hold, by whatever route: a plain slot on
 * the material (`map`, `normalMap`, …) or a `ShaderMaterial` uniform. Skips
 * anything with no pixels yet, and render targets, which are the GPU's own.
 */
function collectTextures(root: Object3D): Texture[] {
  const found = new Set<Texture>()
  const consider = (value: unknown) => {
    const texture = value as Texture | null | undefined
    if (texture?.isTexture && !texture.isRenderTargetTexture && texture.image) found.add(texture)
  }
  const scan = (material: Material) => {
    for (const value of Object.values(material)) consider(value)
    const uniforms = (material as { uniforms?: Record<string, { value: unknown }> }).uniforms
    if (uniforms) for (const uniform of Object.values(uniforms)) consider(uniform.value)
  }
  root.traverse((object) => {
    const material = (object as { material?: Material | Material[] }).material
    if (Array.isArray(material)) material.forEach(scan)
    else if (material) scan(material)
  })
  return [...found]
}

/**
 * Gets the world's GPU work out of the way before the opening flight starts,
 * without freezing the page to do it, then marks the store `ready`.
 *
 * It replaces drei's `<Preload all />`, which does the job by rendering the
 * scene once through a cube camera. That renders every program in turn and
 * links each one synchronously on the main thread, ~670 ms in one block while
 * the boot title is on screen and cannot even animate. Here the programs are
 * compiled with `compileAsync` instead, which hands the linking to the driver's
 * own threads (`KHR_parallel_shader_compile`) and leaves the main thread to
 * build source strings; textures are then uploaded a few at a time, a few
 * milliseconds a frame.
 *
 * `compile` visits every mesh in the scene whether or not it is currently
 * visible or inside the frustum, which is the coverage `Preload` got by
 * flipping `visible` and `frustumCulled` on everything. Lights are the
 * exception — `compile` only counts visible ones, and the program a mesh needs
 * depends on how many there are — so those are deliberately left alone: the
 * programs compiled are the ones the first real frame will ask for.
 *
 * The composer renders the scene into a half-float target, and the program for
 * a material depends on the target it is drawn to (its output colour space and
 * tone mapping), so the compile is done against a 1×1 one of the same type
 * rather than the canvas, or every program would be built twice.
 *
 * Whatever goes wrong — a compile that never resolves, a context that will not
 * give up its textures — `TIMEOUT_MS` starts the intro anyway. The cost is the
 * stutter this exists to prevent, not a page that never opens.
 */
export function ShaderWarmup() {
  const gl = useThree((s) => s.gl)
  const scene = useThree((s) => s.scene)
  const camera = useThree((s) => s.camera)
  const markReady = useSceneStore((s) => s.markReady)

  useEffect(() => {
    let cancelled = false
    let frame = 0
    const finish = () => {
      if (cancelled) return
      cancelled = true
      clearTimeout(timeout)
      cancelAnimationFrame(frame)
      markReady()
    }
    bootBuilt()
    const timeout = setTimeout(finish, TIMEOUT_MS)

    const target = new WebGLRenderTarget(1, 1, { type: HalfFloatType })
    const previous = gl.getRenderTarget()
    let compiled: Promise<unknown>
    gl.setRenderTarget(target)
    try {
      // Everything `compileAsync` does to the renderer happens synchronously,
      // inside this call; only the wait for the links is deferred.
      compiled = gl.compileAsync(scene, camera)
    } finally {
      gl.setRenderTarget(previous)
    }

    compiled
      .catch(() => {})
      .then(() => {
        target.dispose()
        if (cancelled) return
        const queue = collectTextures(scene)
        const total = queue.length
        const step = () => {
          if (cancelled) return
          const until = performance.now() + UPLOAD_BUDGET_MS
          do {
            const texture = queue.pop()
            if (!texture) {
              // The yacht alongside warms itself; it should be there when the clouds part.
              void skipperSettled().then(finish)
              return
            }
            gl.initTexture(texture)
          } while (performance.now() < until)
          bootTextures(total - queue.length, total)
          frame = requestAnimationFrame(step)
        }
        step()
      })

    return () => {
      // StrictMode runs this effect twice in development; the second run
      // starts its own compile and the first must not mark the store ready.
      cancelled = true
      clearTimeout(timeout)
      cancelAnimationFrame(frame)
    }
  }, [gl, scene, camera, markReady])

  return null
}
