import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { BOOT_START } from './bootStages'
import { boatFraction, textureFraction } from './bootProgress'

describe('boot progress', () => {
  it('only moves forward through the stages', () => {
    const steps = [boatFraction(0, 100), boatFraction(50, 100), boatFraction(100, 100), textureFraction(0, 10), textureFraction(5, 10), textureFraction(10, 10)]
    for (let i = 1; i < steps.length; i++) expect(steps[i]).toBeGreaterThan(steps[i - 1])
    expect(steps[steps.length - 1]).toBeLessThan(1)
  })
  it('survives an unknown total and more bytes than expected', () => {
    expect(boatFraction(10, 0)).toBe(boatFraction(0, 100))
    expect(boatFraction(500, 100)).toBe(boatFraction(100, 100))
    expect(textureFraction(0, 0)).toBe(textureFraction(1, 1))
  })
  it('starts where the CSS leaves it', () => {
    const html = readFileSync(new URL('../index.html', import.meta.url), 'utf8')
    expect(html).toContain(`scaleX(${BOOT_START})`)
  })
  it('is in the page before any script, outside the title that fades first', () => {
    const html = readFileSync(new URL('../index.html', import.meta.url), 'utf8')
    expect(html).toMatch(/id="boot-progress"[^>]*role="progressbar"/s)
    expect(html.indexOf('id="boot-progress"')).toBeLessThan(html.indexOf('<script'))
    const boot = html.slice(html.indexOf('<div id="boot">'), html.indexOf('id="boot-progress"'))
    expect(boot.match(/<div/g)?.length).toBe((boot.match(/<\/div>/g)?.length ?? 0) + 1)
  })
})
