import { describe, expect, it } from 'vitest'
import { SKIPPER } from './config'
import { speechSeconds, voiceButton } from './voiceState'

describe('voiceButton', () => {
  it('shows nothing without a clip', () => {
    expect(voiceButton({ hasClip: false, enabled: true, running: true })).toBe('none')
  })
  it('shows nothing when the visitor muted the site', () => {
    expect(voiceButton({ hasClip: true, enabled: false, running: false })).toBe('none')
    expect(voiceButton({ hasClip: true, enabled: false, running: true })).toBe('none')
  })
  it('offers a tap while the context is not running', () => {
    expect(voiceButton({ hasClip: true, enabled: true, running: false })).toBe('tap')
  })
  it('offers a replay while it is running', () => {
    expect(voiceButton({ hasClip: true, enabled: true, running: true })).toBe('replay')
  })
  it('changes only the button when enabled toggles off and on', () => {
    const on = { hasClip: true, enabled: true, running: true }
    const before = { ...on }
    expect(voiceButton({ ...on, enabled: false })).toBe('none')
    expect(voiceButton(on)).toBe('replay')
    expect(on).toEqual(before)
  })
})

describe('speechSeconds', () => {
  const t = SKIPPER.timings
  it('is the clip length when there is a clip', () => {
    expect(speechSeconds('Ahoy there', 7.25, t)).toBe(7.25)
  })
  it('falls back to words over the reading speed', () => {
    const text = Array(13).fill('word').join(' ')
    expect(speechSeconds(text, null, t)).toBeCloseTo(13 / t.readWordsPerS)
  })
  it('never goes below the floor', () => {
    expect(speechSeconds('Hi', null, t)).toBe(t.readMinS)
  })
})
