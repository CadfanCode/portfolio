import { useFrame, useThree } from '@react-three/fiber'
import { useEffect, useRef, useState } from 'react'
import type { Group, Material, Mesh, MeshStandardMaterial, Texture } from 'three'
import { sampleConditions } from '../scene/conditions'
import { sampleHeight } from '../scene/water/waves'
import { heelAngle } from '../scene/wind'
import { SKIPPER } from './config'
import { YACHT } from './dims'
import { berthFor, sampleArrival, sampleDeparture } from './path'
import type { PathSample } from './path'
import { SkipperBubble } from './SkipperBubble'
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

const sample: PathSample = { x: 0, z: 0, theta: 0, speed: 0, fade: 1 }

/** Uploads what the first visible frame would otherwise upload, so it does not hitch. */
function textures(root: Group): Texture[] {
  const found: Texture[] = []
  root.traverse((o) => {
    const mat = (o as Mesh).material as Material | Material[] | undefined
    for (const m of Array.isArray(mat) ? mat : mat ? [mat] : []) {
      const map = (m as MeshStandardMaterial).map
      if (map) found.push(map)
    }
  })
  return found
}

/**
 * The yacht, placeholder box and all, riding the real path and the real sea.
 * Mounted in `worldFrame` so it rocks with the horizon like the other vessels.
 */
export default function SkipperScene() {
  const gl = useThree((s) => s.gl)
  const camera = useThree((s) => s.camera)
  const root = useThree((s) => s.scene)
  const group = useRef<Group>(null)
  const material = useRef<MeshStandardMaterial>(null)
  const send = useSkipperStore((s) => s.send)
  useSkipperVoice()
  // Fixed at load: a phone rotated mid-visit must not make him jump (see `path.ts`).
  const [berth] = useState(() => berthFor(window.innerWidth / window.innerHeight))

  // Last phase and arrival time seen, to tell a visit cut short on the way in
  // from one that left from alongside.
  const lastPhase = useRef(getLiveSkipper().phase)
  const lastArrivalT = useRef(0)
  const cutAtT = useRef<number | null>(null)

  useEffect(() => {
    const g = group.current
    if (!g) return
    let cancelled = false
    // Compiled and uploaded while still invisible, but compile only sees what is
    // visible when it is called, so he is switched on for the call and off again
    // before any frame can draw him.
    g.visible = true
    void gl
      .compileAsync(g, camera, root)
      .then(() => {
        for (const tex of textures(g)) gl.initTexture(tex)
      })
      .catch(() => undefined)
      .then(() => {
        g.visible = false
        if (!cancelled) send({ type: 'loaded' })
      })
    return () => {
      cancelled = true
    }
  }, [gl, camera, root, send])

  useFrame((state) => {
    const g = group.current
    const m = material.current
    if (!g || !m) return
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

    g.visible = fade > 0
    m.opacity = Math.max(fade, 0)

    // The wave clock is the frame clock, the path clock the machine's: a hidden
    // tab pauses his sailing without the sea underneath him jumping.
    const t = state.clock.elapsedTime
    const c = sampleConditions(t)
    const amp = c.seaAmp
    const { x, z, theta } = sample
    const fx = -Math.sin(theta)
    const fz = -Math.cos(theta)
    const rx = Math.cos(theta)
    const rz = -Math.sin(theta)
    const hl = YACHT.loa / 2
    const hb = YACHT.beam / 2
    const hFwd = sampleHeight(x + fx * hl, z + fz * hl, t, amp)
    const hAft = sampleHeight(x - fx * hl, z - fz * hl, t, amp)
    const hRight = sampleHeight(x + rx * hb, z + rz * hb, t, amp)
    const hLeft = sampleHeight(x - rx * hb, z - rz * hb, t, amp)
    const pitch = ((hAft - hFwd) / (2 * hl)) * PITCH_GAIN
    const roll = ((hRight - hLeft) / (2 * hb)) * ROLL_GAIN + heelAngle(c.wind, t) * Math.min(sample.speed / HEEL_SPEED, 1)

    g.position.set(x, sampleHeight(x, z, t, amp), z)
    g.rotation.set(pitch, theta, roll)
  })

  return (
    <group ref={group} visible={false} raycast={() => null}>
      {/* Placeholder hull: the real model replaces this box and nothing else. */}
      <mesh position={[0, 0.5, 0]} raycast={() => null}>
        <boxGeometry args={[YACHT.beam, 1, YACHT.loa]} />
        <meshStandardMaterial ref={material} color="#F5C21E" transparent />
      </mesh>
      {/* Above the helmsman's head, so the balloon's tail lands on him. */}
      <group position={[0, YACHT.headHeight + 0.35, YACHT.helmAft]}>
        <SkipperBubble />
      </group>
    </group>
  )
}
