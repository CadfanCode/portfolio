import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { bootSecondsAt, HOLD_HEAD_MAX, holdHeadStart } from './introClock'
import { TITLE_FADE_OUT_START, TITLE_LINES } from './introFlight'

describe('holdHeadStart', () => {
  it('passes a short boot through unchanged', () => {
    expect(holdHeadStart(1.2)).toBe(1.2)
  })

  it('caps a long boot so the title keeps 1.6 s at full opacity', () => {
    expect(holdHeadStart(30)).toBe(HOLD_HEAD_MAX)
    expect(TITLE_FADE_OUT_START - holdHeadStart(30)).toBeCloseTo(1.6)
  })

  it('never goes negative or NaN', () => {
    expect(holdHeadStart(-3)).toBe(0)
    expect(holdHeadStart(Number.NaN)).toBe(0)
  })
})

describe('bootSecondsAt', () => {
  it('is the page clock minus the first paint', () => {
    expect(bootSecondsAt(3.5, 0.5)).toBeCloseTo(3)
  })

  it('falls back to 0.3 s when there is no paint entry', () => {
    expect(bootSecondsAt(3.5, null)).toBe(0.3)
  })

  it('never goes negative', () => {
    expect(bootSecondsAt(0.1, 0.5)).toBe(0)
  })
})

describe('index.html boot title', () => {
  const html = readFileSync(new URL('../../index.html', import.meta.url), 'utf8')

  it('reads the same as the 3D title', () => {
    expect(html).toContain(`>${TITLE_LINES.name}<`)
    // The 3D card draws the subtitle uppercase; the boot one does it in CSS so
    // the markup (and a screen reader) keeps the authored casing.
    expect(html).toContain(`>${TITLE_LINES.subtitle}<`)
    expect(html).toMatch(/text-transform:\s*uppercase/)
  })

  it('uses the same font stack and weights as IntroTitle', () => {
    expect(html).toContain("system-ui, 'Segoe UI', Roboto, sans-serif")
    expect(html).toMatch(/font-weight:\s*800/)
    expect(html).toMatch(/font-weight:\s*700/)
  })

  it('does not block first paint on the webfont stylesheet', () => {
    const head = html.slice(0, html.indexOf('</head>'))
    expect(head).not.toContain('rel="stylesheet"')
    expect(html.indexOf('rel="stylesheet"')).toBeGreaterThan(html.indexOf('id="boot"'))
  })
})
