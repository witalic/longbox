// Watch (design/watch.md): a world beside the library and the web, with a strip
// of its own. A Watch tab holds one place and the trail that led to it; a click
// on a card or a name steps inside the tab (the mouse's back button returns),
// a middle-click opens the same place in a new tab behind. It is the third
// strip beside nav.ts's and browser.ts's, and knows only `store.view` of them.
import { computed, inject, reactive, ref, toRaw, watch, type InjectionKey, type Ref } from 'vue'
import { api } from './api'
import { emptyFacets, type EntryCard, type Facets, type WatchFeed, type WatchItem } from './data'
import { readLocalOne, writeLocalOne } from './local'
import { activeFilterCount, blankLibrary, buildQuery, cardById, store, type LibraryFilters } from './store'
import { plural, valueName } from './watchcards'
import { adoptChildren, forgetOpeners, inStripOrder, insertionIndex, nextAfterClose, type Opening } from './tabstrip'

// a feed's chip: '' — all of it; Home's `sel`: the library's filters it keeps to
export type WatchPlace =
  | { kind: 'home'; chip: string; sel?: LibraryFilters }
  | { kind: 'following'; chip: string }
  | { kind: 'history'; chip: string }
  | { kind: 'later' }
  | { kind: 'favs'; chip: string }
  // `sel`: what it keeps to — the page it was asked from (scopeOf)
  | { kind: 'search'; q: string; chip: string; sel?: LibraryFilters }
  | { kind: 'series'; title: string }
  | { kind: 'value'; field: string; value: string; chip: string }
  // `list`: played on through Later, not the series; `side`: the entry the column
  // beside the stage was made for, when this one was picked from its list
  | { kind: 'watch'; title: string; entry: string; list?: 'later'; side?: { title: string; entry: string } }

export interface WatchTab {
  id: string
  place: WatchPlace
  back: WatchPlace[]
  forward: WatchPlace[]
  pinned: boolean
  opener: string | null // the tab it was opened from, while the run lasts (tabstrip.ts)
  // what its place is called once known: a title's name arrives with its card
  label: string
  // what comes next beside the stage, as it was narrowed here: the tab's, not a
  // page's — each entry opened next is narrowed the same way (`sameType`: to
  // the type of the work open, whichever it is); and the list over it, folded
  beside: { chip: string; sel: LibraryFilters; sameType: boolean; folded: boolean }
  turn: number // moved when its place is asked for again: the same page, made anew
}

export const watchState = reactive<{ tabs: WatchTab[]; activeId: string }>({ tabs: [], activeId: '' })

const MAX_STEPS = 50
let seq = 0
const HOME: WatchPlace = { kind: 'home', chip: '' }

export function watchStripOrder(): WatchTab[] {
  return inStripOrder(watchState.tabs, (t) => t.pinned)
}
function watchTabById(id: string): WatchTab | undefined {
  return watchState.tabs.find((t) => t.id === id)
}
export function activeWatchTab(): WatchTab | undefined {
  return watchTabById(watchState.activeId)
}

function addTab(place: WatchPlace, how: Opening): WatchTab {
  const from = how !== 'end' && store.view === 'watch' ? activeWatchTab() : undefined
  if (how === 'front') forgetOpeners(watchState.tabs)
  const shown = watchStripOrder()
  const before = shown[insertionIndex(shown, from?.id ?? null, from ? how : 'end',
    watchState.tabs.filter((t) => t.pinned).length)]
  // opened from a tab, it goes on narrowed as that one is — a copy, its own from here
  const beside = from ? JSON.parse(JSON.stringify(from.beside)) : { chip: '', sel: blankLibrary(), sameType: true, folded: false }
  const tab: WatchTab = { id: `w${++seq}`, place, back: [], forward: [], pinned: false, opener: from?.id ?? null,
                          label: '', beside, turn: 0 }
  watchState.tabs.splice(before ? watchState.tabs.indexOf(before) : watchState.tabs.length, 0, tab)
  return watchTabById(tab.id)!
}

// The rail's Watch, from elsewhere, is the way back: to the Watch tab that was in
// front, as it was left (as the rail's Library is to the library). In Watch it is
// its Home with nothing picked: the tab that stands on it — the one in front, if
// it does — or a new one. What else is open stays in the strip.
export function showWatch() {
  const left = activeWatchTab()
  if (store.view !== 'watch' && left) {
    showWatchTab(left.id)
    return
  }
  const plain = (t: WatchTab) => t.place.kind === 'home' && !t.place.chip && !(t.place.sel && activeFilterCount(t.place.sel))
  const home = left && plain(left) ? left : watchStripOrder().find(plain)
  if (home) showWatchTab(home.id)
  else newWatchTab()
}
export function showWatchTab(id: string) {
  if (!watchTabById(id)) return
  watchState.activeId = id
  store.view = 'watch'
}
// + : a new tab on Home, in front
export function newWatchTab(background = false) {
  const tab = addTab({ ...HOME }, 'end')
  if (!background) showWatchTab(tab.id)
}

// A search is the same one when it asks the same of the same titles, whatever its
// filters were written with.
function samePlace(a: WatchPlace, b: WatchPlace): boolean {
  const said = (p: WatchPlace) => JSON.stringify(p.kind === 'search' ? [p.q, p.chip, buildQuery(p.sel ?? blankLibrary())] : p)
  return a.kind === b.kind && said(a) === said(b)
}
// A place from a page of Watch: a step in the tab the page is in — or,
// middle-clicked, a new tab behind it. A page names its own tab: what it asks
// for after a wait (an episode ending) goes there, whichever tab is in front,
// and it never brings Watch to the front by itself. Home asked for from Home
// keeps the filters it has. A list asked for where it stands is made anew, from
// its top — another Home is drawn — while an entry or a series stays as it is.
export function goWatch(place: WatchPlace, background = false, tab = activeWatchTab()) {
  if (background || !tab) {
    const fresh = addTab(place, background ? 'link' : 'front')
    if (!background) showWatchTab(fresh.id)
    return
  }
  if (place.kind === 'home' && tab.place.kind === 'home' && !place.sel) place = { ...place, sel: tab.place.sel }
  if (samePlace(tab.place, place)) {
    if (place.kind === 'watch' || place.kind === 'series') return
    tab.place = place
    tab.turn++
    return
  }
  tab.back.push(tab.place)
  if (tab.back.length > MAX_STEPS) tab.back.shift()
  tab.forward = []
  tab.place = place
  tab.label = ''
}
// a person's or a tag's page in Watch (an author, a studio, a tag…)
export const openValue = (field: string, value: string, background = false) =>
  goWatch({ kind: 'value', field, value, chip: '' }, background)
// what the place in front holds changed in place (a chip picked): no step
export function setWatchPlace(tab: WatchTab, place: WatchPlace) {
  tab.place = place
}

// What a step left behind, by the place itself: Back (and Forward) find the feed
// as far as it had come and the page where it was scrolled — a Home drawn anew
// on the way back would have lost what was being looked at.
export interface KeptFeed { what: string; first: WatchFeed; items: WatchItem[]; next: string; done: boolean }
// `page` is shared by the places that are one page — the entries gone through on it:
// its feed, and which of its two lists the column beside the stage was switched to.
export type SideKind = 'series' | 'maker'
interface Left { scroll?: number; page: { feed?: KeptFeed; list?: SideKind } }
const left = new WeakMap<WatchPlace, Left>()
export function leftAt(place: WatchPlace): Left {
  const key = toRaw(place) // one place, whether read off the tab or off its trail
  const held = left.get(key) ?? { page: {} }
  left.set(key, held)
  return held
}

// An entry picked from the list beside the stage, or come to as that list plays
// on: the stage alone changes. The list and what comes next stay as they are —
// the ones made for the entry they were opened with.
export function stepBeside(tab: WatchTab, title: string, entry: string) {
  const was = tab.place
  if (was.kind !== 'watch' || (was.title === title && was.entry === entry)) return
  const side = was.side ?? { title: was.title, entry: was.entry }
  goWatch({ kind: 'watch', title, entry, side, ...(was.list ? { list: was.list } : {}) }, false, tab)
  leftAt(tab.place).page = leftAt(was).page
}

export function watchBack(steps = 1) {
  const tab = activeWatchTab()
  for (let i = 0; tab && i < steps && tab.back.length; i++) {
    tab.forward.push(tab.place)
    tab.place = tab.back.pop()!
    tab.label = ''
  }
}
export function watchForward() {
  const tab = activeWatchTab()
  if (!tab?.forward.length) return
  tab.back.push(tab.place)
  tab.place = tab.forward.pop()!
  tab.label = ''
}

// Closing forgets; the last one closed leaves Home behind, so Watch is never empty.
export function closeWatchTab(id: string) {
  const i = watchState.tabs.findIndex((t) => t.id === id)
  if (i < 0) return
  const shown = watchStripOrder()
  const next = nextAfterClose(shown, shown.findIndex((t) => t.id === id))
  const [gone] = watchState.tabs.splice(i, 1)
  adoptChildren(watchState.tabs, gone)
  if (!watchState.tabs.length) addTab({ ...HOME }, 'end')
  if (watchState.activeId === id) watchState.activeId = (watchTabById(next ?? '') ?? watchState.tabs[0]).id
}
export function toggleWatchPin(id: string) {
  const tab = watchTabById(id)
  if (tab) tab.pinned = !tab.pinned
}
export function moveWatchTabBefore(dragId: string, targetId: string) {
  if (dragId === targetId) return
  const from = watchState.tabs.findIndex((t) => t.id === dragId)
  if (from < 0) return
  const [tab] = watchState.tabs.splice(from, 1)
  const to = watchState.tabs.findIndex((t) => t.id === targetId)
  watchState.tabs.splice(to < 0 ? watchState.tabs.length : to, 0, tab)
}

// What a search asked on a page keeps to, as the library's filters: a value's
// page searches the works that hold it, Home what its chip and its filters let
// through, a search's own answer what it kept to. `chip`: the kind picked there.
export function scopeOf(p: WatchPlace): { sel?: LibraryFilters; chip: string } {
  if (p.kind === 'value') return { sel: { ...blankLibrary(), include: { [p.field]: [p.value] } }, chip: p.chip }
  if (p.kind !== 'home' && p.kind !== 'search') return { chip: 'chip' in p ? p.chip : '' }
  const sel: LibraryFilters = JSON.parse(JSON.stringify(p.sel ?? blankLibrary()))
  if (p.kind === 'home') {
    const [, field, value] = /^v:([^:]*):(.*)$/s.exec(p.chip) ?? []
    if (value) sel.include[field] = [...new Set([...(sel.include[field] ?? []), value])]
    // a work is of one type: beside another it would widen what Home shows
    else if (p.chip.startsWith('t:')) sel.include.type = [p.chip.slice(2)]
  }
  return { ...(activeFilterCount(sel) ? { sel } : {}), chip: p.kind === 'search' ? p.chip : '' }
}
// …said in a word or two: "#sea", "Rin Aoyama, manga", "3 filters"
export function scopeName(sel?: LibraryFilters): string {
  const n = sel ? activeFilterCount(sel) : 0
  if (!sel || !n) return ''
  const held = Object.entries(sel.include).flatMap(([f, vs]) => vs.map((v) => valueName(f, v)))
  return held.length === n && n < 3 ? held.join(', ') : plural(n, 'filter')
}

// What a tab says it holds: a list by its name, a search by what was asked, a
// title by its name once its card is here.
const LISTS: Record<string, string> = { home: 'Home', following: 'Following', history: 'History', later: 'Later',
                                        favs: 'Favourites' }
export function watchPlaceLabel(p: WatchPlace): string {
  if (p.kind === 'search') return [`“${p.q}”`, scopeName(p.sel)].filter(Boolean).join(' in ')
  if (p.kind === 'value') return p.value
  if (p.kind !== 'series' && p.kind !== 'watch') return LISTS[p.kind]
  const card = cardById(p.title)
  const num = p.kind === 'watch' && card && card.chapterCount > 1
    ? store.byId[p.title]?.chapters.find((c) => c.id === p.entry)?.num : ''
  return [card?.title ?? '…', num].filter(Boolean).join(' · ')
}
export const watchLabel = (tab: WatchTab) =>
  ((tab.place.kind === 'series' || tab.place.kind === 'watch') && tab.label) || watchPlaceLabel(tab.place)

// An entry as the window knows it now. A feed's card is a copy from when it was
// listed: a poster cut since, or the place it was just left at, is the title's.
export function liveEntry(e: EntryCard): EntryCard {
  const now = store.byId[e.titleId]?.chapters.find((c) => c.id === e.id)
  return now ? { ...e, ...now } : e
}

// A title deleted: its places go from Watch's tabs and their trails, as its
// app tabs go (nav.ts deleteTitle) — a tab on one steps back, or closes.
const holds = (p: WatchPlace, id: string) => (p.kind === 'watch' || p.kind === 'series') && p.title === id
export function forgetWatchTitle(id: string) {
  for (const tab of [...watchState.tabs]) {
    for (const p of [tab.place, ...tab.back, ...tab.forward]) if (p.kind === 'watch' && p.side?.title === id) delete p.side
    tab.back = tab.back.filter((p) => !holds(p, id))
    tab.forward = tab.forward.filter((p) => !holds(p, id))
    if (!holds(tab.place, id)) continue
    const back = tab.back.pop()
    if (back) {
      tab.place = back
      tab.label = ''
    } else closeWatchTab(tab.id)
  }
}

// Later: put by, or taken out
export async function putLater(titleId: string, entryId: string, put = true) {
  try {
    const feed = await api.putLater(titleId, entryId, put)
    sayWatch(put ? 'Put by in Later' : 'Taken out of Later')
    return feed
  } catch (e) {
    store.error = e instanceof Error ? e.message : String(e)
    return null
  }
}
// one at random, for Shuffle
export function anyOf<T>(list: T[]): T | undefined {
  return list[Math.floor(Math.random() * list.length)]
}
// Autoplay: an episode played to its end goes on to the next of its series —
// the window's preference, kept with the others
export const autoplay = ref(readLocalOne('lb.watch.autoplay', ['1', '0'] as const, '1') === '1')
watch(autoplay, (on) => writeLocalOne('lb.watch.autoplay', on ? '1' : '0'))

// The library's own Filters over a Watch feed: what they ask, how many are on,
// and the block's counts — fetched when it opens and again as the picks change.
export function useFilters(sel: Ref<LibraryFilters>) {
  const query = computed(() => buildQuery(sel.value))
  const count = computed(() => activeFilterCount(sel.value))
  const open = ref(false)
  const facets = ref<Facets>(emptyFacets())
  let asked = 0
  async function counts() {
    const mine = ++asked
    try {
      const got = await api.facets(query.value)
      if (mine === asked) facets.value = got
    } catch { /* the block draws without counts */ }
  }
  watch(query, () => { if (open.value) void counts() })
  function toggle() {
    open.value = !open.value
    if (open.value) void counts()
  }
  return { query, count, open, facets, toggle }
}

// A passing word from a Watch screen ("Put by in Later"); App.vue draws it
// with the app's others, and it goes by itself.
export const watchSaid = ref('')
let saidTimer: number | undefined
function sayWatch(text: string) {
  watchSaid.value = text
  window.clearTimeout(saidTimer)
  saidTimer = window.setTimeout(() => { watchSaid.value = '' }, 3000)
}

// A Watch tab's screen finds its tab here (WatchHost provides it), as an app
// tab's does through nav.ts's TAB: a screen kept alive behind another reads its own.
export const WATCH_TAB: InjectionKey<WatchTab> = Symbol('watchTab')
export function useWatchTab(): WatchTab {
  const tab = inject(WATCH_TAB)
  if (!tab) throw new Error('a Watch screen was drawn outside its tab')
  return tab
}
export const WATCH_ICONS: Record<string, string> = { home: 'house', value: 'tag', following: 'subs', history: 'history',
                                                     later: 'later', favs: 'star', search: 'search' }

// the screen a place is drawn on: a step to another screen starts it anew, at
// its top — another entry of the same work, or of the list beside the stage, is
// the same watch page, its stage changed and what is beside it and its scroll kept
export function screenKey(p: WatchPlace): string {
  switch (p.kind) {
    case 'watch': return `watch\n${(p.side ?? p).title}`
    case 'series': return `series\n${p.title}`
    case 'search': return `search\n${p.q}`
    case 'value': return `value\n${p.field}\n${p.value}`
    default: return p.kind
  }
}
