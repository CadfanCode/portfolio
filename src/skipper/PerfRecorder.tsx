import { useFrame, useThree } from '@react-three/fiber'
import { useEffect, useRef } from 'react'
import { useQualityStore } from '../state/useQualityStore'
import { useSceneStore } from '../state/useSceneStore'

/** How long a recording window runs, in seconds of frame time. */
const WINDOW_S = 60
/** Room for 60 s at well over 240 fps; frames past it are still counted but not sorted. */
const CAPACITY = 20_000
/** Frames slower than this are what a visitor reads as a hitch. */
const HITCH_MS = 50

/** `?perfstart=<s>`: extra seconds to wait after the cockpit goes idle before recording. */
const START_DELAY_S = Number(new URLSearchParams(window.location.search).get('perfstart')) || 0

// Preallocated so recording itself never allocates and so cannot add the hitches it measures.
const frameMs = new Float32Array(CAPACITY)

/**
 * Records the frame cost of a run for the benchmark script: median, p95 and worst
 * frame time, hitches, peak draw calls and triangles, and how far `QualityMonitor`
 * moved the DPR (a run where it moved is not comparable with one where it did not).
 * Mounted only under `?perf=1`, and independently of the skipper's own gate, so
 * `?skipper=off&perf=1` is the "before" of the same build.
 */
export function PerfRecorder() {
  const gl = useThree((s) => s.gl)
  const box = useRef<HTMLDivElement | null>(null)
  const frames = useRef(0)
  const elapsedMs = useRef(0)
  const idleS = useRef(0)
  const done = useRef(false)
  const peak = useRef({ calls: 0, tris: 0, dprMin: Infinity, dprMax: 0, worst: 0, over: 0 })

  // The box is built by hand: the recorder renders inside the Canvas, where React
  // elements are three.js objects, and it must stay out of the page's own layout.
  useEffect(() => {
    const el = document.createElement('div')
    el.style.cssText =
      'position:fixed;top:8px;left:8px;z-index:99999;padding:6px 8px;font:12px/1.4 monospace;color:#fff;background:rgba(0,0,0,.7);pointer-events:none;white-space:pre'
    el.textContent = 'perf: waiting for cockpit'
    document.body.appendChild(el)
    box.current = el

    const ctx = gl.getContext()
    const ext = ctx.getExtension('WEBGL_debug_renderer_info')
    console.info(`[skipper-renderer] ${ext ? String(ctx.getParameter(ext.UNMASKED_RENDERER_WEBGL)) : 'unknown'}`)

    // The composer renders several passes a frame and three.js zeroes its counters
    // on every `render` unless told otherwise, so only the last pass would be seen.
    gl.info.autoReset = false
    return () => {
      gl.info.autoReset = true
      el.remove()
    }
  }, [gl])

  // Priority 2 runs after the composer's own priority-1 render. The composer has
  // already taken over rendering, so this does not change R3F's render mode.
  useFrame((_, delta) => {
    const info = gl.info
    const calls = info.render.calls
    const tris = info.render.triangles
    info.reset()
    if (done.current) return

    const s = useSceneStore.getState()
    const idle = s.intro === 'done' && s.scene === 'cockpit' && !s.isTransitioning && s.focus === null && s.activeExhibitId === null
    if (frames.current === 0) {
      if (!idle) return
      idleS.current += delta
      if (idleS.current < START_DELAY_S) return
    }

    if (frames.current === 0 && box.current) box.current.textContent = 'perf: recording'
    const ms = delta * 1000
    const p = peak.current
    if (frames.current < CAPACITY) frameMs[frames.current] = ms
    frames.current += 1
    elapsedMs.current += ms
    if (ms > p.worst) p.worst = ms
    if (ms > HITCH_MS) p.over += 1
    if (calls > p.calls) p.calls = calls
    if (tris > p.tris) p.tris = tris
    const dpr = useQualityStore.getState().dprScale
    if (dpr < p.dprMin) p.dprMin = dpr
    if (dpr > p.dprMax) p.dprMax = dpr

    if (elapsedMs.current < WINDOW_S * 1000) return
    done.current = true
    const n = Math.min(frames.current, CAPACITY)
    const sorted = frameMs.subarray(0, n).sort()
    const result = {
      frames: frames.current,
      medianMs: +sorted[Math.floor(n * 0.5)].toFixed(2),
      p95Ms: +sorted[Math.floor(n * 0.95)].toFixed(2),
      worstMs: +p.worst.toFixed(2),
      over50: p.over,
      maxCalls: p.calls,
      maxTris: p.tris,
      tier: useQualityStore.getState().tier,
      dprMin: p.dprMin,
      dprMax: p.dprMax,
    }
    console.info('[skipper-perf] ' + JSON.stringify(result))
    if (box.current) box.current.textContent = JSON.stringify(result, null, 1)
  }, 2)

  return null
}
