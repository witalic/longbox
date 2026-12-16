import { describe, expect, it, vi } from 'vitest'

vi.mock('./api', () => ({ api: {} }))
vi.mock('./store', () => ({ store: { byId: {} }, cache: () => {} }))

const { nextJob } = await import('./frames')
const job = (seen: (boolean | undefined)[], tries = 0) =>
  ({ seen: seen.filter((s) => s !== undefined).map((s) => () => s as boolean), tries })

describe('which still is cut next', () => {
  it('what is in sight, then what cannot say, then the rest — as they were asked for', () => {
    expect(nextJob([job([false]), job([]), job([true]), job([true])])).toBe(2)
    expect(nextJob([job([false]), job([]), job([])])).toBe(1)
    expect(nextJob([job([false]), job([false])])).toBe(0)
  })
  it('in sight while any card that asked is', () => {
    expect(nextJob([job([]), job([false, true])])).toBe(1)
  })
  it('one that failed waits for all that have not', () => {
    expect(nextJob([job([true], 1), job([false])])).toBe(1)
    expect(nextJob([job([true], 2), job([false], 1)])).toBe(1)
  })
})
