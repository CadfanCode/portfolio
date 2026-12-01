/** Interface language of the skipper's speech bubble. */
export type Locale = 'en' | 'sv'

/** One thing the skipper can say. `sv` is optional; `en` is the fallback. */
export type SkipperLine = { id: string; text: { en: string; sv?: string } }

/** Every duration in the skipper's visit, in seconds, except the reading speed. */
export type SkipperTimings = {
  /** Cockpit idle time before the yacht is summoned. */
  startDelayS: number
  /** Sail-in time from the horizon to alongside. */
  arriveS: number
  greetS: number
  /** How long the bubble lingers once the speech is read. */
  holdS: number
  /** How long a held arrival waits for the visitor to come back before leaving. */
  awayWaitS: number
  farewellS: number
  departS: number
  readWordsPerS: number
  /** Floor on the speech duration so a short line is still readable. */
  readMinS: number
}

/** Tunables and copy for the SkepparKlar skipper easter egg. */
export const SKIPPER: {
  enabled: boolean
  force: boolean
  locale: Locale
  link: string
  lines: readonly SkipperLine[]
  timings: SkipperTimings
} = {
  enabled: true,
  force: false,
  locale: 'en',
  link: 'https://skepparklar.se/?utm_source=caibirch&utm_medium=easter_egg',
  lines: [
    { id: 'ahoy', text: { en: 'Ahoy! Have you seen SkepparKlar? Best thing since sliced bread!' } },
    { id: 'licence', text: { en: 'Oi! You there! Still sailing without a licence? SkepparKlar, mate. Trust me.' } },
    { id: 'learned', text: { en: "I learned everything I know on SkepparKlar. Well, nearly everything. I still can't park." } },
    { id: 'courses', text: { en: 'Förarintyg, Kustskepparintyg, VHF... it\'s all on SkepparKlar! Go on, have a look!' } },
  ],
  timings: {
    startDelayS: 4,
    arriveS: 35,
    greetS: 2.5,
    holdS: 14,
    awayWaitS: 60,
    farewellS: 2.5,
    departS: 55,
    readWordsPerS: 2.6,
    readMinS: 3,
  },
}

/** Chooses a line; `random` is injected so this module stays deterministic under test. */
export function pickLine(lines: readonly SkipperLine[], random: () => number): SkipperLine {
  return lines[Math.min(lines.length - 1, Math.floor(random() * lines.length))]
}

/** The line's text in `locale`, falling back to English when untranslated. */
export function lineText(line: SkipperLine, locale: Locale): string {
  return line.text[locale] ?? line.text.en
}

/** `?skipper=off` disables the visit, `?skipper=force` bypasses the once-per-session gate. */
export function readMode(search: string): 'on' | 'off' | 'force' {
  const v = new URLSearchParams(search).get('skipper')
  return v === 'off' || v === 'force' ? v : 'on'
}
