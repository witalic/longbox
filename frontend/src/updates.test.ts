import { beforeEach, describe, expect, it, vi } from 'vitest'

// the shell asks GitHub; here a stand-in answers, and 3.7.0 is running
const shell = vi.hoisted(() => {
  const s = { checkUpdates: vi.fn(), openRelease: vi.fn(), onQuitting: vi.fn() }
  vi.stubGlobal('window', {
    addEventListener: () => {}, setTimeout: globalThis.setTimeout, clearTimeout: globalThis.clearTimeout,
    setInterval: globalThis.setInterval, longbox: s,
  })
  return s
})
vi.mock('./store', () => ({ store: { appMeta: { version: '3.7.0' } } }))
vi.mock('./api', () => ({ api: { prefs: vi.fn(), changePrefs: vi.fn(async () => {}) } }))
import { answer, available, checkNow, dismiss, noticed, updates } from './updates'

const release = (latest: string, over: string) => ({ latest, published: '2027-01-02', security: false, over })

beforeEach(() => {
  shell.checkUpdates.mockReset()
  Object.assign(updates, { check: null, last: 0, ran: '', found: null, error: '', dismissed: '', checking: false })
})

describe('a newer release', () => {
  it('found while this version runs is told, until it is put off', () => {
    updates.found = release('3.8.0', '3.7.0')
    expect(available.value?.latest).toBe('3.8.0')
    expect(noticed.value).toBe(true)
    dismiss()
    expect(noticed.value).toBe(false)
    expect(available.value?.latest).toBe('3.8.0')
  })
  it('found by an older version is old news', () => {
    updates.found = release('3.7.0', '3.6.5')
    expect(available.value).toBe(null)
  })
})

describe('a check', () => {
  it('keeps what it found, and why it failed', async () => {
    shell.checkUpdates.mockResolvedValueOnce({ ok: true, newer: true, latest: '3.8.0', published: '2027-01-02', security: true })
    await checkNow()
    expect(updates.found).toEqual({ latest: '3.8.0', published: '2027-01-02', security: true, over: '3.7.0' })
    expect(updates.ran).toBe('3.7.0')
    shell.checkUpdates.mockResolvedValueOnce({ ok: false, error: 'offline' })
    await checkNow()
    expect(updates.error).toBe('offline')
    expect(updates.found?.latest).toBe('3.8.0')
  })
  it('is made at once when asking is allowed, and never when it is not', async () => {
    shell.checkUpdates.mockResolvedValue({ ok: true, newer: false })
    answer(false)
    expect(shell.checkUpdates).not.toHaveBeenCalled()
    answer(true)
    await vi.waitFor(() => expect(shell.checkUpdates).toHaveBeenCalledTimes(1))
  })
})
