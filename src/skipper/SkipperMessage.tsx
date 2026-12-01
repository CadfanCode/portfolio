import { useEffect, useState } from 'react'
import type { KeyboardEvent, ReactNode } from 'react'
import './SkipperMessage.css'

/** What a message needs. The bubble and the reduced-motion banner both render exactly this. */
export type SkipperMessageProps = {
  text: string
  /** The link and the close button, or null for a line that only wants hearing. */
  actions: { link: string; onLink: () => void; onClose: () => void } | null
  /** The voice button, when there is a clip to play. Absent at first release. */
  speakerButton?: ReactNode
}

/**
 * The skipper's line, link and close button. Presentational only: where it sits
 * and how it appears is the caller's business, so the markup exists once.
 */
export function SkipperMessage({ text, actions, speakerButton }: SkipperMessageProps) {
  // A live region only announces changes, and one inserted already full of text
  // is often read as nothing. Mounting it empty and filling it a tick later
  // is what makes "polite" actually speak the line.
  const [announced, setAnnounced] = useState('')
  useEffect(() => setAnnounced(text), [text])

  // Escape closes only from inside: `onKeyDown` on the card sees nothing unless
  // focus is in it, so a visitor typing to the parrot is never interrupted.
  const onKeyDown = (e: KeyboardEvent) => {
    if (e.key !== 'Escape' || !actions) return
    // The parrot's chat closes on Escape too, from a listener further out: this one is ours.
    e.stopPropagation()
    e.nativeEvent.stopPropagation()
    actions.onClose()
  }

  return (
    <div
      className="skipper-message"
      role="group"
      aria-label="Message from the SkepparKlar skipper"
      onKeyDown={onKeyDown}
    >
      <p className="skipper-message__text" aria-live="polite">
        {announced}
      </p>
      {actions && (
        <div className="skipper-message__actions">
          <a
            className="skipper-message__link"
            href={actions.link}
            target="_blank"
            rel="noopener"
            aria-label="Visit SkepparKlar (opens in a new tab)"
            onClick={actions.onLink}
          >
            Visit SkepparKlar
          </a>
          {speakerButton}
        </div>
      )}
      {actions && (
        <button type="button" className="skipper-message__close" aria-label="Close message" onClick={actions.onClose}>
          <span aria-hidden="true">
            <svg viewBox="0 0 12 12" width="12" height="12">
              <path d="M2 2l8 8M10 2l-8 8" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" />
            </svg>
          </span>
        </button>
      )}
    </div>
  )
}
