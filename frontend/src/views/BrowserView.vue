<script setup lang="ts">
// The browser IS a browser (design/browser-refactor.md §A): tabs on top, a real
// toolbar, one persistent session. Browsing never touches the draft; the right
// dock holds the capture panel (the draft) and, during a pick, the inspector.
// All page-facing work goes through the preload: pick chains, live selector
// previews, and one-shot snapshots (rendered DOM + cover bytes via page context).
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { api, ApiError } from '../api'
import {
  activateTabAt, activeTab, browser, closeTab as closeBrowserTab, newTab, onTabNavigated, openFromPage,
  reopenClosedTab, searchUrl, setTabAudible, setTabIcon, setTabLoading, setTabTitle, tabById, typedAddress,
  type BrowserTab,
} from '../browser'
import AdblockPanel from '../components/AdblockPanel.vue'
import CapturePanel from '../components/CapturePanel.vue'
import FitPanel from '../components/FitPanel.vue'
import LoginsPanel from '../components/LoginsPanel.vue'
import MenuButton from '../components/MenuButton.vue'
import ToolbarPopover from '../components/ToolbarPopover.vue'
import BrowserRail from '../components/BrowserRail.vue'
import SavedPage from '../components/SavedPage.vue'
import SaveLoginBar from '../components/SaveLoginBar.vue'
import InlineFill, { type FieldAt } from '../components/InlineFill.vue'
import Icon from '../components/Icon.vue'
import PickInspector, { type ChainNode, type PickUse, type ProbeReq, type ProbeResult } from '../components/PickInspector.vue'
import {
  applyCapture, applyCoverCapture, applyCoverUrlAuto, draftState, isEditableField,
  mergeCapture, mergeSnapshotRuled, noteCaptureSource, type EditableField, type Snapshot,
} from '../draft'
import { fitSites, fitWire, forgetFit, picked, setFit } from '../fitpages'
import { keyOverrides } from '../keys'
import { onLastWrite } from '../local'
import { loginsState, settled, suggestInForms } from '../logins'
import { pageCapture, pageKeyFor, pagesStored, sittingsOver, stopCaptureFor, stopPageCapture, type PickField } from '../pagecapture'
import { PAGE_PRESS } from '../popover'
import { hostOf, matchTitles, readableUrl, type Candidate, type FieldRule, type Recipe } from '../data'
import type { CleanFlags } from '../normalize'
import { servePages, watchIdleTabs } from '../tabsleep'
import { cache, pageFilter, refreshSources, store, vault } from '../store'

const isElectron = !!window.longbox

// ---- one <webview> per tab (keeps each tab's page + history alive) ----
const wvRefs = new Map<string, any>()
const wvSetters = new Map<string, (el: any) => void>()
function wvRef(id: string): (el: any) => void {
  let fn = wvSetters.get(id)
  if (!fn) { fn = (el: any) => { if (el) wvRefs.set(id, el); else wvRefs.delete(id) }; wvSetters.set(id, fn) }
  return fn
}
servePages((id) => {
  try { return wvRefs.get(id)?.getWebContentsId?.() ?? null } catch { return null } // not attached yet
})
// One <webview> per tab awake (tabsleep.ts), in the order they were made: a
// <webview> moved in the document loads its page anew, so the strip's order is
// not theirs.
const made = (t: BrowserTab) => Number(t.id.slice(3)) // bt-<n>
const pages = computed(() => (vault.lost ? [] : browser.tabs.filter((t) => !t.asleep).sort((a, b) => made(a) - made(b))))
const stopIdle = watchIdleTabs()
onBeforeUnmount(stopIdle)
function wv(): any { return browser.activeId ? wvRefs.get(browser.activeId) : null }
// the tab whose page the shell names by its webContents id
function tabOfGuest(guestId: number): string | undefined {
  return [...wvRefs].find(([, el]) => el.getWebContentsId?.() === guestId)?.[0]
}
// A page's player gone fullscreen takes the window with it, but Electron lifts a
// page over the app only when its own document asks: a site's player embedded in
// a frame would stay the size of the box the page sits in. So the <webview> takes
// the screen's size, in pixels, BEFORE the request is granted (the shell holds it
// until `makeRoom` is done), and the window then grows around a view that keeps
// its size. A <webview> resized twice in a row (stretched while the window grows)
// leaves the frames inside its page taking clicks only over the size in between.
// While one is fullscreen the tab strip is no drag handle, or it would swallow
// clicks on the top of the picture.
const fullTab = ref('')
let screenSizedBefore = false
watch(fullTab, (id) => document.documentElement.classList.toggle('pagefull', !!id))
onBeforeUnmount(() => document.documentElement.classList.remove('pagefull'))
const screenSized = () => innerWidth === screen.width && innerHeight === screen.height
function screenBox() { return { width: `${screen.width}px`, height: `${screen.height}px` } }
async function makeRoom(guestId: number) {
  const id = tabOfGuest(guestId)
  if (!id) return
  screenSizedBefore = screenSized()
  fullTab.value = id
  await nextTick()
  // drawn at the new size before the window moves
  await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))
}
// Back, the window shrinks first and the view keeps the screen's size until it
// has: the page is resized once, into its box.
function leaveFull() {
  const back = () => { fullTab.value = '' }
  if (screenSizedBefore || !screenSized()) back()
  else window.addEventListener('resize', back, { once: true })
}

// The strip owns the switch; the element is where it takes effect.
watch(() => browser.tabs.map((t) => `${t.id}:${t.muted ? 1 : 0}`).join(), () => {
  for (const t of browser.tabs) wvRefs.get(t.id)?.setAudioMuted?.(t.muted)
})

const active = computed(() => activeTab())
const domain = computed(() => hostOf(active.value?.url || ''))
const isHttps = computed(() => (active.value?.url || '').startsWith('https://'))

// ---- the key (design/password-manager.md): the logins of the page's site.
// Quiet on a page with no sign-in form and nothing saved for it; there on one
// with a password field, or a sign-in's username step; lit, with their count,
// when logins are saved for the site (known once unlocked). The form is the
// page's to report (pick-preload.js), tab by tab.
const pwFields = reactive(new Map<string, number>())
const pageOrigin = computed(() => {
  try {
    const o = new URL(active.value?.url || '').origin
    return /^https?:\/\//.test(o) ? o : ''
  } catch { return '' }
})
const keyCount = ref(0)
async function countLogins() {
  const shell = window.longbox?.logins
  const origin = pageOrigin.value
  keyCount.value = shell && loginsState.unlocked && origin
    ? (await settled(shell.list(origin)).catch(() => [])).length : 0
}
watch([pageOrigin, () => loginsState.unlocked], countLogins, { immediate: true })
const keyTone = computed(() => (keyCount.value ? 'lit' : active.value && pwFields.get(active.value.id) ? '' : 'quiet'))
const keyTitle = computed(() => (!pageOrigin.value ? 'Logins' : keyCount.value
  ? `${keyCount.value} login${keyCount.value === 1 ? '' : 's'} for this site` : 'Logins for this site'))
// After a sign-in, the bar that offers to save it — the tab's own, shown while
// it is in front, until answered or replaced by the next sign-in.
const offers = reactive(new Map<string, LoginOffer>())
const activeOffer = computed(() => (active.value ? offers.get(active.value.id) ?? null : null))
// an offer gone — answered, or gone by itself — may have saved a login: the key counts again
function onOffer(offer: LoginOffer) {
  const id = tabOfGuest(offer.guestId)
  if (!id) return
  if (offer.kind) offers.set(id, offer)
  else {
    offers.delete(id)
    void countLogins()
  }
}
function offerAnswered(guestId: number) {
  const id = tabOfGuest(guestId)
  if (id) offers.delete(id)
  void countLogins()
}
// what a closed tab's page told goes with it
watch(() => browser.tabs.map((t) => t.id).join(), () => {
  for (const map of [offers, pwFields]) for (const id of [...map.keys()]) if (!tabById(id)) map.delete(id)
  for (const id of [...quiet]) if (!tabById(id)) quiet.delete(id)
})
watch(() => browser.tabs.map((t) => t.id), (now, was) => {
  for (const id of was) if (!now.includes(id)) window.longbox?.tabGone(id)
})
// The sign-in field the owner clicked on the page in front, and when it was
// last told of where it stands: the site's logins are drawn under it
// (InlineFill), and a click on them waits half a second from any move. Gone as
// the page says, or the tab changes or navigates. `quiet`: the tabs whose list
// was closed for the page (its ×), until they navigate.
const fieldAt = ref<(FieldAt & { tabId: string }) | null>(null)
const quiet = reactive(new Set<string>())
watch(() => browser.activeId, () => {
  fieldAt.value = null
  void nextTick(tellShown)
})
// the tab in front is a tab seen: what its pages start playing from now on is
// not held back (shell/tabs-seen.js), whatever document they are
function tellShown() {
  const id = guestNow()
  if (id !== null) window.longbox?.tabShown(id)
}
const keyPop = ref<InstanceType<typeof ToolbarPopover> | null>(null)
function manageLogins() {
  fieldAt.value = null
  keyPop.value?.show()
}
function dismissFill() {
  if (fieldAt.value) quiet.add(fieldAt.value.tabId)
  fieldAt.value = null
}
// the page a login is filled into, named the moment it is: a <webview> names
// its page only once it is attached
function guestNow(): number | null {
  try { return wv()?.getWebContentsId?.() ?? null } catch { return null }
}

// ---- a reader's pages at the window's height (fitpages.ts; the page's part is
// pick-preload.js): every page is told its site's settings as its document is
// ready and as a reader turns pages in place, and says how many pages fit ----
const fitCount = reactive(new Map<string, { fitted: number; matched: number } | null>()) // tab id → what its page fits
watch(() => browser.tabs.map((t) => t.id).join(), () => {
  for (const id of [...fitCount.keys()]) if (!tabById(id)) fitCount.delete(id)
})
function tellFit(tabId: string, navigated = false) {
  const tab = tabById(tabId)
  try { wvRefs.get(tabId)?.send?.('fit-apply', fitWire(hostOf(tab?.url || '')), navigated) } catch { /* not attached yet */ }
}
// a site's settings, or the reader's keys, changed: every page of it is told
watch(() => JSON.stringify([fitSites, keyOverrides]), () => { for (const t of browser.tabs) tellFit(t.id) })
const fitHere = computed(() => fitSites[domain.value] ?? null)
const fitNow = computed(() => (active.value ? fitCount.get(active.value.id) ?? null : null))
const fitTitle = computed(() => {
  if (!fitHere.value?.selector) return "Pages at the window's height — pick a page"
  if (!fitHere.value.on) return `Pages at the window's height — off on ${domain.value}`
  return fitNow.value?.fitted ? `${fitNow.value.fitted} pages at the window's height` : "Pages at the window's height — none on this page"
})
// the page takes the keys while it is picked from: its Esc stops the pick
function fitPick() { try { wv()?.focus?.(); wv()?.send?.('fit-pick') } catch { /* no page */ } }
const fitNote = ref('') // what Detect found, when it found nothing to set — about the page it looked at
watch(() => active.value?.url, () => { fitNote.value = '' })
function fitDetect() { fitNote.value = ''; try { wv()?.send?.('fit-detect') } catch { /* no page */ } }
function fitFirst() { try { wv()?.send?.('fit-first') } catch { /* no page */ } }

// ---- ad blocking (shell/adblock.js): the shield says what it does on this page,
// and its popover holds the switches — everywhere, and on this site ----
const adblock = ref<AdblockState | null>(null)
const blockedBy = reactive(new Map<string, number>()) // tab id → requests blocked on its page
watch(() => browser.tabs.map((t) => t.id).join(), () => {
  for (const id of [...blockedBy.keys()]) if (!wvRefs.has(id)) blockedBy.delete(id)
})
// a pause covers the site's subdomains too, so resuming lifts the entry that covers it
const pausedEntry = computed(() => {
  const host = domain.value
  return host ? adblock.value?.paused.find((d) => host === d || host.endsWith(`.${d}`)) ?? '' : ''
})
const shieldOn = computed(() => !!adblock.value?.on && adblock.value.ready && !pausedEntry.value)
const blockedHere = computed(() => (active.value ? blockedBy.get(active.value.id) ?? 0 : 0))
const shieldTitle = computed(() => {
  const a = adblock.value
  if (!a?.on) return 'Ad blocking is off'
  if (!a.ready) return a.updating || !a.failed ? 'Ad blocking — getting its lists' : `Ad blocking has no lists yet — ${a.failed}`
  if (pausedEntry.value) return `Ad blocking is paused on ${pausedEntry.value}`
  return `Blocking ads and trackers — ${blockedHere.value} on this page`
})
// a page is blocked for as it loads: the one in front loads again when it changes
async function setAdblock(change: { on?: boolean; annoyances?: boolean; site?: string; paused?: boolean }) {
  const host = domain.value
  const here = change.on !== undefined || change.annoyances !== undefined
    || (!!change.site && (host === change.site || host.endsWith(`.${change.site}`)))
  const s = await window.longbox?.setAdblock(change)
  if (!s) return
  adblock.value = s
  if (here) wv()?.reload?.()
}
async function updateLists() {
  const s = await window.longbox?.updateAdblock()
  if (s) adblock.value = s
}

// ---- toolbar ----
const addr = ref('')
watch(() => [active.value?.id, active.value?.url], () => { addr.value = readableUrl(active.value?.url || '') }, { immediate: true })
// Copied whole and as shown, the address goes out as the page has it, escapes
// and all — as Chrome's bar does — so it stays one link wherever it is pasted.
function copyAddress(e: ClipboardEvent) {
  const el = e.target as HTMLInputElement
  const url = active.value?.url
  if (!url || el.selectionStart !== 0 || el.selectionEnd !== el.value.length || addr.value !== readableUrl(url)) return
  e.preventDefault()
  e.clipboardData?.setData('text/plain', url)
  if (e.type === 'cut') addr.value = ''
}

function loadInActive(url: string) {
  const tab = active.value
  if (!tab || !url) return
  tab.url = url
  const el = wv()
  try { el?.loadURL ? el.loadURL(url) : el && (el.src = url) } catch { if (el) el.src = url }
}
function go() {
  const q = addr.value.trim()
  if (!q) return
  const url = /^https?:\/\//.test(q)
    ? q
    : /^[^\s]+\.[a-z]{2,}([/:?].*)?$/i.test(q)
      ? 'https://' + q
      : searchUrl(q)
  typedAddress()
  loadInActive(url)
}
function nav(dir: 'back' | 'forward' | 'reload' | 'reload-hard') {
  const el = wv()
  if (!el) return
  if (dir === 'back' && el.canGoBack?.()) el.goBack()
  else if (dir === 'forward' && el.canGoForward?.()) el.goForward()
  else if (dir === 'reload') el.reload?.()
  // a site whose CSS or script is being edited upstream needs the bypass, and
  // it is the same key everywhere else: Shift with the reload
  else if (dir === 'reload-hard') el.reloadIgnoringCache?.()
}
function goHomePage() { loadInActive(store.browseHomepage) }

// per-tab zoom
const ZOOMS = [0.5, 0.67, 0.8, 0.9, 1, 1.1, 1.25, 1.5, 1.75, 2]
function zoomStep(d: number) {
  const tab = active.value
  if (!tab) return
  const i = Math.max(0, Math.min(ZOOMS.length - 1, ZOOMS.indexOf(closestZoom(tab.zoom)) + d))
  tab.zoom = ZOOMS[i]
  wv()?.setZoomFactor?.(tab.zoom)
}
function closestZoom(z: number): number {
  return ZOOMS.reduce((a, b) => (Math.abs(b - z) < Math.abs(a - z) ? b : a))
}
function zoomReset() {
  const tab = active.value
  if (!tab) return
  tab.zoom = 1
  wv()?.setZoomFactor?.(1)
}

// Find in page. A browser's find is a small panel that FLOATS over the page —
// it must not push the document down, because the thing being searched is what
// the human is looking at. Ctrl+F opens it from anywhere in the app window; the
// shell forwards the same key when the guest page had focus.
const findOpen = ref(false)
const findEl = ref<HTMLInputElement | null>(null)
const findText = ref('')
const findCount = reactive({ active: 0, total: 0 })
function findNext(forward = true) {
  if (findText.value) wv()?.findInPage?.(findText.value, { forward, findNext: true })
}
watch(findText, (t) => {
  if (t) wv()?.findInPage?.(t)
  else { wv()?.stopFindInPage?.('clearSelection'); findCount.active = 0; findCount.total = 0 }
})
const addrEl = ref<HTMLInputElement | null>(null)
async function focusAddress() {
  await nextTick()
  addrEl.value?.focus()
  addrEl.value?.select() // Ctrl+L means "type a new address", not "edit this one"
}

async function openFind() {
  findOpen.value = true
  await nextTick()
  findEl.value?.focus()
  findEl.value?.select() // reopening starts on the last query, ready to replace
}
// The browser's own shortcuts, in ONE place. They are not in keys.ts on
// purpose: that map is for the app's rebindable actions and refuses modified
// keys, while these are platform conventions a browser must simply have.
// THE browser shortcuts, in one table. They are not in keys.ts on purpose:
// that map is for the app's rebindable actions and refuses modified keys, while
// these are platform conventions a browser is simply expected to have. Both
// ways in land here — the app's own document, and the shell forwarding a key
// pressed while the page had focus, where nothing else would ever have seen it.
interface Chord { code: string; ctrl: boolean; shift: boolean; alt: boolean }
function pageKey(k: Chord): boolean {
  const { code, ctrl, shift, alt } = k
  if (code === 'Escape') {
    // a page being picked to fit the window stops too, whoever has the keys
    try { wv()?.send?.('fit-pick-stop') } catch { /* no page */ }
    if (!pickingField.value && !inspect.value) return false
    closeInspect()
    return true
  }
  if (code === 'F5' || (ctrl && code === 'KeyR')) { nav(shift ? 'reload-hard' : 'reload'); return true }
  if (!ctrl && !alt) return false
  if (ctrl && code === 'KeyF') { void openFind(); return true }
  if (ctrl && code === 'KeyL') { void focusAddress(); return true }
  if (ctrl && code === 'KeyT') {
    if (shift) reopenClosedTab()
    else newTab()
    return true
  }
  if (ctrl && code === 'KeyW') {
    if (browser.activeId) closeBrowserTab(browser.activeId)
    return true
  }
  if (alt && code === 'ArrowLeft') { nav('back'); return true }
  if (alt && code === 'ArrowRight') { nav('forward'); return true }
  if (ctrl && code === 'Digit0') { zoomReset(); return true }
  if (ctrl && code === 'Minus') { zoomStep(-1); return true }
  if (ctrl && code === 'Equal') { zoomStep(1); return true }
  if (ctrl && /^Digit[1-9]$/.test(code)) { activateTabAt(Number(code.slice(5))); return true }
  return false
}
function onKey(e: KeyboardEvent) {
  if (store.view !== 'browser') return
  const k = { code: e.code, ctrl: e.ctrlKey || e.metaKey, shift: e.shiftKey, alt: e.altKey }
  if (!pageKey(k)) return
  if (e.code !== 'Escape') e.preventDefault()
}
let dropPageKeys: (() => void) | null = null
let dropPageFullscreen: (() => void) | null = null
let dropAdblock: (() => void) | null = null
let dropBlocked: (() => void) | null = null
let dropOffers: (() => void) | null = null
onMounted(() => {
  document.addEventListener('keydown', onKey)
  // the same shortcuts, arriving from the shell when the PAGE had focus
  dropPageKeys = window.longbox?.onPageKey((k) => { pageKey(k) }) ?? null
  dropPageFullscreen = window.longbox?.onPageFullscreen(makeRoom) ?? null
  void window.longbox?.adblockState().then((s) => { if (s) adblock.value = s })
  dropAdblock = window.longbox?.onAdblock((s) => { adblock.value = s }) ?? null
  dropBlocked = window.longbox?.onAdblockBlocked((guestId, n) => {
    const id = tabOfGuest(guestId)
    if (id) blockedBy.set(id, n)
  }) ?? null
  dropOffers = window.longbox?.logins?.onOffer(onOffer) ?? null
})
onBeforeUnmount(() => {
  document.removeEventListener('keydown', onKey)
  dropPageKeys?.()
  dropPageFullscreen?.()
  dropAdblock?.()
  dropBlocked?.()
  dropOffers?.()
})

function closeFind() {
  findOpen.value = false
  findText.value = ''
  wv()?.stopFindInPage?.('clearSelection')
}
function onFound(e: any) {
  findCount.active = e.result?.activeMatchOrdinal ?? 0
  findCount.total = e.result?.matches ?? 0
}

function devtools() { wv()?.openDevTools?.() }

// ---- per-domain recipes (candidate-based; the client extracts, the backend stores) ----
//
// The recipe the library holds for a domain, null when it holds none — and a
// THROW when the library could not be asked. A save replaces the domain's
// recipe and is built on what this returns, so "could not ask" must never read
// as "has none": the save would wipe everything the site had been taught.
const recipes = reactive<Record<string, Recipe | null>>({})
async function getRecipe(host: string): Promise<Recipe | null> {
  if (host in recipes) return recipes[host]
  let r: Recipe | null = null
  try {
    r = await api.recipe(host)
  } catch (e) {
    if (!(e instanceof ApiError && e.status === 404)) throw e
  }
  recipes[host] = r
  return r
}
// for APPLYING a recipe only: a library that cannot be asked has nothing to apply
async function recipeToApply(host: string): Promise<Recipe | null> {
  try { return await getRecipe(host) } catch { return null }
}
// for building a save on: null when the stored recipe could not be read
async function recipeToBuildOn(host: string): Promise<{ cur: Recipe | null } | null> {
  try {
    return { cur: await getRecipe(host) }
  } catch (e) {
    store.error = `The recipe for ${host} could not be read, so nothing was saved (${e instanceof Error ? e.message : e}).`
    return null
  }
}
watch(domain, async (h) => {
  if (!h) return
  // the star reads this domain's saved links, and the browser can be the first
  // screen a session ever opens
  if (!store.sources.length) void refreshSources()
  const r = await recipeToApply(h)
  // page capture is taught PER DOMAIN — a site that already knows its reader
  // arms with the right selector immediately. An ACTIVE capture keeps its own:
  // browsing elsewhere must never repoint a running session.
  const pages = r?.fields?.pages?.candidates?.[0]?.selector
  if (pages && !pageCapture.active) pageCapture.selector = pages
})

function metaCand(key: string, attr = 'content'): Candidate {
  return { kind: 'meta', selector: key, attr, note: 'fallback' }
}
// Page-metadata fallbacks — appended after picked candidates so a learned
// selector always wins, but a fresh site still yields something.
const OG_FALLBACKS: Record<string, Candidate[]> = {
  title: [metaCand('og:title'), metaCand('ld:name')],
  desc: [metaCand('og:description'), metaCand('description'), metaCand('ld:description')],
  cover: [metaCand('og:image'), metaCand('ld:image')],
}
function snapshotRules(recipe: Recipe | null): Record<string, FieldRule> {
  const out: Record<string, FieldRule> = {}
  for (const [key, rule] of Object.entries(recipe?.fields || {})) {
    if (!isEditableField(key)) continue
    const extra = (OG_FALLBACKS[key] || []).filter(
      (f) => !rule.candidates.some((c) => c.kind === 'meta' && c.selector === f.selector))
    out[key] = { ...rule, candidates: [...rule.candidates, ...extra] }
  }
  // Bootstrap for untaught sites: ONLY the identity fields (title, cover) come
  // from page metadata on their own. Anything else (desc, …) fills only when
  // the user actually taught that field — no silently invented values.
  for (const key of ['title', 'cover']) {
    if (!out[key]) out[key] = { mode: 'single', candidates: OG_FALLBACKS[key] }
  }
  return out
}

// ---- the star: the page, kept under its own domain (SavedPage.vue) ----
const sourceHere = computed(() => store.sources.find((x) => x.domain === domain.value))
const savedHere = computed(() => sourceHere.value?.bookmarks.find((b) => b.url === active.value?.url))
const starTitle = computed(() => (!domain.value ? 'Save a page'
  : !savedHere.value ? `Save this page under ${domain.value}`
    : `Saved under ${domain.value}${savedHere.value.folder ? `, in ${savedHere.value.folder}` : ''}`))

// Which fields this SOURCE offers the picker. Stored in its recipe, because it
// is a fact about the site — not about the user (that scope lives in store.ts).
const sourceHidden = computed(() => recipes[domain.value]?.hidden ?? [])
async function setSourceHidden(id: string, hidden: boolean) {
  const host = domain.value
  if (!host) return
  // built on the STORED recipe, like every other write to it — see saveRecipeField
  const read = await recipeToBuildOn(host)
  if (!read) return
  const { cur } = read
  const next: Recipe = {
    domain: host,
    version: cur?.version ?? 1,
    fields: { ...(cur?.fields || {}) },
    chapters: cur?.chapters ?? null,
    hidden: hidden
      ? [...new Set([...(cur?.hidden || []), id])]
      : (cur?.hidden || []).filter((x) => x !== id),
  }
  try {
    recipes[host] = await api.saveRecipe(host, next)
  } catch (e) {
    store.error = e instanceof Error ? e.message : String(e)
    recipes[host] = next // the panel keeps working even if persisting failed
  }
}

async function saveRecipeField(host: string, field: string, rule: FieldRule | null) {
  // A save REPLACES the domain's recipe, so it must be built on what the domain
  // actually holds — not on whatever happens to be cached. Picking a field on a
  // tab whose recipe had not been fetched yet used to PUT a recipe containing
  // only that field, wiping every rule the site had been taught.
  const read = await recipeToBuildOn(host)
  if (!read) return null
  const { cur } = read
  const next: Recipe = {
    domain: host,
    version: cur?.version ?? 1,
    fields: { ...(cur?.fields || {}) },
    chapters: cur?.chapters ?? null, // a previously learned list rule is kept as-is
    hidden: [...(cur?.hidden || [])], // and so is what this source does not offer
  }
  if (field && rule) next.fields[field] = rule
  try {
    recipes[host] = await api.saveRecipe(host, next)
  } catch (e) {
    store.error = e instanceof Error ? e.message : String(e)
    recipes[host] = next // keep the learned rule locally even if persisting failed
  }
  return recipes[host]
}

// ---- request/response over the preload (single in-flight per kind) ----
interface SnapWire {
  url: string
  fields: Record<string, string | string[]>
  cover: { data: string; contentType: string; sourceUrl: string } | null
}
let snapResolve: ((r: SnapWire | null) => void) | null = null

function requestSnapshot(fields: Record<string, FieldRule>): Promise<SnapWire | null> {
  const el = wv()
  if (!el) return Promise.resolve(null)
  return new Promise((resolve) => {
    snapResolve?.(null)
    snapResolve = resolve
    el.send?.('snapshot', JSON.parse(JSON.stringify({ fields })))
    setTimeout(() => { if (snapResolve === resolve) { snapResolve = null; resolve(null) } }, 20000)
  })
}

// ---- capture flows ----
const busy = ref(false)
const panel = ref<InstanceType<typeof CapturePanel> | null>(null)

// The explicit snapshot: recipe + page metadata → merge into the draft
// (auto/empty fields only — the merge invariant lives in draft.ts).
// A snapshot waiting on a decision: the page was read, but the draft is new and
// the library may already hold this work. Nothing is written until the human
// says which it is.
const heldFill = ref<Snapshot | null>(null)
const fillMatches = ref<{ id: string; title: string; score: number }[]>([])
function fillAnyway() {
  const s = heldFill.value
  heldFill.value = null
  fillMatches.value = []
  if (s) void applyFill(s)
}
function cancelFill() {
  heldFill.value = null
  fillMatches.value = []
}
async function applyFill(s: Snapshot) {
  const written = await mergeIntoDraft(s)
  panel.value?.showFlash(written.length
    ? `✓ filled: ${written.join(', ')}` : 'nothing new — manual fields are kept')
}

async function autofill() {
  const tab = active.value
  const d = draftState.cur
  if (!tab || !d) return
  busy.value = true
  try {
    const recipe = await recipeToApply(domain.value)
    const snap = await requestSnapshot(snapshotRules(recipe))
    if (draftState.cur !== d) return // another draft took its place meanwhile
    if (!snap) { panel.value?.showFlash('could not read the page'); return }
    // Clean captured values with the rules' SAVED flags, not the defaults —
    // including the separator a list-into-text field was taught, or autofill
    // would glue on the next page what the pick spaced out on this one.
    const flags: Record<string, CleanFlags> = {}
    for (const [key, rule] of Object.entries(recipe?.fields || {})) {
      flags[key] = { lower: !!rule.lower, stripCounts: !!rule.stripCounts, join: rule.join }
    }
    const s: Snapshot = {
      url: snap.url, domain: domain.value, recipeVersion: recipe?.version ?? 0,
      fields: snap.fields, flags, cover: snap.cover ?? undefined,
    }
    // Only for a draft that is not yet a record: filling one that already
    // targets a title is an edit of that title, and needs no second opinion.
    if (!d.targetId) {
      const name = String(s.fields.title || tab.title || '')
      const near = matchTitles(name, Object.values(store.cards), 0.55, 4)
      if (near.length) {
        heldFill.value = s
        fillMatches.value = near.map((m) => ({ id: m.t.id, title: m.t.title, score: m.score }))
        return
      }
    }
    await applyFill(s)
  } finally {
    busy.value = false
  }
}
// ONE field, from THIS page, added to what the draft already holds. Autofill
// answers "what does this page say about the title"; merge answers "what else
// does this page have", which is the only question a title spread over many
// pages can be asked.
async function mergeField(field: string) {
  const tab = active.value
  const d = draftState.cur
  if (!tab || !d || !isEditableField(field)) return
  busy.value = true
  try {
    const recipe = await recipeToApply(domain.value)
    const rule = snapshotRules(recipe)[field]
    if (!rule) { panel.value?.showFlash(`${field} is not taught on this site yet — pick it first`); return }
    const snap = await requestSnapshot({ [field]: rule })
    if (draftState.cur !== d) return
    const raw = snap?.fields[field]
    if (!snap || raw === undefined) { panel.value?.showFlash('could not read the page'); return }
    const added = await mergeCapture(field, raw, { lower: !!rule.lower, stripCounts: !!rule.stripCounts },
                                     { url: snap.url, recipeVersion: recipe?.version ?? 0 }, domain.value)
    panel.value?.showFlash(added ? `✓ ${field} +${added}` : `nothing new in ${field} on this page`)
    if (added) noteCaptureSource(domain.value, tab.url)
  } finally {
    busy.value = false
  }
}

async function mergeIntoDraft(s: Snapshot): Promise<string[]> {
  const d = draftState.cur
  if (!d) return []
  // cover arrived as URL-only (byte fetch failed)? hand it to the merge as a field
  const written = new Set<string>()
  const coverUrl = typeof s.fields.cover === 'string' ? s.fields.cover : ''
  const { cover: _drop, ...fields } = s.fields
  for (const f of await mergeSnapshotRuled({ ...s, fields })) written.add(f)
  if (draftState.cur !== d) return []
  if (!s.cover && coverUrl) {
    if (d.provenance.cover?.origin === 'auto' || d.cover.kind === 'none') {
      applyCoverUrlAuto(coverUrl, s.url, { url: s.url, recipeVersion: s.recipeVersion })
      written.add('cover')
    }
  }
  return [...written]
}

// pick mode
const pickingField = ref<PickField | null>(null)
const inspect = ref<{ field: string; chain: ChainNode[]; target: number; structural: string; anchor: string } | null>(null)
const probe = reactive<ProbeResult>({ count: 0, values: [], preview: '', pickedIndex: -1 })

function startPick(field: PickField) {
  const el = wv()
  if (!el) return
  if (pickingField.value === field) { pickingField.value = null; el.send?.('set-picking', false); return }
  pickingField.value = field
  inspect.value = null
  el.send?.('set-picking', true)
}
function repick() { wv()?.send?.('set-picking', true) }
function closeInspect() {
  // BOTH: `stop-inspect` drops the highlight, `set-picking false` leaves pick
  // mode itself — without the second one the page keeps its crosshair and the
  // next click is still swallowed by a pick nobody is waiting for.
  wv()?.send?.('stop-inspect')
  wv()?.send?.('set-picking', false)
  inspect.value = null
  pickingField.value = null
}
function onProbe(req: ProbeReq) {
  // page picks preview the FILTERED set — what capture would actually take
  const kind = pickingField.value === 'pages' ? 'pages' : ''
  wv()?.send?.('preview', JSON.parse(JSON.stringify({ ...req, kind, filter: { ...pageFilter } })))
}
// re-teaching starts from the field's stored cleanup flags
const savedRule = computed(() => {
  const field = inspect.value?.field
  const rule = field ? recipes[domain.value]?.fields[field] : undefined
  return rule ? { lower: !!rule.lower, stripCounts: !!rule.stripCounts } : undefined
})

async function onUse(result: PickUse) {
  const ins = inspect.value
  const tab = active.value
  if (!ins || !tab) return
  const host = domain.value
  // page capture teaches one selector that is not a draft field: the page
  // images. It persists in the domain's recipe, so the site stays taught.
  if (ins.field === 'pages') {
    await saveRecipeField(host, 'pages', {
      mode: 'list',
      candidates: [{ kind: 'css', selector: result.selector, attr: 'src', note: 'picked' }],
    })
    pageCapture.selector = result.selector
    pageCapture.domain = host
    closeInspect()
    panel.value?.showFlash(`✓ page images taught (${result.values.length} on this page)`)
    if (pageCapture.active) scanNow(pageCapture.tabId)
    return
  }
  const field = ins.field as EditableField
  const d = draftState.cur
  // The learned rule, most-reliable first: the row-label anchor (when the user
  // kept it on) is position-independent, so reordered info rows on another page
  // cannot shift the match; then the picked selector, then generated fallbacks.
  const attr = field === 'cover' ? 'src' : undefined
  const candidates: Candidate[] = []
  if (result.useAnchor && ins.anchor) {
    candidates.push({ kind: 'anchor', selector: ins.anchor, attr, note: 'label' })
  }
  candidates.push({ kind: 'css', selector: result.selector, attr, note: 'picked' })
  if (ins.structural && ins.structural !== result.selector) {
    candidates.push({ kind: 'css', selector: ins.structural, attr, note: 'structural' })
  }
  candidates.push(...(OG_FALLBACKS[field] || []))
  const rule: FieldRule = {
    mode: result.mode, index: result.index,
    lower: result.lower, stripCounts: result.stripCounts, candidates,
  }
  const saved = await saveRecipeField(host, field, rule)
  const prov = { url: tab.url, recipeVersion: saved?.version ?? 0 }
  // the site stays taught either way; the value lands only in the draft it was picked for
  const same = () => !!d && draftState.cur === d
  if (!same()) { closeInspect(); return }
  if (field === 'cover') {
    // bytes through the page context; URL-only if the fetch is refused
    const snap = await requestSnapshot({ cover: rule })
    if (!same()) { closeInspect(); return }
    if (snap?.cover) applyCoverCapture(snap.cover, prov)
    else if (typeof snap?.fields.cover === 'string' && snap.fields.cover) applyCoverUrlAuto(snap.fields.cover, tab.url, prov)
    else panel.value?.showFlash('could not resolve the cover image')
  } else {
    await applyCapture(field, result.mode === 'list' ? result.values : result.values[0] ?? '',
      { lower: result.lower, stripCounts: result.stripCounts }, prov, host)
  }
  if (same()) noteCaptureSource(host, tab.url) // a per-field pick binds the source too
  closeInspect()
}

// ---- page capture: scan the reader page, fetch what the vault lacks ----
interface ScanWire { url: string; urls: string[]; relaxed?: string }
interface PageImage { url: string; data: string; contentType: string }

let bytesResolve: ((imgs: PageImage[]) => void) | null = null
let byteBuf: PageImage[] = []
let onByte: ((done: number) => void) | null = null

function scanNow(tabId: string | null) {
  if (!tabId || !pageCapture.selector) return
  wvRefs.get(tabId)?.send?.('scan-pages', JSON.parse(JSON.stringify(
    { selector: pageCapture.selector, filter: { ...pageFilter } })))
}
function requestBytes(tabId: string, urls: string[], progress: (done: number) => void): Promise<PageImage[]> {
  const el = wvRefs.get(tabId)
  if (!el) return Promise.resolve([])
  return new Promise((resolve) => {
    bytesResolve?.([])
    byteBuf = []
    onByte = progress
    let settled = false
    const done = (imgs: PageImage[]) => {
      if (settled) return
      settled = true
      if (bytesResolve === done) bytesResolve = null
      onByte = null
      byteBuf = [] // page bytes are megabytes each — never keep them around
      window.clearTimeout(timer)
      resolve(imgs)
    }
    bytesResolve = done
    // generous: a long chapter of big pages fetches sequentially by design
    const timer = window.setTimeout(() => done(byteBuf.slice()), 180000)
    el.send?.('fetch-pages', JSON.parse(JSON.stringify({ urls })))
  })
}

// SCANNING AND FETCHING ARE SEPARATE. A page is seen in a moment; storing it
// takes seconds, and the reader does not wait. So a scan only ever QUEUES what
// it saw — fetching drains that queue behind the human. Skipping a scan because
// the previous page was still downloading is exactly how pages went missing.
// Every queued page carries the entry it was scanned for, so finishing a chapter
// while its last pages are still downloading lands them in THAT chapter while
// the next one is already being read — the queue is never re-pointed.
interface QueuedPage {
  key: string; url: string; pageUrl: string
  titleId: string; chapterId: string; label: string
}
const queued = new Map<string, QueuedPage>()
const stored = new Set<string>() // keys the vault is known to hold — never asked about twice
let draining = false
const PAGE_BATCH = 6
const slot = (chapterId: string, key: string) => `${chapterId}|${key}`

// The known-keys set only has to outlive the entries still in flight: arming a
// fresh session with an empty queue starts it over.
watch(() => pageCapture.active, (on) => { if (on && !queued.size) stored.clear() })

function onPagesScan(scan: ScanWire, tabId: string) {
  const st = pageCapture
  // only the tab the capture was ARMED on: another tab's images are not this
  // chapter's pages, whichever tab happens to be in front
  if (!st.active || tabId !== st.tabId || !st.titleId || !st.chapterId) return
  // the taught selector matched nothing but a looser one did (a per-page state
  // class) — adopt the version that works, and remember it against the domain
  // the capture was ARMED on, never whatever site is in front now
  if (scan.relaxed && scan.relaxed !== st.selector) {
    st.selector = scan.relaxed
    if (st.domain) {
      void saveRecipeField(st.domain, 'pages', {
        mode: 'list',
        candidates: [{ kind: 'css', selector: scan.relaxed, attr: 'src', note: 'picked' }],
      })
    }
  }
  // dedup by the image's NAME: CDN tokens rotate, file names don't
  let fresh = 0
  for (const url of scan.urls) {
    const key = pageKeyFor(url)
    const at = slot(st.chapterId, key)
    if (stored.has(at) || queued.has(at)) continue
    queued.set(at, {
      key, url, pageUrl: scan.url,
      titleId: st.titleId, chapterId: st.chapterId, label: st.label,
    })
    fresh++
  }
  if (!fresh) {
    if (!queued.size && !draining) {
      st.status = scan.urls.length
        ? `ch. ${st.label} — this page is already stored (${st.added} captured)`
        : `ch. ${st.label} — no page images here (${st.added} stored)`
    }
    return
  }
  void drainQueue()
}

const backlog = () => (queued.size ? ` · ${queued.size} queued` : '')

async function drainQueue(): Promise<void> {
  const st = pageCapture
  if (draining) return
  // Finishing a chapter STOPS THE SCANNING, not the storing: pages already read
  // are already the chapter's, and each one carries the entry it belongs to. So
  // a drain runs the queue out whether or not the session is still armed — the
  // panel just stops narrating once it is not.
  draining = true
  if (st.active) { st.busy = true; st.error = '' }
  let failed: { chapterId: string; batch: [string, QueuedPage][] } | null = null
  try {
    while (queued.size) {
      // Oldest first, so pages reach the vault in the order they were read, and
      // one batch is one page of one entry: its recorded source URL has to be the
      // page those images actually came from.
      const all = [...queued.entries()]
      const head = all[0][1]
      const from = head.pageUrl
      const run = { titleId: head.titleId, chapterId: head.chapterId, label: head.label, tabId: st.tabId }
      // a still-armed entry reports its running total; a finished one says so —
      // and a stopped session says nothing at all
      const say = (text: string) => {
        if (!st.active) return
        st.status = run.chapterId === st.chapterId
          ? `ch. ${run.label} — ${text}` : `finishing ch. ${run.label} — ${text}`
      }
      const batch = all
        .filter(([, p]) => p.chapterId === run.chapterId && p.pageUrl === from)
        .slice(0, PAGE_BATCH)
      failed = { chapterId: run.chapterId, batch }
      const known = new Set(await api.knownPages(run.titleId, run.chapterId, batch.map(([, p]) => p.key)))
      for (const [at, p] of batch) {
        if (!known.has(p.key)) continue
        stored.add(at)
        queued.delete(at)
      }
      const wanted = batch.filter(([, p]) => !known.has(p.key))
      if (!wanted.length) {
        say(`already stored (${st.added} pages)${backlog()}`)
        continue
      }
      // THE SHELL fetches http(s) images: the main process carries the session's
      // cookies and the reader page as Referer, and is not bound by the site's
      // CORS — an in-page fetch of the site's own CDN usually is. blob:/data:
      // pages exist only inside the page, so those go the preload route.
      const bag = new Map<string, PageImage>()
      let done = 0
      let why = ''
      for (const [, page] of wanted) {
        if (!/^https?:/i.test(page.url)) continue
        const got = await window.longbox?.fetchImage?.(page.url, page.pageUrl)
          .catch((e): { data?: string; contentType?: string; error?: string } => ({ error: String(e) }))
        if (got?.data) bag.set(page.url, { url: page.url, data: got.data, contentType: got.contentType || '' })
        else why = why || got?.error || 'no shell bridge'
        say(`fetching ${++done}/${wanted.length}${backlog()}`)
      }
      const retry = wanted.filter(([, p]) => !bag.has(p.url)).map(([, p]) => p.url)
      if (retry.length && run.tabId) {
        const fromPage = await requestBytes(run.tabId, retry, (n) => {
          say(`fetching ${done + n}/${wanted.length}${backlog()}`)
        })
        for (const img of fromPage) bag.set(img.url, img)
      }
      // Whatever came back is stored; whatever did not leaves the queue WITHOUT
      // being marked stored — re-reading that page finds it again, and the drain
      // cannot spin on an image the site will not serve.
      const fetched = wanted.filter(([, p]) => bag.has(p.url))
      const payload = fetched.map(([, p]) => ({ key: p.key, ...bag.get(p.url) as PageImage }))
      for (const [at] of wanted) queued.delete(at)
      if (!payload.length) {
        st.error = `could not fetch ${wanted.length} image(s)${why ? ` — ${why}` : ''}`
        continue
      }
      const saved = await api.capturePages(run.titleId, run.chapterId, from, payload)
      cache([saved])
      for (const [at] of fetched) stored.add(at)
      // base64: four characters for every three bytes
      pagesStored(run.chapterId, payload.length, Math.round(payload.reduce((n, p) => n + p.data.length, 0) * 0.75), from)
      const total = saved.chapters.find((c) => c.id === run.chapterId)?.pages
      // the vault is authoritative about what it stored — never a local guess
      if (run.chapterId === st.chapterId) st.added = total ?? st.added + payload.length
      say(`${total ?? payload.length} pages captured${backlog()}`)
      if (payload.length < wanted.length) {
        st.error = `${wanted.length - payload.length} image(s) could not be fetched${why ? ` — ${why}` : ''}`
      }
    }
  } catch (e) {
    const status = e instanceof ApiError ? e.status : 0
    // 404: the row was deleted. 409: its archive cannot take pages. Either way
    // the armed entry is gone, and re-reading the same page would re-download
    // its images from the site every 2.5s — end the session instead.
    if (status === 404 || status === 409) {
      queued.clear()
      stopCaptureFor({ chapterId: failed?.chapterId })
      store.error = status === 404
        ? 'the chapter this capture was armed on no longer exists — capture stopped'
        : 'this chapter cannot take captured pages (its archive is not editable) — capture stopped'
    } else if (failed) {
      // a transient failure costs the batch it happened on, nothing else: a
      // chapter still draining behind this one keeps its pages
      for (const [at] of failed.batch) queued.delete(at)
      if (st.active) st.error = e instanceof Error ? e.message : String(e)
    }
  } finally {
    draining = false
    st.busy = false
    void recordSittings()
    // pages that arrived while this drain was finishing
    if (queued.size) window.setTimeout(() => { void drainQueue() }, 0)
  }
}

// What was captured into an entry goes into Activity's history, once its last
// page is in the vault. An entry deleted meanwhile has nothing to remember.
async function recordSittings(closing = false, keepalive = false) {
  const waiting = new Set([...queued.values()].map((p) => p.chapterId))
  await Promise.all(sittingsOver((id) => !closing && (draining || waiting.has(id))).map((s) =>
    api.recordCapture({ titleId: s.titleId, chapterId: s.chapterId, pages: s.pages, size: s.size, pageUrl: s.pageUrl,
      seconds: Math.round((s.last - s.began) / 1000) }, keepalive).catch(() => { /* the entry is gone */ })))
}
// a sitting the window closes on is over too
onLastWrite((keepalive) => {
  stopPageCapture()
  return recordSittings(true, keepalive)
})

// A reader page keeps loading images while the human scrolls (long strips,
// lazy loaders), so the page is re-scanned on a slow tick as well as on
// navigation. A scan that finds nothing new costs no requests and no writes.
let captureTimer: number | undefined
watch(() => pageCapture.active, (on) => {
  window.clearInterval(captureTimer)
  if (!on) return void recordSittings()
  scanNow(pageCapture.tabId)
  captureTimer = window.setInterval(() => {
    scanNow(pageCapture.tabId)
    void drainQueue()
  }, 2500)
}, { immediate: true })
onBeforeUnmount(() => window.clearInterval(captureTimer))

// ---- webview events ----
function onIpc(e: any, tabId: string) {
  const msg = e.args?.[0]
  switch (e.channel) {
    case 'page-press':
      window.dispatchEvent(new Event(PAGE_PRESS))
      break
    case 'inspect':
      if (tabId === browser.activeId && pickingField.value) {
        inspect.value = {
          field: pickingField.value, chain: msg.chain, target: msg.target,
          structural: msg.structural || '', anchor: msg.anchor || '',
        }
      }
      break
    case 'preview-result':
      probe.count = msg.count
      probe.values = msg.values || []
      probe.preview = msg.preview || ''
      probe.pickedIndex = msg.pickedIndex ?? -1
      break
    case 'snapshot-result':
      // like every other channel: only the tab we asked may answer
      if (tabId !== browser.activeId) break
      snapResolve?.(msg as SnapWire)
      snapResolve = null
      break
    case 'pages-scan':
      onPagesScan(msg as ScanWire, tabId)
      break
    case 'page-bytes':
      if (msg && !msg.failed) byteBuf.push(msg as PageImage)
      onByte?.(byteBuf.length)
      break
    case 'pages-fetched':
      bytesResolve?.(byteBuf)
      bytesResolve = null
      onByte = null
      break
    case 'cancel':
      if (tabId === browser.activeId) pickingField.value = null
      break
    case 'history': {
      const el = wvRefs.get(tabId)
      if (msg === 'back' && el?.canGoBack?.()) el.goBack()
      else if (msg === 'forward' && el?.canGoForward?.()) el.goForward()
      break
    }
    case 'open-tab': {
      // middle-click / ctrl+click arrives as background — the current page stays fronted
      const req = typeof msg === 'string' ? { url: msg, background: false } : (msg as { url: string; background?: boolean })
      openFromPage(req.url, !!req.background, tabId)
      break
    }
    case 'pw-form':
      pwFields.set(tabId, Number(msg?.fields) || 0)
      break
    case 'fit-count':
      fitCount.set(tabId, msg ? { fitted: Number(msg.fitted) || 0, matched: Number(msg.matched) || 0 } : null)
      break
    case 'fit-picked': {
      const host = hostOf(tabById(tabId)?.url || '')
      if (!host || typeof msg?.selector !== 'string' || !msg.selector) break
      picked(host, msg.selector, Number(msg.width) || 0)
      tellFit(tabId) // before the watch's turn: the page says at once how it went
      try { wvRefs.get(tabId)?.send?.('fit-picked-applied') } catch { /* gone */ }
      break
    }
    case 'fit-header': {
      const host = hostOf(tabById(tabId)?.url || '')
      const h = Number(msg)
      if (!host || !fitSites[host] || !Number.isFinite(h)) break
      // none found leaves what was typed
      if (h > 0) setFit(host, { offset: h })
      else if (tabId === browser.activeId) fitNote.value = 'No bar fixed along the top of this page'
      break
    }
    case 'pw-field': {
      const was = fieldAt.value
      const box = msg ? [msg.n, msg.x, msg.y, msg.w, msg.h].map(Number) : []
      if (!msg || !box.every(Number.isFinite) || tabId !== browser.activeId || quiet.has(tabId)) {
        if (was?.tabId === tabId) fieldAt.value = null
        break
      }
      const [n, x, y, w, h] = box
      const same = was?.tabId === tabId && was.n === n ? was : null
      // only the owner's own click or Tab opens a list; a move follows one that is open
      if (!msg.fresh && !same) break
      const moved = !same || Math.max(Math.abs(same.x - x), Math.abs(same.y - y), Math.abs(same.w - w),
        Math.abs(same.h - h)) > 2
      fieldAt.value = { tabId, n, x, y, w, h, at: moved ? Date.now() : same.at }
      break
    }
  }
}
function onNav(e: any, tabId: string) {
  if (fieldAt.value?.tabId === tabId) fieldAt.value = null
  quiet.delete(tabId)
  if (e?.url) onTabNavigated(tabId, e.url)
  // flipping to the next page IS the capture trigger — in the armed tab only
  if (pageCapture.active && tabId === pageCapture.tabId) {
    // an in-page fetch loop dies with the document it runs in: settle it with
    // what already arrived instead of waiting out its timeout
    bytesResolve?.(byteBuf.slice())
    // a full load answers on dom-ready; an in-page one keeps the document, so
    // its scan has to be asked for here
    window.setTimeout(() => scanNow(tabId), 300)
  }
}
// an in-page navigation of a frame inside the page is not the tab's: the tab's
// address — what the bar shows, what a login is checked against — is its top
// frame's alone
function onNavInPage(e: any, tabId: string) {
  if (e?.isMainFrame === false) return
  onNav(e, tabId)
  tellFit(tabId, true) // a reader turning pages in place: the new ones are fitted, from the first
}
function onReady(tabId: string) {
  if (tabId === browser.activeId) tellShown()
  const tab = tabById(tabId)
  const view = wvRefs.get(tabId)
  // Zoom is remembered by the ENGINE, per origin, and it survives a restart —
  // so a fresh tab on a site you once zoomed opens zoomed while the tab thinks
  // it is at 100%, and the readout lies. Take what the view actually has;
  // apply ours only when this tab has since chosen otherwise.
  if (tab && view) {
    if (tab.zoom !== 1) view.setZoomFactor?.(tab.zoom)
    else {
      const actual = view.getZoomFactor?.()
      if (typeof actual === 'number' && actual > 0) tab.zoom = actual
      else if (actual && typeof actual.then === 'function') {
        void actual.then((z: number) => { if (z > 0) tab.zoom = z })
      }
    }
  }
  // zoom and mute are properties of the LIVE view, so a fresh document has to
  // be told both again — otherwise a muted tab starts shouting on every reload
  if (tab?.muted) wvRefs.get(tabId)?.setAudioMuted?.(true)
  tellFit(tabId)
  // the preload of the new document is live only now — an earlier scan request
  // would have been sent into the previous one
  if (pageCapture.active && tabId === pageCapture.tabId) scanNow(tabId)
}
</script>

<template>
  <div class="bw">
    <!-- tabs live in the app's single top strip (App.vue) — here only the toolbar -->
    <!-- toolbar -->
    <div class="chrome toolbar">
      <span class="iconbtn plain" title="Back" @click="nav('back')"><Icon name="back" :size="14" /></span>
      <span class="iconbtn plain" title="Forward" @click="nav('forward')"><Icon name="forward" :size="14" /></span>
      <span class="iconbtn plain" title="Reload (F5) · Shift for a cache bypass"
            @click="nav($event.shiftKey ? 'reload-hard' : 'reload')">
        <Icon name="refresh" :size="14" />
      </span>
      <span class="iconbtn plain" title="Home" @click="goHomePage"><Icon name="home" :size="14" /></span>
      <div class="inbox url">
        <Icon name="lock" :size="12" :style="{ color: isHttps ? 'var(--good)' : 'var(--tx3)' }" />
        <input ref="addrEl" v-model="addr" class="in mono" placeholder="Search or type a URL" @keydown.enter="go"
               @copy="copyAddress" @cut="copyAddress" />
      </div>
      <ToolbarPopover v-if="isElectron" ref="keyPop" :tone="keyTone" :title="keyTitle" @closed="countLogins">
        <template #button><Icon name="key" :size="14" /><span v-if="keyCount" class="meta">{{ keyCount }}</span></template>
        <template #default="{ close }">
          <LoginsPanel :origin="pageOrigin" :guest="guestNow" @close="close" @changed="countLogins" />
        </template>
      </ToolbarPopover>
      <!-- a click saves the page and says where; the LIST of a site's links
           lives in the rail, where you go to open one -->
      <ToolbarPopover :title="starTitle" :width="320">
        <template #button><Icon name="star" :size="14" :fill="savedHere ? 'var(--fav)' : 'none'" /></template>
        <template #default="{ close }">
          <SavedPage :domain="domain" :url="active?.url || ''" :title="active?.title || ''" @close="close" />
        </template>
      </ToolbarPopover>
      <!-- what ad blocking does on this page, and its switches -->
      <ToolbarPopover v-if="adblock" :tone="shieldOn ? 'good' : 'quiet'" :title="shieldTitle">
        <template #button><Icon name="shield" :size="14" /><span v-if="shieldOn && blockedHere" class="meta">{{
          blockedHere > 999 ? '999+' : blockedHere }}</span></template>
        <AdblockPanel :state="adblock" :domain="domain" :paused="pausedEntry" :blocked="blockedHere"
                      @set="setAdblock" @update="updateLists" />
      </ToolbarPopover>
      <!-- a reader's pages at the window's height, on this site -->
      <ToolbarPopover v-if="isElectron && domain" :tone="fitHere?.on && fitNow?.fitted ? 'lit' : 'quiet'" :title="fitTitle">
        <template #button><Icon name="fitheight" :size="14" /><span v-if="fitHere?.on && fitNow?.fitted" class="meta">{{
          fitNow.fitted }}</span></template>
        <template #default="{ close }">
          <FitPanel :domain="domain" :site="fitHere" :count="fitNow" :note="fitNote" @pick="close(); fitPick()" @set="setFit(domain, $event)"
                    @detect="fitDetect" @first="close(); fitFirst()" @forget="forgetFit(domain)" />
        </template>
      </ToolbarPopover>
      <span class="bsep"></span>
      <span class="iconbtn plain" :class="{ on: browser.panelOpen }" title="Toggle capture panel" @click="browser.panelOpen = !browser.panelOpen"><Icon name="panel" :size="14" /></span>
      <!-- what is not worth a permanent slot: zoom (three of them), find (it is
           on Ctrl+F anyway) and devtools -->
      <MenuButton plain title="More" :width="260">
        <template #default="{ close }">
          <div class="zrow">
            <span class="zlbl">Zoom</span>
            <div style="flex:1"></div>
            <span class="iconbtn plain" title="Zoom out" @click="zoomStep(-1)"><Icon name="minus" :size="14" /></span>
            <span class="meta zlevel" title="Reset zoom" @click="zoomReset">{{ Math.round((active?.zoom ?? 1) * 100) }}%</span>
            <span class="iconbtn plain" title="Zoom in" @click="zoomStep(1)"><Icon name="plus" :size="14" /></span>
          </div>
          <div class="sep"></div>
          <button class="item" @click="close(); openFind()"><Icon name="search" :size="14" />Find in page<span class="kbd">Ctrl+F</span></button>
          <button class="item" @click="close(); devtools()"><Icon name="code" :size="14" />Open DevTools</button>
        </template>
      </MenuButton>
    </div>

    <Teleport v-if="store.view === 'browser'" to="#siderail">
      <BrowserRail :domain="domain" />
    </Teleport>

    <div v-if="!isElectron" class="notice">
      <div class="title">The browser runs in the desktop app</div>
      <div class="prose">The embedded browser and visual picker need Electron. Launch with <span class="mono">python run.py</span>.</div>
    </div>
    <div v-else-if="!active" class="notice">
      <div class="title">No open tabs</div>
      <button class="btn accent" @click="newTab()"><Icon name="plus" :size="14" />New tab</button>
    </div>

    <div v-else class="split">
      <div class="pagearea">
        <!-- over the page, not above it: the page is never resized by it, so it
             cannot tell from its own size whether a password it sent is the saved one -->
        <SaveLoginBar v-if="activeOffer" :key="activeOffer.guestId" :offer="activeOffer"
                      @answered="offerAnswered" />
        <InlineFill v-if="fieldAt && suggestInForms" :field="fieldAt" :origin="pageOrigin" :guest="guestNow"
                    @close="fieldAt = null" @dismiss="dismissFill" @manage="manageLogins" />
        <!-- allowpopups: a page's new-tab link reaches the shell, which makes it a tab
             (or, for a sign-in popup, a window of its own).
             None while the vault is gone: a page writes into the vault's browser profile. -->
        <webview
          v-for="t in pages" :key="t.id" :ref="wvRef(t.id)" allowpopups
          v-show="t.id === browser.activeId" :src="t.initialUrl" class="wv"
          :class="{ full: t.id === fullTab }" :style="t.id === fullTab ? screenBox() : undefined"
          @enter-html-full-screen="fullTab = t.id"
          @leave-html-full-screen="leaveFull"
          @ipc-message="onIpc($event, t.id)"
          @did-navigate="onNav($event, t.id)"
          @did-navigate-in-page="onNavInPage($event, t.id)"
          @page-title-updated="setTabTitle(t.id, $event.title || '')"
          @page-favicon-updated="setTabIcon(t.id, $event.favicons || [])"
          @did-start-loading="setTabLoading(t.id, true)"
          @did-stop-loading="setTabLoading(t.id, false)"
          @dom-ready="onReady(t.id)"
          @found-in-page="onFound"
          @media-started-playing="setTabAudible(t.id, true)"
          @media-paused="setTabAudible(t.id, false)"
        />
        <!-- find in page: over the DOCUMENT, inside the box the page occupies —
             anchored to the view it would otherwise cover the toolbar and rail -->
        <div v-if="findOpen" class="findbar">
          <input ref="findEl" v-model="findText" class="in small findin" placeholder="Find in page"
                 @keydown.enter="findNext(!$event.shiftKey)" @keydown.esc="closeFind" />
          <span class="meta fcount">{{ findCount.total ? `${findCount.active}/${findCount.total}` : '0/0' }}</span>
          <span class="fsep"></span>
          <span class="iconbtn small plain" @click="findNext(false)"><Icon name="back" :size="12" style="transform:rotate(90deg)" /></span>
          <span class="iconbtn small plain" @click="findNext(true)"><Icon name="forward" :size="12" style="transform:rotate(90deg)" /></span>
          <span class="iconbtn small plain" @click="closeFind"><Icon name="x" :size="12" /></span>
        </div>
        <div v-if="pickingField && !inspect" class="pickhint">
          Click the <b>{{ pickingField }}</b> on the page · Esc to cancel
        </div>
      </div>

      <!-- right dock: the inspector during a pick, otherwise THE draft -->
      <div v-show="browser.panelOpen" class="dock">
        <PickInspector
          v-if="inspect"
          :field="inspect.field" :chain="inspect.chain" :target="inspect.target" :probe="probe"
          :anchor="inspect.anchor" :saved="savedRule"
          @probe="onProbe" @use="onUse" @repick="repick" @cancel="closeInspect"
        />
        <CapturePanel
          v-show="!inspect" ref="panel"
          :has-page="!!active && !!domain" :busy="busy"
          :page-url="active?.url || ''" :page-title="active?.title || ''"
          :domain="domain" :hidden-fields="sourceHidden"
          @autofill="autofill" @capture="startPick($event)" @merge="mergeField($event)"
          :fill-matches="fillMatches" @fill-anyway="fillAnyway" @fill-cancel="cancelFill"
          @hide-field="setSourceHidden"
        />
      </div>
    </div>
  </div>
</template>

<style scoped>
.bw { display: flex; flex-direction: column; height: 100%; min-height: 0; }

.toolbar { gap: var(--sp-1); }
.url { flex: 1; min-width: 0; margin: 0 4px; }
.bsep { width: 1px; height: 20px; background: var(--line); flex: none; margin: 0 4px; }
/* the overflow's own rows: a zoom stepper is not a menu command */
.zrow { display: flex; align-items: center; gap: 4px; height: 34px; padding: 0 9px; color: var(--tx2); }
.zlbl { font: 500 var(--fs-ui)/1 var(--sans); }
.kbd { margin-left: auto; font: 500 var(--fs-meta)/1 var(--mono); color: var(--tx3); border: 1px solid var(--line); border-radius: var(--r-in); padding: 3px 5px; }
.zlevel { width: 38px; text-align: center; cursor: pointer; }
.zlevel:hover { color: var(--tx); }

/* Top-right of the PAGE AREA and floating over it, the way every browser puts
   it: a band in the layout would move the page the moment you searched it, and
   anchoring it to the whole view put it over the toolbar and the rail instead
   of over the document it searches. */
.findbar { position: absolute; top: 10px; right: 16px; z-index: var(--z-sticky); display: flex; align-items: center; gap: 4px; padding: 5px 6px; background: var(--panel); border: 1px solid var(--line); border-radius: var(--r-box); box-shadow: var(--sh-2); color: var(--tx3); }
.findin { width: 210px; }
.fcount { min-width: 40px; text-align: center; }
.fsep { width: 1px; height: 18px; background: var(--line); margin: 0 3px; flex: none; }

.notice { flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 10px; }

.split { flex: 1; min-height: 0; display: flex; }
.pagearea { flex: 1; min-width: 0; position: relative; display: flex; overflow: hidden; }
.wv { flex: 1; min-width: 0; border: none; }
/* over the whole app — a dialog can only be asked from what it covers; the
   vault-lost veil, later in the DOM on the same layer, still shows over it */
.wv.full { position: fixed; left: 0; top: 0; z-index: var(--z-veil); }
.pickhint { position: absolute; top: 12px; left: 50%; transform: translateX(-50%); background: var(--accent); color: var(--accent-ink); font: 600 var(--fs-ui)/1 var(--sans); padding: 9px 14px; border-radius: var(--r-box); box-shadow: var(--sh-2); pointer-events: none; }
.dock { width: 344px; flex: none; display: flex; flex-direction: column; min-height: 0; border-left: 1px solid var(--line); background: var(--bg2); }
.dock :deep(.cp) { border-left: none; width: 100%; flex: 1; }
</style>
