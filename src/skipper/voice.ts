/** Seconds a clip takes to fade out when the bubble goes away, long enough not to click. */
export const FADE_S = 0.25

/**
 * Every recorded clip by line id. Eager, but only as URLs: the files are assets
 * and are fetched only when `load` asks for one, after the trigger.
 */
const clips = import.meta.glob('./voice/*.m4a', { query: '?url', import: 'default', eager: true }) as Record<string, string>

/** The URL of the recording for a line, or null while the owner has not recorded it. */
export function clipUrl(lineId: string): string | null {
  return clips[`./voice/${lineId}.m4a`] ?? null
}

/** One line's recording, played through the shared context. */
export type Voice = {
  /** Fetches and decodes the clip, resolving to its length in seconds. Rejects on any failure. */
  load: () => Promise<number>
  /** Starts the clip from the top, stopping any copy already playing. */
  play: () => void
  /** Stops the current copy at once, with no fade. For when the context is about to be suspended. */
  stop: () => void
  /** Fades the current copy out over `FADE_S` and stops it. Harmless when nothing plays. */
  fade: () => void
  /** Fades, then makes the voice inert for good. */
  dispose: () => void
}

type Playing = { source: AudioBufferSourceNode; gain: GainNode }

/**
 * A voice on `ctx`. Each play gets its own gain node into `destination`, so a
 * fading copy and a fresh replay never fight over one gain's automation.
 */
export function createVoice(ctx: AudioContext, url: string): Voice {
  let buffer: AudioBuffer | null = null
  let current: Playing | null = null
  let disposed = false

  const release = (p: Playing) => {
    p.source.disconnect()
    p.gain.disconnect()
  }

  const stopNow = () => {
    if (!current) return
    const p = current
    current = null
    p.source.onended = null
    try {
      p.source.stop()
    } catch {
      // Already stopped: nothing left to do.
    }
    release(p)
  }

  const fade = () => {
    if (!current) return
    const p = current
    current = null
    const now = ctx.currentTime
    p.gain.gain.cancelScheduledValues(now)
    p.gain.gain.setValueAtTime(p.gain.gain.value, now)
    p.gain.gain.linearRampToValueAtTime(0, now + FADE_S)
    try {
      p.source.stop(now + FADE_S + 0.02)
    } catch {
      // Already stopped.
    }
    p.source.onended = () => release(p)
  }

  return {
    async load() {
      const res = await fetch(url)
      if (!res.ok) throw new Error(`skipper clip ${res.status}`)
      // The promise form: the callback form is the only one older Safari had, but
      // every browser that has WebGL2 and this feature has the promise one.
      buffer = await ctx.decodeAudioData(await res.arrayBuffer())
      return buffer.duration
    },
    play() {
      if (disposed || !buffer) return
      stopNow()
      const source = ctx.createBufferSource()
      const gain = ctx.createGain()
      source.buffer = buffer
      source.connect(gain).connect(ctx.destination)
      const p = { source, gain }
      source.onended = () => {
        release(p)
        if (current === p) current = null
      }
      current = p
      source.start()
    },
    stop: stopNow,
    fade,
    dispose() {
      fade()
      disposed = true
      buffer = null
    },
  }
}
