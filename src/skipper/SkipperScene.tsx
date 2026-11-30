import { useFrame, useThree } from '@react-three/fiber'
import { useGLTF } from '@react-three/drei'
import { useEffect, useRef, useState } from 'react'
import { HalfFloatType, Vector3, WebGLRenderTarget } from 'three'
import type { Group, Mesh } from 'three'
import { useQualityStore } from '../state/useQualityStore'
import { sampleConditions } from '../scene/conditions'
import { sampleHeight } from '../scene/water/waves'
import { WIND_DIR, heelAngle } from '../scene/wind'
import { MODEL_URLS, pickVariant } from './assets'
import { SKIPPER } from './config'
import { disposeTree, materialsOf, texturesOf } from './dispose'
import { fadeUniform, figureFillUniform, fillUniform, logoFillUniform } from './ditherFade'
import { YACHT } from './dims'
import { berthFor, sampleArrival, sampleDeparture } from './path'
import type { PathSample } from './path'
import { approach, fitHullPlane, heelFor, tackOf, TACK_RATE } from './sailing'
import type { HullPlane } from './sailing'
import { SkipperBubble } from './SkipperBubble'
import { prepareFigure } from './prepareFigure'
import { prepareYacht } from './prepareYacht'
import { SkipperFigure } from './SkipperFigure'
import { Yacht } from './Yacht'
import type { Motion } from './Yacht'
import { getLiveSkipper, useSkipperStore } from './useSkipperStore'
import { useSkipperVoice } from './useSkipperVoice'

/**
 * Gains on the raw wave slopes, matching `Traffic.tsx` and `PortfolioWorld.tsx`
 * so he answers the sea by the same amount as everything else afloat.
 */
const PITCH_GAIN = 0.55
const ROLL_GAIN = 0.65
/** The path's near-berth speed ceiling, which is what a full heel is authored against. */
const HEEL_SPEED = 3.7
/** How long a visit cut short mid-approach takes to dissolve while it keeps sailing. */
const CUT_FADE_S = 3

/** Closer than this to the hull's centreline, in metres, and the yacht is hidden rather than clipped through. */
const CAMERA_CLEARANCE = 4
/** Longest frame step the turn rate is derived from, so a stalled tab does not read as a spin. */
const MAX_DT = 0.1

/** The emissive fill at full daylight; `ditherFade` explains what it is for. */
const FILL = 0.28
const LOGO_FILL = 0.42
const FIGURE_FILL = 0.4

const sample: PathSample = { x: 0, z: 0, theta: 0, speed: 0, fade: 1 }
const motion: Motion = { speed: 0, turnRate: 0, tack: 1 }
const plane: HullPlane = { heave: 0, pitch: 0, roll: 0 }

// The sea's clock for `seaAt`, a stable function so the frame loop allocates no closure.
let seaT = 0
let seaAmp = 0
const seaAt = (x: number, z: number): number => sampleHeight(x, z, seaT, seaAmp)
const camLocal = new Vector3()

/**
 * Frees the models once the scene has really gone. Deferred a tick and cancelled
 * by a remount, because StrictMode unmounts and remounts the same effect at once
 * and must not find its geometry disposed and its cache entry cleared.
 */
let pendingDispose: ReturnType<typeof setTimeout> | undefined

/**
 * The yacht and its skipper, riding the real path and the real sea.
 * Mounted in `worldFrame` so it rocks with the horizon like the other vessels.
 */
export default function SkipperScene() {
  const gl = useThree((s) => s.gl)
  const camera = useThree((s) => s.camera)
  const root = useThree((s) => s.scene)
  const group = useRef<Group>(null)
  const send = useSkipperStore((s) => s.send)
  useSkipperVoice()
  // Fixed at load: a phone rotated mid-visit must not make him jump (see `path.ts`).
  const [berth] = useState(() => berthFor(window.innerWidth / window.innerHeight))
  const [urls] = useState(
    () =>
      MODEL_URLS[
        pickVariant(useQualityStore.getState().tier, window.matchMedia?.('(pointer: coarse)').matches ?? false)
      ],
  )

  // No Draco: the models are Meshopt-compressed, and the Draco decoder is a CDN fetch.
  const yachtGltf = useGLTF(urls.yacht, false, true)
  const skipperGltf = useGLTF(urls.skipper, false, true)
  const [parts] = useState(() => prepareYacht(yachtGltf.scene))
  const [rig] = useState(() => prepareFigure(skipperGltf.scene, skipperGltf.animations))

  // Last phase and arrival time seen, to tell a visit cut short on the way in
  // from one that left from alongside.
  const lastPhase = useRef(getLiveSkipper().phase)
  const lastArrivalT = useRef(0)
  const cutAtT = useRef<number | null>(null)
  const lastTheta = useRef<number | null>(null)
  const tack = useRef<number | null>(null)

  useEffect(() => {
    const g = group.current
    if (!g) return
    clearTimeout(pendingDispose)
    let cancelled = false
    const target = new WebGLRenderTarget(1, 1, { type: HalfFloatType })
    // Compiled and uploaded while still invisible, but compile only sees what is
    // visible when it is called, so he is switched on for the call and off again
    // before any frame can draw him.
    g.visible = true
    // The post stack draws into an offscreen half-float target with tone mapping
    // left to its own pass, and three.js keys its programs on that: compiled against
    // the canvas they would be the wrong variants and the first real frame would
    // compile again. compileAsync starts its compiles synchronously, so the target
    // only needs to be current for the call itself.
    const previous = gl.getRenderTarget()
    gl.setRenderTarget(target)
    const compiled = gl.compileAsync(g, camera, root)
    gl.setRenderTarget(previous)
    void compiled
      .then(() => {
        g.traverse((o) => {
          const mesh = o as Mesh
          if (!mesh.isMesh) return
          for (const m of materialsOf(mesh)) for (const tex of texturesOf(m)) gl.initTexture(tex)
        })
      })
      .catch(() => undefined)
      .then(() => {
        g.visible = false
        target.dispose()
        if (!cancelled) send({ type: 'loaded' })
      })
    return () => {
      cancelled = true
      pendingDispose = setTimeout(() => {
        disposeTree(parts.root)
        disposeTree(rig.root)
        rig.mixer.stopAllAction()
        rig.mixer.uncacheRoot(rig.root)
        useGLTF.clear(urls.yacht)
        useGLTF.clear(urls.skipper)
        fadeUniform.value = 1
      }, 0)
    }
  }, [gl, camera, root, send, parts, rig, urls])

  useFrame((state, delta) => {
    const g = group.current
    if (!g) return
    const live = getLiveSkipper()
    const phase = live.phase

    if (phase === 'loading' || phase === 'idle' || phase === 'gone') {
      g.visible = false
      return
    }

    if (phase === 'approaching') lastArrivalT.current = live.t
    if (phase === 'departing' && lastPhase.current === 'approaching' && lastArrivalT.current < SKIPPER.timings.arriveS) {
      cutAtT.current = lastArrivalT.current
    }
    lastPhase.current = phase

    let fade: number
    if (phase === 'departing' && cutAtT.current === null) {
      sampleDeparture(berth, live.t, sample)
      fade = sample.fade
    } else if (cutAtT.current !== null) {
      // Cut short: keep sailing the arrival from where he was and dissolve over a few seconds.
      sampleArrival(berth, cutAtT.current + live.t, sample)
      fade = Math.min(sample.fade, 1 - live.t / CUT_FADE_S)
    } else {
      // Alongside, from the greeting on: the arrival's last sample, held.
      sampleArrival(berth, phase === 'approaching' ? live.t : SKIPPER.timings.arriveS, sample)
      fade = sample.fade
    }

    fadeUniform.value = Math.max(fade, 0)

    // The wave clock is the frame clock, the path clock the machine's: a hidden
    // tab pauses his sailing without the sea underneath him jumping.
    const t = state.clock.elapsedTime
    const c = sampleConditions(t)
    const amp = c.seaAmp
    const daylight = Math.min(Math.max(c.sunIntensity / 2.6, 0.35), 1)
    fillUniform.value = FILL * daylight
    logoFillUniform.value = LOGO_FILL * daylight
    figureFillUniform.value = FIGURE_FILL * daylight
    const { x, z, theta } = sample
    const hl = YACHT.loa / 2
    const hb = YACHT.beam / 2
    seaT = t
    seaAmp = amp
    fitHullPlane(seaAt, x, z, theta, hl, hb, PITCH_GAIN, ROLL_GAIN, plane)

    // The wind's side swings the sails and the heel with it, rate-limited so a gybe
    // is a swing across rather than a pop. The first frame takes the side as it is.
    const dtc = Math.min(delta, MAX_DT)
    const wantTack = tackOf(theta, WIND_DIR)
    tack.current = tack.current === null ? wantTack : approach(tack.current, wantTack, TACK_RATE, dtc)
    motion.tack = tack.current
    const heel = heelFor(heelAngle(c.wind, t), tack.current, sample.speed, HEEL_SPEED)

    g.position.set(x, plane.heave, z)
    // YXZ so pitch and roll are about the hull's own axes at any heading, not the world's.
    g.rotation.set(plane.pitch, theta, plane.roll + heel, 'YXZ')

    const dTheta = lastTheta.current === null ? 0 : Math.atan2(Math.sin(theta - lastTheta.current), Math.cos(theta - lastTheta.current))
    lastTheta.current = theta
    motion.speed = sample.speed
    motion.turnRate = dTheta / Math.max(Math.min(delta, MAX_DT), 1e-3)

    // Hidden rather than clipped through when the camera is at his rail, along the
    // hull's centreline: nearer than the clearance to the line from bow to stern.
    g.worldToLocal(camLocal.copy(camera.position))
    const along = Math.max(Math.abs(camLocal.z) - hl, 0)
    g.visible = fadeUniform.value > 0 && Math.hypot(camLocal.x, along) > CAMERA_CLEARANCE
  })

  return (
    <group ref={group} visible={false} raycast={() => null}>
      <Yacht parts={parts} motion={motion} />
      <SkipperFigure rig={rig} />
      {/* Above the helmsman's head, so the balloon's tail lands on him. */}
      <group position={[0, YACHT.headHeight + 0.35, YACHT.helmAft]}>
        <SkipperBubble />
      </group>
    </group>
  )
}
