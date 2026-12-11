// The owner's layer over the sites — their groups, the links kept under each,
// the folders the links are in (design/sources.md) — as the window changes it:
// the browser's star and rail, and the Sources page with its two windows.
import { reactive, ref } from 'vue'
import { api } from './api'
import { askConfirm } from './confirm'
import { noteSourceWrite, refreshSources, sourceGroupNames, sourcesKnown, store } from './store'
import { hostOf, type SitePrefs, type Source, type SourceLayer } from './data'

export const siteOf = (domain: string) => store.sources.find((s) => s.domain === domain)
export const many = (n: number, one: string) => `${n} ${one}${n === 1 ? '' : 's'}`

// An address as it was typed, whole — its scheme may be left out — and the
// site it is on, '' when it is no page's address: without a scheme, a lone
// word is not taken for one.
export const wholeAddress = (typed: string) => (/^[a-z][\w+.-]*:\/\//i.test(typed.trim()) ? typed.trim() : `https://${typed.trim()}`)
export function siteTyped(typed: string): string {
  const url = wholeAddress(typed), host = /^https?:/i.test(url) ? hostOf(url) : ''
  return url === typed.trim() || host.includes('.') || host === 'localhost' ? host : ''
}

// Where the Sources page stands: the one site it is narrowed to ('': all), the
// one folder ('': all; NO_FOLDER: the links in none), and the lines turned from
// how they start — a site starts open, a folder shut. Kept while the window is,
// so leaving the page and coming back finds it so.
export const NO_FOLDER = ' ' // no folder's name: a name is trimmed
export const sourcesPage = reactive({ site: '', folder: '', turned: new Set<string>() })
export const siteLine = (domain: string) => `s ${domain}`
export const folderLine = (domain: string, folder: string) => `f ${domain} ${folder}`
// what is unfolded in the browser's rail, by the same names: kept as long
export const railOpen = reactive<Record<string, boolean>>({})

// One write at a time, each built on the answer to the one before it (`work`
// runs when its turn comes): a site's links go over as a whole list, and two
// built on the same list would lose one of the changes. Null: nothing to write.
// True once written; an error is told.
let last: Promise<unknown> = Promise.resolve()
export function writeSources(work: () => Promise<Source[]> | null): Promise<boolean> {
  const turn = last.then(async () => {
    if (!sourcesKnown()) return false
    noteSourceWrite()
    try {
      const got = await work()
      if (got) store.sources = got
      return true
    } catch (e) {
      store.error = e instanceof Error ? e.message : String(e)
      return false
    } finally {
      noteSourceWrite()
    }
  })
  last = turn
  return turn
}

// ---- a change, the answer that says it is done, and taking it back ----

const PREFS = ['group', 'bookmarks', 'folders', 'saveTo', 'frozen', 'homepage'] as const
const NOTHING: Required<SitePrefs> = { group: '', bookmarks: [], folders: [], saveTo: '', frozen: false, homepage: '' }

// What everything a layer speaks of holds now, in the same words.
function heldNow(layer: SourceLayer): SourceLayer {
  const sites = Object.entries(layer.sites ?? {}).map(([domain, prefs]) => {
    const held = siteOf(domain) ?? NOTHING
    return [domain, Object.fromEntries(PREFS.filter((k) => k in prefs).map((k) => [k, held[k]]))] as const
  })
  return {
    sites: Object.fromEntries(sites),
    ...(layer.groups && { groups: [...store.sourceGroups] }),
    ...(layer.order && { order: store.sources.map((s) => s.domain) }),
  }
}

const same = (a: SourceLayer, b: SourceLayer) => JSON.stringify(a) === JSON.stringify(b)

// A layer written — if what it replaces is still `seen`: it was built on that,
// and whatever came in between would be lost without a word.
async function putOver(seen: SourceLayer, layer: SourceLayer, refused: string, work = () => api.putSourceLayer(layer)): Promise<boolean> {
  let fits = true
  const ok = await writeSources(() => {
    fits = same(heldNow(layer), seen)
    return fits ? work() : null
  })
  if (!fits) store.error = refused
  if (!ok || !fits) return false
  if (layer.groups) store.sourceGroups = layer.groups
  return true
}

// the last change made on the Sources page; `back` undoes it, where it can be,
// and `also` is what goes back with it (the pages a link moved took along)
export const changed = ref<{ text: string; back: SourceLayer | null; after: SourceLayer; also?: () => Promise<unknown> } | null>(null)

// One change, in one write; `text` says it is done, '' when it shows for
// itself. `work` makes a change the sidecar knows more of than the window does
// (a group deleted) than the layer it comes to here.
export async function changeSources(text: string, layer: SourceLayer, work?: () => Promise<Source[]>): Promise<boolean> {
  const was = heldNow(layer)
  // A site that is not listed may have been removed, and come back with links
  // kept from before: there is no telling what to go back to.
  const known = Object.keys(layer.sites ?? {}).every(siteOf)
  if (!(await putOver(was, layer, 'Something else changed it first, so nothing was done. Try again.', work))) return false
  changed.value = text ? { text, back: known ? was : null, after: heldNow(layer) } : null
  return true
}

export async function takeBack() {
  const it = changed.value
  changed.value = null
  if (it?.back && await putOver(it.after, it.back, 'It has been changed again since, so it stays as it is now.')) await it.also?.()
}

// The groups with one more at the end — nothing to write when it is there.
export function withGroup(name: string): Pick<SourceLayer, 'groups'> {
  return !name || store.sourceGroups.includes(name) ? {} : { groups: [...sourceGroupNames(), name] }
}

// ---- what a site left in the browser, and taking a site out ----
// The shell clears it; a window with no shell has no browser to clear.

// one site refusing does not stop the others; the refusals are said once
async function clearEach(domains: string[], what: { cookies?: boolean; storage?: boolean; cache?: boolean }) {
  if (!window.longbox) return
  const failed: string[] = []
  for (const d of domains) {
    try {
      if (!(await window.longbox.clearSiteData(d, what))) failed.push(d)
    } catch {
      failed.push(d)
    }
  }
  if (failed.length) store.error = `Browser data could not be cleared for ${failed.join(', ')}.`
}
const named = (domains: string[]) => (domains.length === 1 ? domains[0] : `${domains.length} sites`)

export async function clearCookies(domains: string[]) {
  const ok = await askConfirm({
    title: 'Clear cookies', danger: true, okLabel: 'Clear',
    message: `Clear the cookies of ${named(domains)}? You will be signed out there.`,
  })
  if (ok) await clearEach(domains, { cookies: true })
}

export async function clearSiteData(domains: string[]) {
  const choices = [
    { key: 'cookies', label: 'Cookies', hint: 'Sign-ins and site preferences — you will be signed out', on: true },
    { key: 'storage', label: 'Site storage', hint: 'Local storage, IndexedDB, service workers', on: true },
    { key: 'cache', label: 'Cached pages and images', hint: "Only the site's own — nothing else is touched", on: true },
  ]
  const ok = await askConfirm({
    title: `Clear browser data for ${named(domains)}`,
    message: 'Titles, links and recipes stay.', okLabel: 'Clear', danger: true, choices,
  })
  if (ok && choices.some((c) => c.on)) await clearEach(domains, Object.fromEntries(choices.map((c) => [c.key, c.on])))
}

// Removing takes a site off the list and forgets its recipe — and, unless the
// owner unticks it, clears what the site left in the browser, which is what
// used to stay behind after a source was gone. True once it is agreed to: the
// list lets go of it at once, as the answer can take a while on a busy disk,
// and a row that just sits there reads as a click that did nothing.
export async function removeSites(domains: string[]): Promise<boolean> {
  const one = domains.length === 1
  const links = domains.reduce((n, d) => n + (siteOf(d)?.bookmarks.length ?? 0), 0)
  const choices = window.longbox
    ? [{ label: `Also clear ${one ? 'its' : 'their'} browser data`, hint: 'Cookies, site storage and cached pages — signs you out', on: true }]
    : []
  const list = domains.length <= 6 ? domains.join(', ') : `${domains.slice(0, 5).join(', ')} and ${domains.length - 5} more`
  const ok = await askConfirm({
    title: one ? 'Remove site' : `Remove ${domains.length} sites`, danger: true, okLabel: 'Remove', choices,
    message: `Remove ${list} from this list and forget what longbox learned?`
      + (links ? ` ${one ? 'Its' : 'Their'} ${many(links, 'saved link')} will not be shown until you save another one there.` : '')
      + ' Titles keep their links to it.',
  })
  if (!ok || !sourcesKnown()) return false
  store.sources = store.sources.filter((s) => !domains.includes(s.domain))
  changed.value = null // it may speak of a site that is gone
  void writeSources(() => api.removeSources(domains)).then((gone) => {
    if (!gone) void refreshSources() // back, with the reason told
    else if (choices[0]?.on) void clearEach(domains, { cookies: true, storage: true, cache: true })
  })
  return true
}
