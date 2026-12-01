import { TITLE_FADE_OUT_START } from './introFlight'

/**
 * Where on the hold clock the 3D title takes over from the boot title.
 *
 * The boot title in `index.html` is the same card, painted by the browser
 * before any JavaScript has run, so by the time the 3D one exists the visitor
 * has already read it for however long the page took to get here. That time
 * counts: the hold clock opens at this many seconds instead of at zero, and
 * the 3D title opens at full opacity (there is no fade in left to play — the
 * fade was the boot title's). Two things bound it:
 *
 * - `HOLD_HEAD_MAX` keeps a floor under the title's remaining screen time. At
 *   the cap the card still has 1.6 s at full opacity ahead of it, so the whole
 *   title (boot plus 3D) is never on screen for much under four seconds.
 * - A visitor on a fast link arrives at the handover with a second or less
 *   already spent, and simply gets the rest of the hold.
 */
export const HOLD_HEAD_MAX = TITLE_FADE_OUT_START - 1.6

/** Stand-in for the first paint when the Performance API will not say. */
const FALLBACK_BOOT_SECONDS = 0.3

/**
 * The hold-clock head start for a visitor who has had the boot title on screen
 * for `bootSeconds`. Pure so the clamps can be tested without a browser.
 */
export function holdHeadStart(bootSeconds: number): number {
  if (!Number.isFinite(bootSeconds)) return 0
  return Math.max(0, Math.min(bootSeconds, HOLD_HEAD_MAX))
}

/**
 * Seconds the boot title has been visible, given the page clock and the time
 * of the first paint (both in seconds since navigation start). A missing or
 * nonsensical paint time falls back to a typical one rather than to zero, which
 * would hand a slow visitor the whole hold again.
 */
export function bootSecondsAt(nowSeconds: number, firstPaintSeconds: number | null): number {
  if (firstPaintSeconds === null || !Number.isFinite(firstPaintSeconds)) return FALLBACK_BOOT_SECONDS
  return Math.max(0, nowSeconds - firstPaintSeconds)
}

/** Reads the browser's own clock and paint entries. Not pure; everything it decides is in `bootSecondsAt`. */
export function readBootSeconds(): number {
  if (typeof performance === 'undefined') return FALLBACK_BOOT_SECONDS
  const paints = performance.getEntriesByType('paint')
  const entry =
    paints.find((p) => p.name === 'first-contentful-paint') ??
    paints.find((p) => p.name === 'first-paint')
  return bootSecondsAt(performance.now() / 1000, entry ? entry.startTime / 1000 : null)
}
