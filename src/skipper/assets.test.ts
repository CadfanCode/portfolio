import { describe, expect, it } from 'vitest'
import { pickVariant } from './assets'

describe('pickVariant', () => {
  it('takes the low variant on the low tier, with or without a coarse pointer', () => {
    expect(pickVariant('low', false)).toBe('lo')
    expect(pickVariant('low', true)).toBe('lo')
  })
  it('takes the low variant on any tier when the pointer is coarse', () => {
    expect(pickVariant('medium', true)).toBe('lo')
    expect(pickVariant('high', true)).toBe('lo')
  })
  it('takes the high variant otherwise', () => {
    expect(pickVariant('medium', false)).toBe('hi')
    expect(pickVariant('high', false)).toBe('hi')
  })
})
