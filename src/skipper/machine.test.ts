import { describe, expect, it } from 'vitest'
import { SKIPPER } from './config'
import { bubbleVisible, INITIAL, step, voiceAllowed, weatherOk } from './machine'
import type { SkipperEvent, SkipperState, Tick } from './machine'

const T = SKIPPER.timings
const tick = (o: Partial<Tick> = {}): Tick => ({ type: 'tick', dt: 0.1, idleAtCockpit: true, atOcean: false, weatherOk: true, speechS: 5, ...o })
const run = (s: SkipperState, secs: number, o: Partial<Tick> = {}): SkipperState => {
  const n = Math.round(secs / 0.1)
  for (let i = 0; i < n; i++) s = step(s, tick(o), T)
  return s
}
const go = (s: SkipperState, e: SkipperEvent) => step(s, e, T)
const at = (phase: SkipperState['phase'], extra: Partial<SkipperState> = {}): SkipperState => ({ ...INITIAL, phase, ...extra })

describe('skipper machine', () => {
  it('runs a full ignored visit', () => {
    let s = run(INITIAL, T.startDelayS + 0.2)
    expect(s.phase).toBe('loading')
    s = go(s, { type: 'loaded' })
    s = run(s, 0.1)
    expect(s.phase).toBe('approaching')
    s = run(s, T.arriveS + 0.2)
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
  it('resets idle timer when away and holds it when weather is bad', () => {
    let s = run(INITIAL, 3)
    s = run(s, 0.1, { idleAtCockpit: false })
    expect(s.t).toBe(0)
    s = run(s, 10, { weatherOk: false })
    expect(s.phase).toBe('idle')
    s = run(s, 0.1)
    expect(s.phase).toBe('loading')
  })
  it('holds a stale arrival, then departs unseen', () => {
    let s = at('approaching')
    s = run(s, T.arriveS + 5, { idleAtCockpit: false })
    expect(s.phase).toBe('approaching')
    expect(s.awayS).toBeGreaterThan(0)
    s = run(s, T.awayWaitS, { idleAtCockpit: false })
    expect(s.phase).toBe('departing')
    expect(s.seen).toBe(false)
  })
  it('greets once the visitor returns to a held arrival', () => {
    let s = run(at('approaching'), T.arriveS + 5, { idleAtCockpit: false })
    s = run(s, 0.1)
    expect(s.phase).toBe('greeting')
    expect(s.seen).toBe(true)
  })
  it('chooses the farewell from the exit', () => {
    for (const p of ['greeting', 'speaking', 'waiting'] as const) {
      expect(go(at(p), { type: 'link' })).toMatchObject({ phase: 'farewell', farewell: 'wave', t: 0 })
      expect(go(at(p), { type: 'close' })).toMatchObject({ phase: 'farewell', farewell: 'salute' })
    }
  })
  it('departs when the camera goes to the ocean', () => {
    for (const p of ['approaching', 'greeting', 'speaking', 'waiting', 'farewell'] as const) {
      expect(step(at(p), tick({ atOcean: true }), T).phase).toBe('departing')
    }
    expect(step(at('idle'), tick({ atOcean: true }), T).phase).toBe('idle')
  })
  it('holds a finished load until the visitor is back at the cockpit', () => {
    let s = at('loading')
    s = run(s, 3, { atOcean: true, idleAtCockpit: false })
    s = go(s, { type: 'loaded' })
    expect(s.loaded).toBe(true)
    // At the ocean view nothing sails in, and nothing departs a yacht nobody has seen.
    for (let i = 0; i < 200; i++) {
      s = step(s, tick({ atOcean: true, idleAtCockpit: false }), T)
      expect(s.phase).toBe('loading')
    }
    s = run(s, 0.1)
    expect(s.phase).toBe('approaching')
  })
  it('keeps waiting for a load that is still unfinished', () => {
    const s = run(at('loading'), 5, { atOcean: true, idleAtCockpit: false })
    expect(s.phase).toBe('loading')
    expect(s.loaded).toBe(false)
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
  it('hides bubble and voice when the visitor looks away, without stalling', () => {
    let s = at('speaking')
    expect(bubbleVisible(s, true)).toBe(true)
    expect(voiceAllowed(s, true)).toBe(true)
    expect(bubbleVisible(s, false)).toBe(false)
    expect(voiceAllowed(s, false)).toBe(false)
    s = run(s, 5.2, { idleAtCockpit: false })
    expect(s.phase).toBe('waiting')
  })
  it('clamps dt', () => {
    const s = step(at('approaching'), tick({ dt: 300 }), T)
    expect(s.t).toBeLessThanOrEqual(0.1)
  })
  it('weatherOk thresholds', () => {
    expect(weatherOk({ sea: 0.8, fogFill: 0.5 })).toBe(true)
    expect(weatherOk({ sea: 0.81, fogFill: 0 })).toBe(false)
    expect(weatherOk({ sea: 0, fogFill: 0.51 })).toBe(false)
  })
})
