import { SKIPPER, lineText } from './config'
import { SkipperMessage } from './SkipperMessage'
import { useSkipperStore } from './useSkipperStore'
import './SkipperBanner.css'

/** The banner's markup, split from its gate so none of it is fetched until it shows. */
export function SkipperBannerBody({ onDone }: { onDone: () => void }) {
  const line = useSkipperStore((s) => s.line)
  return (
    <div className="skipper-banner">
      <SkipperMessage text={lineText(line, SKIPPER.locale)} link={SKIPPER.link} onLink={onDone} onClose={onDone} />
    </div>
  )
}
