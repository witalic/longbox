import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('./api', () => ({ api: {} }))
vi.mock('./local', () => ({ readLocalOne: (_k: string, _a: unknown, fallback: string) => fallback, writeLocalOne: () => {} }))
vi.mock('./store', () => ({
  store: { view: 'watch', error: '', byId: {} as Record<string, unknown> }, cardById: () => undefined,
  activeFilterCount: (f: { include: Record<string, string[]>; favOnly?: boolean }) => Object.values(f.include ?? {}).flat().length + (f.favOnly ? 1 : 0),
  buildQuery: (f: { include: Record<string, string[]> }) => Object.entries(f.include).flatMap(([k, vs]) => vs.map((v) => `${k}:${v}`)), blankLibrary: () => ({ progress: 'all', include: {} }),
}))

const { closeWatchTab, forgetWatchTitle, goWatch, leftAt, liveEntry, newWatchTab, openValue, scopeName, scopeOf, screenKey, showWatch, stepBeside, watchBack, watchForward, watchState } =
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

  it('the rail\'s Watch: from elsewhere the tab left; in Watch a Home with nothing picked, the one open or a new tab', () => {
    showWatch()
    expect(watchState.tabs.map((t) => t.place.kind)).toEqual(['home'])
    const first = watchState.tabs[0]
    showWatch()
    expect(watchState.tabs).toHaveLength(1)
    goWatch({ kind: 'watch', title: 't1', entry: 'c1' }, false, first)
    showWatch() // what plays stays in its tab
    expect(watchState.tabs.map((t) => t.place.kind)).toEqual(['watch', 'home'])
    expect(watchState.activeId).toBe(watchState.tabs[1].id)
    watchState.activeId = first.id
    showWatch() // …and the Home open already is the one shown
    expect(watchState.tabs).toHaveLength(2)
    expect(watchState.activeId).toBe(watchState.tabs[1].id)
    watchState.tabs[1].place = { kind: 'home', chip: 'new' }
    showWatch() // one narrowed is not it
    expect(watchState.tabs).toHaveLength(3)
    expect(watchState.tabs[2].place).toMatchObject({ kind: 'home', chip: '' })
    watchState.activeId = first.id
    store.view = 'library'
    showWatch() // back from the library: where it was left, and no new tab
    expect([watchState.activeId, watchState.tabs.length, store.view]).toEqual([first.id, 3, 'watch'])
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

  it('picked from the list beside it, an entry changes the stage alone', () => {
    newWatchTab()
    const tab = watchState.tabs[0]
    goWatch({ kind: 'watch', title: 'film', entry: 'c1' }, false, tab)
    const [key, feed] = [screenKey(tab.place), { what: 'w', first: {}, items: [], next: '', done: true } as never]
    leftAt(tab.place).page.feed = feed
    stepBeside(tab, 'film', 'c1') // the one open: no step
    expect(tab.back).toHaveLength(1)
    stepBeside(tab, 'series', 'e1')
    stepBeside(tab, 'series', 'e2')
    expect(tab.place).toMatchObject({ title: 'series', entry: 'e2', side: { title: 'film', entry: 'c1' } })
    expect(screenKey(tab.place)).toBe(key) // the same page, and what came next on it
    leftAt(tab.place).page.list = 'maker' // switched to here…
    watchBack(2)
    expect(leftAt(tab.place).page).toEqual({ feed, list: 'maker' }) // …it is so on the whole page
    watchForward()
    watchForward()
    goWatch({ kind: 'watch', title: 'other', entry: 'c1' }, false, tab) // a recommendation: all of it anew
    expect(screenKey(tab.place)).not.toBe(key)
    watchBack()
    forgetWatchTitle('film') // the work it was made for is deleted: what plays stands by itself
    expect(tab.place).toEqual({ kind: 'watch', title: 'series', entry: 'e2' })
  })

  it('a search keeps to the page it is asked from', () => {
    const value = scopeOf({ kind: 'value', field: 'tags', value: 'sea: deep', chip: 'video' })
    expect(value).toMatchObject({ chip: 'video', sel: { include: { tags: ['sea: deep'] } } })
    expect(scopeName(value.sel)).toBe('#sea: deep')
    expect(scopeOf({ kind: 'search', q: 'x', ...value })).toEqual(value) // asked again from its answer
    const { sel } = scopeOf({ kind: 'home', chip: 't:manga', sel: { ...value.sel!, favOnly: true } })
    expect(sel).toMatchObject({ favOnly: true, include: { tags: ['sea: deep'], type: ['manga'] } })
    expect(scopeName(sel)).toBe('3 filters')
    const both = scopeOf({ kind: 'home', chip: 't:manga', sel: { ...value.sel!, include: { type: ['comic'] } } })
    expect(both.sel?.include.type).toEqual(['manga']) // never wider than Home
    expect(scopeOf({ kind: 'home', chip: 'v:authors:Rin' }).sel?.include).toEqual({ authors: ['Rin'] })
    expect(scopeOf({ kind: 'home', chip: 'new' })).toEqual({ chip: '' })
    expect(scopeOf({ kind: 'history', chip: 'pages' })).toEqual({ chip: 'pages' })
    expect(scopeName()).toBe('')
  })

  it('the same search asked again is made anew, not a step', () => {
    newWatchTab()
    const tab = watchState.tabs[0]
    const sel = { progress: 'all', include: { tags: ['sea'] } } as never
    goWatch({ kind: 'search', q: 'x', chip: '' }, false, tab)
    tab.place = { kind: 'search', q: 'x', chip: '', sel: { include: { tags: [] }, progress: 'all' } as never } // as its page keeps it
    goWatch({ kind: 'search', q: 'x', chip: '' }, false, tab)
    expect([tab.back.length, tab.turn]).toEqual([1, 1])
    goWatch({ kind: 'search', q: 'x', chip: '', sel }, false, tab) // kept to a tag: another search
    expect(tab.back).toHaveLength(2)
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
