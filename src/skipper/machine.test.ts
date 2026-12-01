import { describe, expect, it } from 'vitest'
import { SKIPPER } from './config'
import { bubbleVisible, INITIAL, NO_VISIT, step, voiceAllowed } from './machine'
import type { SkipperEvent, SkipperState, Tick } from './machine'

const T = SKIPPER.timings
const tick = (o: Partial<Tick> = {}): Tick => ({ type: 'tick', dt: 0.1, attending: true, speechS: 5, ...o })
const run = (s: SkipperState, secs: number, o: Partial<Tick> = {}): SkipperState => {
  const n = Math.round(secs / 0.1)
  for (let i = 0; i < n; i++) s = step(s, tick(o), T)
  return s
}
const go = (s: SkipperState, e: SkipperEvent) => step(s, e, T)
const at = (phase: SkipperState['phase'], extra: Partial<SkipperState> = {}): SkipperState => ({ ...INITIAL, phase, ...extra })

describe('skipper machine', () => {
  it('runs a full ignored visit', () => {
    let s = run(INITIAL, 5)
    expect(s.phase).toBe('loading')
    s = go(s, { type: 'loaded' })
    expect(s.phase).toBe('alongside')
    s = run(s, T.startDelayS + 0.2)
    expect(s.phase).toBe('greeting')
    expect(s.seen).toBe(true)
    s = run(s, T.greetS + 0.2)
    expect(s.phase).toBe('speaking')
    s = run(s, 5.2)
    expect(s.phase).toBe('waiting')
    s = run(s, T.holdS + 0.2)
    expect(s.phase).toBe('farewell')
    expect(s.farewell).toBe('shrug')
    s = run(s, T.farewellS + 0.2)
    expect(s.phase).toBe('departing')
    s = run(s, T.departS + 0.2)
    expect(s.phase).toBe('gone')
  })
  it('keeps station, unseen, for as long as nobody is attending', () => {
    const s = run(at('alongside'), 300, { attending: false })
    expect(s.phase).toBe('alongside')
    expect(s.seen).toBe(false)
    expect(run(s, T.startDelayS + 0.2).phase).toBe('greeting')
  })
  it('waits for a visitor who goes below part way through', () => {
    for (const p of ['greeting', 'speaking', 'waiting'] as const) {
      expect(run(at(p, { t: 1 }), 300, { attending: false })).toEqual(at(p, { t: 1 }))
    }
  })
  it('finishes leaving whether or not anyone watches', () => {
    expect(run(at('replying'), T.replyS + 0.2, { attending: false }).phase).toBe('departing')
    expect(run(at('farewell'), T.farewellS + 0.2, { attending: false }).phase).toBe('departing')
    expect(run(at('departing'), T.departS + 0.2, { attending: false }).phase).toBe('gone')
  })
  it('chooses the farewell from the exit', () => {
    for (const p of ['greeting', 'speaking', 'waiting'] as const) {
      expect(go(at(p), { type: 'link' })).toMatchObject({ phase: 'farewell', farewell: 'wave', t: 0 })
      expect(go(at(p), { type: 'close' })).toMatchObject({ phase: 'replying', farewell: 'salute', t: 0 })
    }
  })
  it('answers a closed bubble, then leaves', () => {
    let s = go(at('waiting'), { type: 'close' })
    expect(bubbleVisible(s, true)).toBe(true)
    expect(go(s, { type: 'link' })).toBe(s)
    s = run(s, T.replyS + 0.2)
    expect(s.phase).toBe('departing')
    expect(bubbleVisible(s, true)).toBe(false)
  })
  it('ends a page load with no visit before it starts', () => {
    expect(go(NO_VISIT, { type: 'loaded' })).toBe(NO_VISIT)
  })
  it('failed goes to gone, which is terminal', () => {
    expect(go(at('loading'), { type: 'failed' }).phase).toBe('gone')
    const g = at('gone')
    expect(go(g, tick())).toBe(g)
    expect(go(g, { type: 'loaded' })).toBe(g)
  })
  it('ignores link and close while departing or gone', () => {
    for (const p of ['departing', 'gone'] as const) {
      const s = at(p)
      expect(go(s, { type: 'link' })).toBe(s)
      expect(go(s, { type: 'close' })).toBe(s)
    }
  })
  it('hides bubble and voice when the visitor looks away', () => {
    const s = at('speaking')
    expect(bubbleVisible(s, true)).toBe(true)
    expect(voiceAllowed(s, true)).toBe(true)
    expect(bubbleVisible(s, false)).toBe(false)
    expect(voiceAllowed(s, false)).toBe(false)
  })
  it('clamps dt', () => {
    const s = step(at('alongside'), tick({ dt: 300 }), T)
    expect(s.t).toBeLessThanOrEqual(0.1)
  })
})
