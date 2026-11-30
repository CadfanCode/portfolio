import { useAudioStore } from '../state/useAudioStore'
import { useVoiceUi } from './useSkipperVoice'
import { voiceButton } from './voiceState'

/** The bubble's speaker button, or nothing when there is no clip to play or the site is muted. */
export function SkipperSpeaker() {
  const hasClip = useVoiceUi((s) => s.hasClip)
  const running = useVoiceUi((s) => s.running)
  const play = useVoiceUi((s) => s.play)
  const enabled = useAudioStore((s) => s.enabled)
  const kind = voiceButton({ hasClip, enabled, running })
  if (kind === 'none') return null
  return (
    <button
      type="button"
      className="skipper-message__speaker"
      aria-label={kind === 'replay' ? "Replay the skipper's message" : "Play the skipper's message"}
      onClick={play}
    >
      <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">
        <path d="M4 9v6h4l5 4V5L8 9H4z" fill="currentColor" />
        <path d="M16 8.5a5 5 0 010 7M18.5 6a8.5 8.5 0 010 12" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
      </svg>
    </button>
  )
}
