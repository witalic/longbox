import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('./api', () => ({ api: {} }))
vi.mock('./local', () => ({ readLocalOne: (_k: string, _a: unknown, fallback: string) => fallback, writeLocalOne: () => {} }))
vi.mock('./store', () => ({
  store: { view: 'watch', error: '', byId: {} as Record<string, unknown> }, cardById: () => undefined,
  activeFilterCount: () => 0, buildQuery: () => ({}), blankLibrary: () => ({ progress: 'all', include: {} }),
}))

const { closeWatchTab, forgetWatchTitle, goWatch, leftAt, liveEntry, newWatchTab, openValue, screenKey, watchBack, watchForward, watchState } =
  await import('./watch')
const { store } = await import('./store')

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

  it('a click stays in the tab, whatever it opens; a middle-click opens one behind', () => {
    newWatchTab()
    const tab = watchState.tabs[0]
    openValue('tags', 'calm')
    goWatch({ kind: 'watch', title: 't1', entry: 'c1' })
    expect(watchState.tabs).toHaveLength(1)
    expect(tab.back.map((p) => p.kind)).toEqual(['home', 'value'])
    openValue('tags', 'sea', true)
    expect(watchState.tabs).toHaveLength(2)
    expect(watchState.activeId).toBe(tab.id)
    watchBack(2) // two steps at once, off the arrow's list
    expect(tab.place).toMatchObject({ kind: 'home' })
    watchForward()
    expect(tab.place).toMatchObject({ kind: 'value', value: 'calm' })
  })

  it('Back finds what was left there; a list asked for where it stands is made anew', () => {
    newWatchTab()
    const tab = watchState.tabs[0]
    leftAt(tab.place).scroll = 640
    goWatch({ kind: 'watch', title: 't1', entry: 'c1' })
    expect(leftAt(tab.place).scroll).toBeUndefined()
    watchBack()
    expect(leftAt(tab.place).scroll).toBe(640)
    const turn = tab.turn
    goWatch({ kind: 'home', chip: '' })
    expect(tab.turn).toBe(turn + 1)
    expect(leftAt(tab.place).scroll).toBeUndefined()
    expect(tab.back).toEqual([])
  })

  it('a card says what the window knows of its entry now', () => {
    const entry = { id: 'c1', titleId: 't1', poster: false, position: 0, order: 3 } as never
    expect(liveEntry(entry)).toBe(entry)
    ;(store.byId as Record<string, unknown>).t1 = { chapters: [{ id: 'c1', poster: true, position: 42 }] }
    expect(liveEntry(entry)).toMatchObject({ titleId: 't1', order: 3, poster: true, position: 42 })
    delete (store.byId as Record<string, unknown>).t1
  })

  it('what comes next stays narrowed from entry to entry, and in a tab opened from this one', () => {
    newWatchTab()
    const tab = watchState.tabs[0]
    goWatch({ kind: 'watch', title: 't1', entry: 'c1' }, false, tab)
    tab.beside.chip = 'unseen'
    tab.beside.sel.include = { tags: ['calm'] }
    expect(tab.beside.sameType).toBe(true) // what comes next keeps to the type open, until let go
    tab.beside.sameType = false
    goWatch({ kind: 'watch', title: 't2', entry: 'c1' }, false, tab)
    expect(tab.beside).toMatchObject({ chip: 'unseen', sameType: false, sel: { include: { tags: ['calm'] } } })
    watchBack()
    expect(tab.beside.chip).toBe('unseen')

    goWatch({ kind: 'watch', title: 't3', entry: 'c1' }, true, tab)
    const opened = watchState.tabs.find((x) => x.id !== tab.id)!
    expect(opened.beside).toEqual(tab.beside)
    opened.beside.sel.include.tags.push('sea') // its own from here
    expect(tab.beside.sel.include.tags).toEqual(['calm'])

    newWatchTab(true) // + starts with nothing picked
    expect(watchState.tabs.at(-1)!.beside).toMatchObject({ chip: '', sameType: true, sel: { include: {} } })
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
