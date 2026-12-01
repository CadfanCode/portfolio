/**
 * The Caveat handwriting font, for the canvases that draw with it.
 *
 * Its stylesheet is linked after the boot title in `index.html` so that it no
 * longer blocks the first paint, which means it can now still be in flight when
 * a canvas first wants it. That matters because `document.fonts.check` answers
 * `true` for a family it has never heard of — "nothing to load" — so asking
 * before the stylesheet has landed would report the font ready and the canvas
 * would be drawn in the `cursive` fallback, for good. Both functions here wait
 * for the stylesheet first.
 */

const SPEC = '700 32px "Caveat"'

/** The stylesheet's `<link>`, or null if the page was served without it. */
const sheetLink = () => document.getElementById('hand-font-css') as HTMLLinkElement | null

/** True when the font is declared *and* already downloaded, so a canvas can draw with it right now. */
export function handFontLoaded(): boolean {
  const link = sheetLink()
  return (!link || link.sheet !== null) && document.fonts.check(SPEC)
}

/** Resolves once the font can be drawn with — or once it is clear it never will be, which draws in the fallback as before. */
export async function loadHandFont(): Promise<void> {
  const link = sheetLink()
  if (link && link.sheet === null) {
    await new Promise<void>((resolve) => {
      link.addEventListener('load', () => resolve(), { once: true })
      link.addEventListener('error', () => resolve(), { once: true })
    })
  }
  await document.fonts.load(SPEC)
}
