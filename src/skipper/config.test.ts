import { describe, expect, it } from 'vitest'
import { lineText, pickLine, readMode, SKIPPER } from './config'

describe('SKIPPER config', () => {
  it('carries the four lines, spelled SkepparKlar', () => {
    expect(SKIPPER.lines.map((l) => l.id)).toEqual(['ahoy', 'licence', 'learned', 'courses'])
    for (const l of SKIPPER.lines) {
      expect(l.text.en).toContain('SkepparKlar')
      expect(l.text.en).not.toContain('Skepparklar')
    }
  })
  it('has his answer to a closed bubble', () => {
    expect(SKIPPER.reply.text.en).toBe('Ok, suit yourself landlubber! Sail safe!')
  })
  it('has the link, timings and defaults', () => {
    expect(SKIPPER.link).toBe('https://skepparklar.se/?utm_source=caibirch&utm_medium=easter_egg')
    expect(SKIPPER.timings).toEqual({ startDelayS: 1.5, greetS: 2.5, holdS: 14, replyS: 4, farewellS: 2.5, departS: 55, readWordsPerS: 2.6, readMinS: 3 })
    expect(SKIPPER.force).toBe(false)
    expect(SKIPPER.enabled).toBe(true)
  })
  it('picks lines by injected random', () => {
    expect(pickLine(SKIPPER.lines, () => 0).id).toBe('ahoy')
    expect(pickLine(SKIPPER.lines, () => 0.9999).id).toBe('courses')
  })
  it('falls back to en', () => {
    expect(lineText(SKIPPER.lines[0], 'sv')).toBe(SKIPPER.lines[0].text.en)
    expect(lineText({ id: 'x', text: { en: 'a', sv: 'b' } }, 'sv')).toBe('b')
  })
  it('reads the mode from the query string', () => {
    expect(readMode('?skipper=off')).toBe('off')
    expect(readMode('?skipper=force')).toBe('force')
    expect(readMode('')).toBe('on')
  })
})
