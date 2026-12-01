import { useEffect, useState } from 'react'
import { SKIPPER, lineText } from './config'
import { SkipperMessage } from './SkipperMessage'
import { useSkipperStore } from './useSkipperStore'
import './SkipperBanner.css'

/** The banner's markup, split from its gate so none of it is fetched until it shows. */
export function SkipperBannerBody({ onDone }: { onDone: () => void }) {
  const line = useSkipperStore((s) => s.line)
  const [replying, setReplying] = useState(false)

  useEffect(() => {
    if (!replying) return
    const id = setTimeout(onDone, SKIPPER.timings.replyS * 1000)
    return () => clearTimeout(id)
    // `onDone` is a fresh closure each render; only the closing starts the clock.
    // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [replying])

  return (
    <div className="skipper-banner">
      <SkipperMessage
        text={lineText(replying ? SKIPPER.reply : line, SKIPPER.locale)}
        actions={replying ? null : { link: SKIPPER.link, onLink: onDone, onClose: () => setReplying(true) }}
      />
    </div>
  )
}
