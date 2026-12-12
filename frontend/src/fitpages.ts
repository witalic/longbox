// A reader's pages at the window's height (design/fit-pages-mockup.html): page
// images picked once on a site, drawn a window high, the scroll stopping at
// each and the reader's own keys going a page. What is kept is each site's
// settings, with the window's preferences in the vault; the page's part is in
// shell/pick-preload.js, which knows no site but the one it is told of.
import { reactive } from 'vue'
import { bindingsFor } from './keys'
import { isRecord, readLocal, writeLocal } from './local'

export interface FitSite {
  on: boolean          // off: kept, not used
  selector: string     // the page images ('' until one is picked)
  minWidth: number     // narrower images (logos, avatars) are not pages
  offset: number       // the site's own bar along the top, in px
  focus: boolean       // the scroll stops at each page
  keys: boolean        // the reader's keys go a page
  autoFocus: boolean   // a page opens at its first page
  dim: boolean
  dimLevel: number     // 0–100
  dimInactive: boolean // the pages beside the one in front fade
  unclamp: boolean     // the frames around the pages let go of their sizes
}
export const FIT_DEFAULTS: FitSite = {
  on: true, selector: '', minWidth: 300, offset: 0, focus: true, keys: true, autoFocus: true,
  dim: true, dimLevel: 85, dimInactive: false, unclamp: true,
}

const KEY = 'lb.fitPages'
// A stored site read as what it must be: a field of the wrong kind takes its default.
export function fitSiteOf(v: unknown): FitSite | null {
  if (!isRecord(v)) return null
  const out = { ...FIT_DEFAULTS }
  for (const k of Object.keys(FIT_DEFAULTS) as (keyof FitSite)[]) {
    const x = v[k]
    if (typeof x === typeof FIT_DEFAULTS[k] && (typeof x !== 'number' || Number.isFinite(x))) (out as Record<string, unknown>)[k] = x
  }
  out.dimLevel = Math.min(100, Math.max(0, out.dimLevel))
  out.minWidth = Math.max(0, out.minWidth)
  out.offset = Math.max(0, out.offset)
  return out
}
function read(): Record<string, FitSite> {
  const raw = readLocal(KEY, isRecord, {})
  return Object.fromEntries(Object.entries(raw).flatMap(([host, v]) => {
    const site = fitSiteOf(v)
    return site ? [[host, site]] : []
  }))
}

export const fitSites = reactive<Record<string, FitSite>>(read())
const keep = () => writeLocal(KEY, { ...fitSites })

export function setFit(host: string, change: Partial<FitSite>): void {
  if (!host) return
  fitSites[host] = fitSiteOf({ ...(fitSites[host] ?? FIT_DEFAULTS), ...change })!
  keep()
}
export function forgetFit(host: string): void {
  delete fitSites[host]
  keep()
}
// a page picked: its kind is the pages, and an image as narrow as it is still one
export function picked(host: string, selector: string, width: number): void {
  const now = fitSites[host]?.minWidth ?? FIT_DEFAULTS.minWidth
  setFit(host, { selector, on: true, ...(width && width < now ? { minWidth: Math.max(100, Math.floor(width * 0.8)) } : {}) })
}

// What a page of `host` is told: its settings with the reader's keys, or null
// where nothing fits. A plain copy: it crosses into the page.
export function fitWire(host: string): (FitSite & { next: string[]; prev: string[] }) | null {
  const site = fitSites[host]
  if (!site?.on || !site.selector) return null
  return JSON.parse(JSON.stringify({ ...site, next: bindingsFor('reader.next'), prev: bindingsFor('reader.prev') }))
}
