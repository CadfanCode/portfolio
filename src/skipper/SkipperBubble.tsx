import { Html } from '@react-three/drei'
import { useCallback, useRef } from 'react'
import { Vector3 } from 'three'
import type { Camera, Object3D } from 'three'
import { SKIPPER, lineText } from './config'
import { clampBubble } from './clampBubble'
import { bubbleVisible } from './machine'
import { SkipperMessage } from './SkipperMessage'
import { SkipperSpeaker } from './SkipperSpeaker'
import { useCockpitIdle } from './useCockpitIdle'
import { useSkipperStore } from './useSkipperStore'
import './SkipperBubble.css'

/** Breathing room kept between the balloon and every screen edge, in px. */
const PAD = 12
/** The bottom strip left to the sound toggle, the parrot dock and the book arrows. */
const RESERVE_BOTTOM = 76
/** The phone layout moves the sound toggle to the top-right, so the top needs a strip too. */
const RESERVE_TOP = 76
const PHONE_MAX_W = 640
/** Space between the box's bottom edge and the anchor: the tail's length, less a little overlap. */
const TAIL_GAP = 20
/** Nearest the tail may come to the box's corners, in px: the corner radius plus half the tail. */
const TAIL_MIN = 36

/** The box's size until the first measurement lands: the CSS max-width and a three-line balloon. */
const BOX_GUESS = { w: 280, h: 130 }

// Scratch vectors for `calculatePosition`, which drei runs every frame.
const world = new Vector3()
const view = new Vector3()

/**
 * The balloon, as a drei `<Html>` hung off whatever group it is mounted in.
 * It mounts only while it should be on screen, so a visit that is not at the
 * greeting costs no DOM at all.
 */
export function SkipperBubble() {
  const visible = useSkipperStore((s) => bubbleVisible(s.state, true))
  const idle = useCockpitIdle()
  if (!visible || !idle) return null
  return <Balloon />
}

function Balloon() {
  const line = useSkipperStore((s) => s.line)
  const send = useSkipperStore((s) => s.send)
  const box = useRef<HTMLDivElement | null>(null)
  // Measured once and on resize, never per frame: reading layout in the frame
  // loop would force a reflow sixty times a second.
  const size = useRef({ w: BOX_GUESS.w, h: BOX_GUESS.h })

  // A callback ref, not an effect: drei's `<Html>` renders its children into a
  // separate root, so the element does not exist yet when this component's own
  // effects run and an effect on `box.current` would find nothing to observe.
  const observer = useRef<ResizeObserver | null>(null)
  const setBox = useCallback((el: HTMLDivElement | null) => {
    observer.current?.disconnect()
    observer.current = null
    box.current = el
    if (!el) return
    size.current = { w: el.offsetWidth, h: el.offsetHeight }
    observer.current = new ResizeObserver(() => {
      size.current = { w: el.offsetWidth, h: el.offsetHeight }
    })
    observer.current.observe(el)
  }, [])

  const calculatePosition = useCallback((obj: Object3D, camera: Camera, vp: { width: number; height: number }): [number, number] => {
    world.setFromMatrixPosition(obj.matrixWorld)
    // Camera-space z is negative in front of the lens; projecting a point behind it
    // mirrors it through the screen centre, so the sign has to be read first.
    const behind = view.copy(world).applyMatrix4(camera.matrixWorldInverse).z > 0
    world.project(camera)
    const ax = (world.x * 0.5 + 0.5) * vp.width
    const ay = (-world.y * 0.5 + 0.5) * vp.height
    const top = vp.width <= PHONE_MAX_W ? RESERVE_TOP : 0
    const { w, h } = size.current
    const r = clampBubble(
      { x: ax - w / 2, y: ay - h - TAIL_GAP - top, behind },
      size.current,
      { w: vp.width, h: vp.height - top - RESERVE_BOTTOM },
      PAD,
    )
    // Imperative on purpose: this callback already runs outside React in drei's
    // frame loop, and routing the flag through state would re-render per frame.
    // A box nudged sideways keeps its tail and slides it along the bottom edge; the
    // tail only goes when there is no longer a spot on the box above his head.
    const tail = ax - r.x
    const pointless = behind || tail < TAIL_MIN || tail > w - TAIL_MIN || r.y !== ay - h - TAIL_GAP - top
    box.current?.setAttribute('data-clamped', String(pointless))
    box.current?.style.setProperty('--tail-x', `${tail.toFixed(1)}px`)
    // A fresh tuple each time: drei compares it with the last one by reference
    // to decide whether anything moved.
    return [r.x, r.y + top]
  }, [])

  return (
    <Html
      // The anchor sits above his cap, so the tail tip lands on him.
      calculatePosition={calculatePosition}
      pointerEvents="none"
      occlude={false}
      zIndexRange={[4, 0]}
      // drei hides its element behind the camera by default; this bubble is
      // meant to pin to an edge there instead, so the hook is overridden to a no-op.
      onOcclude={() => undefined}
    >
      <div ref={setBox} className="skipper-bubble" data-clamped="false">
        <SkipperMessage
          text={lineText(line, SKIPPER.locale)}
          link={SKIPPER.link}
          onLink={() => send({ type: 'link' })}
          onClose={() => send({ type: 'close' })}
          speakerButton={<SkipperSpeaker />}
        />
      </div>
    </Html>
  )
}
