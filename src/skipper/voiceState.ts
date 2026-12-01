import type { SkipperTimings } from './config'

/** What the speaker button should be: absent, a first play, or a replay. */
export type VoiceButton = 'none' | 'tap' | 'replay'

/**
 * Which button the bubble shows. Pure and free of side effects, so muting and
 * unmuting can only ever change the button and never start or stop a clip.
 * A muted site gets no button at all: a speaker that cannot speak is noise.
 */
export function voiceButton(i: { hasClip: boolean; enabled: boolean; running: boolean }): VoiceButton {
  if (!i.hasClip || !i.enabled) return 'none'
  return i.running ? 'replay' : 'tap'
}

/** How long `speaking` lasts: the clip's own length once decoded, otherwise the reading time of the text. */
export function speechSeconds(text: string, clipS: number | null, t: SkipperTimings): number {
  if (clipS !== null) return clipS
  const words = text.trim().split(/\s+/).length
  return Math.max(t.readMinS, words / t.readWordsPerS)
}
