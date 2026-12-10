// The web's background tabs go to sleep: their pages leave the memory, the tabs
// stay in the strip, and a page comes back — where Back goes and how far it was
// scrolled with it (shell/tabs-asleep.js) — when its tab is opened. A tab left
// alone long enough goes by itself; so do the tabs of a reopened session, which
// would otherwise all load at once. Never the tab in front, a pinned one, one
// that plays, or one a capture reads.
import { ref, watch } from 'vue'
import { browser, layDown, type BrowserTab } from './browser'
import { readLocalOne, writeLocalOne } from './local'
import { pageCapture } from './pagecapture'

const AFTER = ['30', '120', 'never'] as const // minutes out of sight
export const sleepAfter = ref(readLocalOne('lb.tabSleep', AFTER, '30'))
watch(sleepAfter, (v) => writeLocalOne('lb.tabSleep', v))
export const SLEEP_OPTIONS = [
  { v: '30', l: 'After 30 minutes' },
  { v: '120', l: 'After 2 hours' },
  { v: 'never', l: 'Never' },
]

// The page of a tab, by the id the shell knows it by — BrowserView has the pages.
let pageOf: (tabId: string) => number | null = () => null
export function servePages(of: typeof pageOf): void {
  pageOf = of
}

const captured = (id: string) => pageCapture.busy || (pageCapture.active && pageCapture.tabId === id)

/** `asked`: by the owner, from the tab's menu. */
export async function putToSleep(t: BrowserTab, asked = false): Promise<void> {
  const page = pageOf(t.id)
  const shell = window.longbox
  if (page === null || !shell || captured(t.id)) return
  const may = await shell.tabSleep(t.id, page, asked)
  // the page was asked what it is doing, and the owner may have opened it meanwhile
  if (t.id === browser.activeId || captured(t.id)) return
  if (may) layDown(t, true)
  else t.leftAt = Date.now() // busy: asked again after as long
}

const CHECK_EVERY = 60_000
async function checkTabs() {
  if (sleepAfter.value === 'never') return
  const idle = Number(sleepAfter.value) * 60_000
  for (const t of [...browser.tabs]) {
    if (t.asleep || t.pinned || t.audible || t.loading || t.id === browser.activeId) continue
    if (Date.now() - t.leftAt >= idle) await putToSleep(t)
  }
}
export function watchIdleTabs(): () => void {
  const timer = window.setInterval(() => void checkTabs(), CHECK_EVERY)
  return () => window.clearInterval(timer)
}
