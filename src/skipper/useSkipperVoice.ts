import { useEffect, useRef } from 'react'
import { create } from 'zustand'
import { getSoundscape } from '../scene/audio/engine'
import { useAudioStore } from '../state/useAudioStore'
import { bubbleVisible, voiceAllowed } from './machine'
import { createVoice, clipUrl } from './voice'
import type { Voice } from './voice'
import { useAttending } from './useAttending'
import { SKIPPER } from './config'
import { setSpeechS, useSkipperStore } from './useSkipperStore'

/** What the speaker button needs to know, published by `useSkipperVoice` for the bubble to read. */
type VoiceUi = {
  /** A clip decoded and ready. False for no recording, a failed fetch or a failed decode alike. */
  hasClip: boolean
  /** Whether the shared context is running right now. */
  running: boolean
  /** The tap handler: resumes the context if need be, then plays. */
  play: () => void
}

/** The voice's UI state. A store because the button sits inside drei's `<Html>`, far from the hook. */
export const useVoiceUi = create<VoiceUi>(() => ({ hasClip: false, running: false, play: () => undefined }))

/**
 * Runs the skipper's voice for the lifetime of the scene: fetches the clip once
 * the visit is under way, autoplays it once on entering `speaking` if the browser
 * already lets audio run, and fades it whenever the bubble goes away.
 *
 * It never creates an AudioContext. Where `getSoundscape()` has none, the
 * skipper is simply silent.
 */
export function useSkipperVoice(): void {
  const state = useSkipperStore((s) => s.state)
  const phase = state.phase
  const lineId = useSkipperStore((s) => s.line.id)
  const idle = useAttending()
  const enabled = useAudioStore((s) => s.enabled)

  const voice = useRef<Voice | null>(null)
  const loaded = useRef(false)
  const autoplayed = useRef(false)
  // Read by the tap handler, which outlives the render that made it.
  const live = useRef({ phase, idle, enabled })
  live.current = { phase, idle, enabled }

  const started = phase !== 'gone'

  // Fetch and decode begin with the visit, in parallel with the loading, so nothing is held up and the clip is ready before it is wanted.
  useEffect(() => {
    if (!started || voice.current) return
    const ctx = getSoundscape()?.context
    const url = clipUrl(lineId)
    if (!ctx || !url) return
    const v = createVoice(ctx, url)
    voice.current = v
    let cancelled = false

    const tap = () => {
      void (async () => {
        // The tap is the gesture the browser wanted, so this is the one place a
        // suspended context may be resumed.
        if (ctx.state === 'suspended') await ctx.resume().catch(() => undefined)
        const l = live.current
        if (cancelled || !loaded.current || !l.enabled || ctx.state !== 'running') return
        if (!bubbleVisible(useSkipperStore.getState().state, l.idle)) return
        v.play()
      })()
    }
    const sync = () => useVoiceUi.setState({ running: ctx.state === 'running' })
    ctx.addEventListener('statechange', sync)
    useVoiceUi.setState({ play: tap })
    sync()

    v.load().then(
      (seconds) => {
        if (cancelled) return
        loaded.current = true
        setSpeechS(seconds)
        useVoiceUi.setState({ hasClip: true })
      },
      // Silent by design: no clip is the same state as never having had one.
      () => undefined,
    )

    return () => {
      cancelled = true
      ctx.removeEventListener('statechange', sync)
      v.dispose()
      voice.current = null
      loaded.current = false
      setSpeechS(null)
      useVoiceUi.setState({ hasClip: false, running: false, play: () => undefined })
    }
  }, [started, lineId])

  // Exactly once, at the moment of entering `speaking`: a context that starts
  // running later must not make him talk over a visitor who has moved on.
  useEffect(() => {
    if (phase !== 'speaking' || autoplayed.current) return
    autoplayed.current = true
    const ctx = getSoundscape()?.context
    const s = useSkipperStore.getState().state
    if (!ctx || !loaded.current || !useAudioStore.getState().enabled) return
    if (ctx.state === 'running' && voiceAllowed(s, idle)) voice.current?.play()
  }, [phase, idle])

  // His answer to a closed bubble, fetched with the first line so it can follow on at once.
  const reply = useRef<Voice | null>(null)
  useEffect(() => {
    const ctx = getSoundscape()?.context
    const url = clipUrl(SKIPPER.reply.id)
    if (!started || !ctx || !url) return
    const v = createVoice(ctx, url)
    v.load().then(
      () => (reply.current = v),
      () => undefined,
    )
    return () => {
      v.dispose()
      reply.current = null
    }
  }, [started])
  useEffect(() => {
    if (phase !== 'replying') return
    voice.current?.fade()
    if (live.current.enabled && getSoundscape()?.context.state === 'running') reply.current?.play()
  }, [phase])

  // Anything that takes the bubble away takes the voice with it: an exhibit, the
  // cabin, a close-up, the farewell. A tap during `waiting` may still have played.
  const shown = bubbleVisible(state, idle)
  useEffect(() => {
    if (shown) return
    voice.current?.fade()
    reply.current?.fade()
  }, [shown])
  // Muting suspends the context, which would freeze a fading clip mid-word, so it stops outright.
  useEffect(() => {
    if (enabled) return
    voice.current?.stop()
    reply.current?.stop()
  }, [enabled])
}
