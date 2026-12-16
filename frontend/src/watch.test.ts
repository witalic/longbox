import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('./api', () => ({ api: {} }))
vi.mock('./local', () => ({ readLocalOne: (_k: string, _a: unknown, fallback: string) => fallback, writeLocalOne: () => {} }))
vi.mock('./store', () => ({
  store: { view: 'watch', error: '' }, cardById: () => undefined,
  activeFilterCount: () => 0, buildQuery: () => ({}), blankLibrary: () => ({ progress: 'all', include: {} }),
}))

const { closeWatchTab, forgetWatchTitle, goWatch, newWatchTab, screenKey, watchBack, watchState } = await import('./watch')

beforeEach(() => {
  watchState.tabs.splice(0)
  watchState.activeId = ''
})

describe('Watch tabs', () => {
  it('another entry of the work is the same screen; another work is another', () => {
    const a = { kind: 'watch', title: 't1', entry: 'c1' } as const
    expect(screenKey(a)).toBe(screenKey({ ...a, entry: 'c2' }))
    expect(screenKey(a)).not.toBe(screenKey({ ...a, title: 't2' }))
    expect(screenKey({ kind: 'home', chip: '' })).toBe(screenKey({ kind: 'home', chip: 'new' }))
  })

  it('a step is undone by Back; Home asked for from Home keeps its filters', () => {
    newWatchTab()
    const tab = watchState.tabs[0]
    const sel = { search: 'x' } as never
    tab.place = { kind: 'home', chip: '', sel }
    goWatch({ kind: 'watch', title: 't1', entry: 'c1' }, false, tab)
    watchBack()
    expect(tab.place).toMatchObject({ kind: 'home' })
    goWatch({ kind: 'home', chip: 'new' }, false, tab)
    expect(tab.place).toMatchObject({ kind: 'home', chip: 'new', sel })
  })

  it('what comes next stays narrowed from entry to entry, and in a tab opened from this one', () => {
    newWatchTab()
    const tab = watchState.tabs[0]
    goWatch({ kind: 'watch', title: 't1', entry: 'c1' }, false, tab)
    tab.beside.chip = 'unseen'
    tab.beside.sel.include = { tags: ['calm'] }
    goWatch({ kind: 'watch', title: 't2', entry: 'c1' }, false, tab)
    expect(tab.beside).toMatchObject({ chip: 'unseen', sel: { include: { tags: ['calm'] } } })
    watchBack()
    expect(tab.beside.chip).toBe('unseen')

    goWatch({ kind: 'watch', title: 't3', entry: 'c1' }, true, tab)
    const opened = watchState.tabs.find((x) => x.id !== tab.id)!
    expect(opened.beside).toEqual(tab.beside)
    opened.beside.sel.include.tags.push('sea') // its own from here
    expect(tab.beside.sel.include.tags).toEqual(['calm'])

    newWatchTab(true) // + starts with nothing picked
    expect(watchState.tabs.at(-1)!.beside).toMatchObject({ chip: '', sel: { include: {} } })
  })

  it('a deleted title takes its places: a tab steps back, or closes; Watch is never left empty', () => {
    newWatchTab()
    const tab = watchState.tabs[0]
    goWatch({ kind: 'series', title: 'gone' }, false, tab)
    goWatch({ kind: 'watch', title: 'gone', entry: 'c1' }, false, tab)
    forgetWatchTitle('gone')
    expect(tab.place).toMatchObject({ kind: 'home' })
    expect(tab.back).toEqual([])

    goWatch({ kind: 'watch', title: 'gone', entry: 'c1' }, true)
    const behind = watchState.tabs.find((t) => t.place.kind === 'watch')!
    forgetWatchTitle('gone')
    expect(watchState.tabs.includes(behind)).toBe(false)

    closeWatchTab(tab.id)
    expect(watchState.tabs).toHaveLength(1)
    expect(watchState.tabs[0].place).toMatchObject({ kind: 'home' })
  })
})
