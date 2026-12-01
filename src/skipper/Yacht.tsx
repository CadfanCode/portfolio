import { useFrame } from '@react-three/fiber'
import { useRef } from 'react'
import { Quaternion, Vector3 } from 'three'
import type { Group, Object3D } from 'three'
import { useQualityStore } from '../state/useQualityStore'
import { Wake } from '../scene/traffic/Wake'
import { YACHT } from './dims'
import { fadeUniform } from './ditherFade'
import { luffOf, sideOf } from './sailing'
import { sailUniforms } from './sailMaterial'

/** What the path says about the yacht's motion this frame, written by `SkipperScene`. */
export type Motion = {
  /** Metres per second. */
  speed: number
  /** Metres from the visitor's own boat. */
  range: number
  /** Heading change in radians per second, positive turning to port. */
  turnRate: number
  /** The smoothed tack, -1 to 1: +1 is the wind on the starboard side and the sails out to port. */
  tack: number
}

/** The model's parts the app moves, found once at load. */
export type YachtParts = {
  root: Group
  wheel: Object3D | null
  /** The wheel's authored tilt, which the spin is applied on top of. */
  wheelBase: Quaternion
  lid: Object3D | null
  /** The boom swings across with the sails. Absent from a model without one. */
  boom: Object3D | null
}

/** Wheel turned per radian-per-second of heading change, in radians. A helmsman cranks well past the rudder. */
const WHEEL_PER_TURN = 9
/** The wheel's slow idle correction, radians and rad/s. */
const WHEEL_IDLE_AMP = 0.25
const WHEEL_IDLE_RATE = 0.5
/** Seconds the wheel takes to catch up with where the helm wants it. */
const WHEEL_LAG_S = 0.4
/** The speed above which the wake is drawn. */
const WAKE_MIN_SPEED = 0.5
/** Metres from the visitor below which it is not: up close the flat plane reads as a plank on the waves. */
const WAKE_MIN_RANGE = 50

const AXLE = new Vector3(0, 0, 1)
const spin = new Quaternion()

/**
 * The yacht itself: the loaded hull and rig, its spinning wheel, fluttering sails
 * and wake. Its fade, motion and position are the parent's.
 */
export function Yacht({ parts, motion }: { parts: YachtParts; motion: Motion }) {
  const wakes = useQualityStore((s) => s.settings.traffic.wakes)
  const wake = useRef<Group>(null)
  const wheelAngle = useRef(0)

  useFrame((state, delta) => {
    const dt = Math.min(delta, 0.1)
    const t = state.clock.elapsedTime

    sailUniforms.uTime.value = t
    // Full and quiet with the wind on a side; head to wind, everything shakes.
    sailUniforms.uAmp.value = 0.04 * (1 + 4 * luffOf(motion.tack))
    const side = sideOf(motion.tack)
    sailUniforms.uSide.value = side
    if (parts.boom) parts.boom.scale.x = side

    // The sea is left out of the cockpit by the lid, which is meaningless once the
    // hull is only half there: it would punch a hole in the water.
    if (parts.lid) parts.lid.visible = fadeUniform.value >= 1
    if (wake.current) wake.current.visible = wakes && motion.speed > WAKE_MIN_SPEED && motion.range > WAKE_MIN_RANGE

    if (parts.wheel) {
      const want = WHEEL_IDLE_AMP * Math.sin(t * WHEEL_IDLE_RATE) + motion.turnRate * WHEEL_PER_TURN
      wheelAngle.current += (want - wheelAngle.current) * Math.min(dt / WHEEL_LAG_S, 1)
      // Imperative on purpose: the node comes out of the loader, not from JSX, and its
      // spin is rewritten every frame from the authored tilt.
      parts.wheel.quaternion.copy(parts.wheelBase).multiply(spin.setFromAxisAngle(AXLE, wheelAngle.current))
    }
  })

  return (
    <>
      <primitive object={parts.root} />
      <group ref={wake} visible={false}>
        <Wake lengthM={YACHT.loa} />
      </group>
    </>
  )
}
