// The tabs of the strips in one shape — the app's places (nav.ts), the web's
// pages (browser.ts) and Watch's (watch.ts) — for what draws them: the strip
// (TabStrip.vue) and the list of every tab (TabList.vue). The strips are never
// mixed (design/navigation.md, D1; design/watch.md): the app's places in the
// app's views, the pages in Web and Sources, Watch's in Watch.
import { computed } from 'vue'
import {
  activateTab, browser, closeTab as closePage, moveBrowserTabBefore, openFromPage,
  toggleTabPin as pinPage, type BrowserTab,
} from './browser'
import { readableUrl } from './data'
import { draftState } from './draft'
import {
  appStripOrder, closeTab as closePlace, isSection, moveTabBefore, placeLabel, showTab,
  toggleTabPin as pinPlace, type AppTab,
} from './nav'
import { DRAFT, HOME, store } from './store'
import { inStripOrder } from './tabstrip'
import {
  closeWatchTab, moveWatchTabBefore, showWatchTab, toggleWatchPin, watchLabel, watchState, watchStripOrder,
  type WatchTab,
} from './watch'

interface Drawn {
  id: string
  label: string
  tip: string
  pinned: boolean
  home: boolean // the library tab: first, never closed
  on: boolean   // in front, in its own strip
}
export type Tab = Drawn & ({ app: AppTab; web: null; watch: null } | { app: null; web: BrowserTab; watch: null }
  | { app: null; web: null; watch: WatchTab })

export const stripMode = computed<'app' | 'web' | 'watch'>(() => (
  store.view === 'watch' ? 'watch' : ['browser', 'sources'].includes(store.view) ? 'web' : 'app'))
// an app tab is what the window shows — not a section, which is in no strip
const appInFront = computed(() => stripMode.value === 'app' && !isSection(store.view))

// An unsaved NEW title exists only in the draft — it has no id, so it cannot be
// an open tab. Without one, leaving it meant a discard prompt with nowhere to
// go back to. It gets a tab of its own until it is saved.
export const draftTab = computed(() => {
  const d = draftState.cur
  return d && !d.targetId ? (d.meta.title.trim() || 'New title') : null
})
export const onDraft = computed(() => appInFront.value && store.activeTab === DRAFT)

export const appTabs = computed<Tab[]>(() => appStripOrder().map((t) => {
  const label = placeLabel(t.place)
  const home = t.id === HOME
  return {
    id: t.id, label, home, pinned: t.pinned, app: t, web: null, watch: null,
    tip: home ? `${label} — the library` : label,
    on: appInFront.value && store.activeTab === t.id,
  }
}))
export const webTabs = computed<Tab[]>(() => inStripOrder(browser.tabs).map((t) => ({
  id: t.id, label: t.title || t.label, tip: `${t.title || readableUrl(t.url)}${t.asleep ? ' — asleep until you open it' : ''}`, home: false, pinned: t.pinned, app: null, web: t,
  watch: null, on: store.view === 'browser' && browser.activeId === t.id,
})))
export const watchTabs = computed<Tab[]>(() => watchStripOrder().map((t) => {
  const label = watchLabel(t)
  return { id: t.id, label, tip: label, home: false, pinned: t.pinned, app: null, web: null, watch: t,
           on: store.view === 'watch' && watchState.activeId === t.id }
}))
// the tabs of the strip in front
export const stripTabs = computed(() => (stripMode.value === 'web' ? webTabs.value
  : stripMode.value === 'watch' ? watchTabs.value : appTabs.value))

export function showStripTab(t: Tab) {
  if (t.app) showTab(t.id)
  else if (t.watch) showWatchTab(t.id)
  else activateTab(t.id)
}
export async function closeStripTab(t: Tab) {
  if (t.app) await closePlace(t.id)
  else if (t.watch) closeWatchTab(t.id)
  else closePage(t.id)
}
/** Closes these one after another: a tab with unsaved work in it asks first. */
export async function closeStripTabs(tabs: Tab[]) {
  for (const t of tabs) await closeStripTab(t)
}
export function pinStripTab(t: Tab) {
  if (t.app) pinPlace(t.id)
  else if (t.watch) toggleWatchPin(t.id)
  else pinPage(t.id)
}
export function moveStripTab(t: Tab, beforeId: string) {
  if (t.app) moveTabBefore(t.id, beforeId)
  else if (t.watch) moveWatchTabBefore(t.id, beforeId)
  else moveBrowserTabBefore(t.id, beforeId)
}
/** The same page again, right after it. */
export function duplicatePage(t: BrowserTab) {
  openFromPage(t.url, true, t.id)
}

/** Pages open more than once: every copy but one — a pinned one, the one in
 *  front, or else the first. */
export const repeatedPages = computed<Tab[]>(() => {
  const stays = (t: Tab) => t.pinned || browser.activeId === t.id
  const kept = new Set(webTabs.value.filter(stays).map((t) => t.web?.url))
  return webTabs.value.filter((t) => {
    const url = t.web?.url
    if (!url || stays(t)) return false
    if (kept.has(url)) return true
    kept.add(url)
    return false
  })
})
