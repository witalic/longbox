import { beforeEach, describe, expect, it, vi } from 'vitest'

// the window's preferences go to the vault through the sidecar: here, to a stand-in
const api = vi.hoisted(() => {
  vi.stubGlobal('window', { addEventListener: () => {}, setTimeout: globalThis.setTimeout, clearTimeout: globalThis.clearTimeout })
  return { prefs: vi.fn(), changePrefs: vi.fn() }
})
vi.mock('./api', () => ({ api }))
import { flushPrefs, isBoolMap, isNumMap, loadPrefs, readLocal, readLocalOne, removeLocal, writeLocal } from './local'

beforeEach(() => {
  api.changePrefs.mockReset()
  api.changePrefs.mockResolvedValue(undefined)
})

describe('a stored preference', () => {
  it('is read only as what the app expects, else as the default', async () => {
    api.prefs.mockResolvedValue({ prefs: {
      'lb.ok': '{"a":true}', 'lb.broken': '{oops', 'lb.list': '[true]', 'lb.theme': 'dark', 'lb.odd': 'purple',
    } })
    await loadPrefs()
    expect(readLocal('lb.ok', isBoolMap, {})).toEqual({ a: true })
    expect(readLocal('lb.broken', isBoolMap, { b: false })).toEqual({ b: false })
    expect(readLocal('lb.list', isBoolMap, {})).toEqual({})
    expect(readLocal('lb.missing', isBoolMap, { c: true })).toEqual({ c: true })
    expect(readLocalOne('lb.theme', ['dark', 'light'] as const, 'light')).toBe('dark')
    expect(readLocalOne('lb.odd', ['dark', 'light'] as const, 'light')).toBe('light')
  })
  it('of sizes takes no NaN, no infinity, no text', () => {
    expect(isNumMap({ a: 72, b: 0.5 })).toBe(true)
    expect(isNumMap({ a: Number.NaN })).toBe(false)
    expect(isNumMap({ a: Number.POSITIVE_INFINITY })).toBe(false)
    expect(isNumMap({ a: '72' })).toBe(false)
    expect(isBoolMap({ a: 1 })).toBe(false)
  })
})

describe('a change', () => {
  it('is read back at once, and written with the others in one go', async () => {
    writeLocal('lb.k', { n: 1 })
    removeLocal('lb.gone')
    expect(readLocal('lb.k', (v): v is { n: number } => typeof v === 'object', { n: 0 })).toEqual({ n: 1 })
    await flushPrefs()
    expect(api.changePrefs).toHaveBeenCalledWith({ put: { 'lb.k': '{"n":1}' }, drop: ['lb.gone'] }, false)
  })
  it('the vault did not take is written again — unless a newer one came meanwhile', async () => {
    let refuse = (_e: Error) => {}
    api.changePrefs.mockImplementationOnce(() => new Promise((_ok, no) => { refuse = no }))
    writeLocal('lb.v', 'old')
    writeLocal('lb.w', 'kept')
    const first = flushPrefs()
    await vi.waitFor(() => expect(api.changePrefs).toHaveBeenCalledTimes(1))
    writeLocal('lb.v', 'new')
    refuse(new Error('offline'))
    await first
    await flushPrefs()
    expect(api.changePrefs).toHaveBeenLastCalledWith({ put: { 'lb.v': '"new"', 'lb.w': '"kept"' }, drop: [] }, false)
  })
})
