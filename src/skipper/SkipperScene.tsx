import { useFrame, useThree } from '@react-three/fiber'
import { useGLTF } from '@react-three/drei'
import { use, useEffect, useRef, useState } from 'react'
import { Vector3 } from 'three'
import type { Group } from 'three'
import { useQualityStore } from '../state/useQualityStore'
import { sampleConditions } from '../scene/conditions'
import { sampleHeight } from '../scene/water/waves'
import { WIND_DIR, heelAngle } from '../scene/wind'
import { useSceneStore } from '../state/useSceneStore'
import { MODEL_URLS, pickVariant } from './assets'
import { disposeTree } from './dispose'
import { fadeUniform, figureFillUniform, fillUniform, logoFillUniform } from './ditherFade'
import { YACHT } from './dims'
import { sampleDeparture } from './path'
import type { PathSample } from './path'
import { approach, fitHullPlane, tackOf, TACK_RATE } from './sailing'
import type { HullPlane } from './sailing'
import { SkipperBubble } from './SkipperBubble'
import { prepareFigure } from './prepareFigure'
import { prepareYacht } from './prepareYacht'
import { SkipperFigure } from './SkipperFigure'
import { Yacht } from './Yacht'
import type { Motion } from './Yacht'
import { getLiveSkipper, useSkipperStore } from './useSkipperStore'
import { useSkipperVoice } from './useSkipperVoice'
import { timed, warmUp } from './warmUp'

/**
 * Gains on the raw wave slopes, matching `Traffic.tsx` and `PortfolioWorld.tsx`
 * so he answers the sea by the same amount as everything else afloat.
 */
const PITCH_GAIN = 0.55
const ROLL_GAIN = 0.65
/** How long he takes to dissolve in, when his models arrive too late to be there from the start. */
const APPEAR_S = 2
/**
 * A camera closer than this to the hull's centreline, in metres, and below the masthead
 * is inside the yacht, which is hidden rather than clipped through. The outside view
 * orbits over her rig, which is why height counts.
 */
const CAMERA_CLEARANCE = 2

/** Longest frame step the turn rate is derived from, so a stalled tab does not read as a spin. */
const MAX_DT = 0.1

/** The emissive fill at full daylight; `ditherFade` explains what it is for. */
const FILL = 0.28
const LOGO_FILL = 0.42
const FIGURE_FILL = 0.4

const sample: PathSample = { x: 0, z: 0, theta: 0, speed: 0, fade: 1 }
const motion: Motion = { speed: 0, range: 0, turnRate: 0, tack: 1 }
const plane: HullPlane = { heave: 0, pitch: 0, roll: 0 }

// The sea's clock for `seaAt`, a stable function so the frame loop allocates no closure.
let seaT = 0
let seaAmp = 0
const seaAt = (x: number, z: number): number => sampleHeight(x, z, seaT, seaAmp)
const camLocal = new Vector3()

// Chosen and requested as this module loads, so the models download beside the boat's.
const URLS = MODEL_URLS[pickVariant(useQualityStore.getState().tier, window.matchMedia?.('(pointer: coarse)').matches ?? false)]
// No Draco: the models are Meshopt-compressed, and the Draco decoder is a CDN fetch.
useGLTF.preload(URLS.yacht, false, true)
useGLTF.preload(URLS.skipper, false, true)

let gate: Promise<void> | undefined
/** One promise, resolved on the next animation frame, stable across renders as `use` needs. */
const frameGate = (): Promise<void> => (gate ??= new Promise((resolve) => requestAnimationFrame(() => resolve())))

/**
 * Counts mounts. The models are freed once the scene has really gone, which is
 * told from a StrictMode remount (the same effect unmounted and mounted again at
 * once, and not to find its geometry disposed and its cache entry cleared) by
 * whether a newer mount has started since.
 */
let generation = 0

/**
 * The yacht and its skipper, keeping station alongside on the real sea, then sailing away.
 * Mounted in `worldFrame` so it rocks with the horizon like the other vessels.
 */
export default function SkipperScene() {
  const gl = useThree((s) => s.gl)
  const camera = useThree((s) => s.camera)
  const root = useThree((s) => s.scene)
  const group = useRef<Group>(null)
  const send = useSkipperStore((s) => s.send)
  useSkipperVoice()
  const yachtGltf = useGLTF(URLS.yacht, false, true)
  const [parts] = useState(() => timed('prepareYacht', () => prepareYacht(yachtGltf.scene)))
  // A frame between the two parses, so the one frame does not pay for both.
  use(frameGate())
  const skipperGltf = useGLTF(URLS.skipper, false, true)
  const [rig] = useState(() => timed('prepareFigure', () => prepareFigure(skipperGltf.scene, skipperGltf.animations)))

  const appeared = useRef<number | null>(null)
  const lastTheta = useRef<number | null>(null)
  const tack = useRef<number | null>(null)

  useEffect(() => {
    const g = group.current
    if (!g) return
    const mine = ++generation
    let cancelled = false
    const warm = warmUp(gl, camera, root, g, () => cancelled)
      .catch(() => undefined)
      .then(() => {
        g.visible = false
        if (!cancelled) send({ type: 'loaded' })
      })
    return () => {
      cancelled = true
      // Nothing is freed until the warm-up in hand has stopped using it, and not at all
      // if a remount (StrictMode does this at once) has taken the same models over.
      void warm.then(() => {
        setTimeout(() => {
          if (generation !== mine) return
          disposeTree(parts.root)
          disposeTree(rig.root)
          rig.mixer.stopAllAction()
          rig.mixer.uncacheRoot(rig.root)
          useGLTF.clear(URLS.yacht)
          useGLTF.clear(URLS.skipper)
          fadeUniform.value = 1
        }, 0)
      })
    }
  }, [gl, camera, root, send, parts, rig])

  useFrame((state, delta) => {
    const g = group.current
    if (!g) return
    const live = getLiveSkipper()
    const phase = live.phase

    if (phase === 'loading' || phase === 'gone') {
      g.visible = false
      return
    }

    // Ready before the clouds part, he is simply there. Any later and he would pop into
    // an open view, so he dissolves in instead.
    if (appeared.current === null) {
      const intro = useSceneStore.getState().intro
      appeared.current = intro === 'pending' || intro === 'holding' ? 1 : 0
    }
    appeared.current = Math.min(1, appeared.current + Math.min(delta, MAX_DT) / APPEAR_S)

    sampleDeparture(phase === 'departing' ? live.t : 0, sample)
    const fade = Math.min(sample.fade, appeared.current)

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
    // The same lean as the visitor's own boat, to leeward: the two sail in company, and
    // one of them bolt upright beside the other would look broken.
    const heel = Math.abs(heelAngle(c.wind, t)) * tack.current

    g.position.set(x, plane.heave, z)
    // YXZ so pitch and roll are about the hull's own axes at any heading, not the world's.
    g.rotation.set(plane.pitch, theta, plane.roll + heel, 'YXZ')

    const dTheta = lastTheta.current === null ? 0 : Math.atan2(Math.sin(theta - lastTheta.current), Math.cos(theta - lastTheta.current))
    lastTheta.current = theta
    motion.speed = sample.speed
    motion.range = Math.hypot(x, z)
    motion.turnRate = dTheta / Math.max(Math.min(delta, MAX_DT), 1e-3)

    g.worldToLocal(camLocal.copy(camera.position))
    const along = Math.max(Math.abs(camLocal.z) - hl, 0)
    const aboard = camLocal.y < YACHT.mastTop && Math.hypot(camLocal.x, along) < CAMERA_CLEARANCE
    g.visible = fadeUniform.value > 0 && !aboard
  })

  return (
    <group ref={group} visible={false} raycast={() => null}>
      <Yacht parts={parts} motion={motion} />
      <SkipperFigure rig={rig} />
      {/* Above his raised hand, so the balloon does not hide the wave. */}
      <group position={[0, YACHT.headHeight + 0.7, YACHT.helmAft]}>
        <SkipperBubble />
      </group>
    </group>
  )
}
