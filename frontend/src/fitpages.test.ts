import { describe, expect, it, vi } from 'vitest'

// the settings are kept with the window's preferences: here, in memory
vi.hoisted(() => {
  vi.stubGlobal('window', { addEventListener: () => {}, setTimeout: globalThis.setTimeout, clearTimeout: globalThis.clearTimeout })
})
vi.mock('./api', () => ({ api: { prefs: vi.fn(), changePrefs: vi.fn(async () => {}) } }))
import { FIT_DEFAULTS, fitSiteOf, fitSites, fitWire, forgetFit, picked, setFit } from './fitpages'

describe("a site's settings", () => {
  it('are read as what they must be, a wrong field taking its default', () => {
    expect(fitSiteOf('nope')).toBe(null)
    const got = fitSiteOf({ selector: 'div.pages img', minWidth: '300', dimLevel: 140, offset: Number.NaN, keys: false })!
    expect(got).toEqual({ ...FIT_DEFAULTS, selector: 'div.pages img', dimLevel: 100, keys: false })
  })
  it('take a picked page as the kind of the pages, and its width as wide enough', () => {
    picked('reader.example', 'main img.page', 240)
    expect(fitSites['reader.example']).toMatchObject({ on: true, selector: 'main img.page', minWidth: 192 })
    picked('reader.example', 'main img.page', 1200)
    expect(fitSites['reader.example'].minWidth).toBe(192)
  })
  it('tell a page nothing until a page is picked, and nothing while off', () => {
    setFit('blank.example', { dim: false })
    expect(fitWire('blank.example')).toBe(null)
    setFit('reader.example', { on: false })
    expect(fitWire('reader.example')).toBe(null)
    setFit('reader.example', { on: true })
    expect(fitWire('reader.example')).toMatchObject({ selector: 'main img.page', next: ['ArrowRight', 'Space'], prev: ['ArrowLeft'] })
    forgetFit('reader.example')
    expect(fitWire('reader.example')).toBe(null)
  })
})
