import { describe, expect, it } from 'vitest'
import { makeSession } from './session'

describe('makeSession', () => {
  it('survives blocked storage with an in-memory flag', () => {
    const s = makeSession(() => {
      throw new Error('blocked')
    })
    expect(s.seen()).toBe(false)
    s.mark()
    expect(s.seen()).toBe(true)
  })
  it('persists through storage when available', () => {
    const m = new Map<string, string>()
    const storage = { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => void m.set(k, v) } as unknown as Storage
    const s = makeSession(() => storage)
    expect(s.seen()).toBe(false)
    s.mark()
    expect(makeSession(() => storage).seen()).toBe(true)
  })
})
