// Saved links on value pages (design/value-pages.md): a page's link whose
// address is a saved link's IS that saved link — drawn under its name, with its
// star, and following it when it is renamed or moved. The links of every page
// are held here for what says which pages a link is on; each edit answers with
// all of them again.
import { computed, reactive } from 'vue'
import { api } from './api'
import { addressKey, type Bookmark, type PageLinkEdits, type PageLinkOn } from './data'
import { hasValuePage } from './peek'
import { store } from './store'

export const pageLinks = reactive({ all: [] as PageLinkOn[] })

const failed = (e: unknown) => { store.error = e instanceof Error ? e.message : String(e) }
// an answer to a read an edit overtook is not kept: the edit's is newer
let edits = 0
export async function refreshPageLinks(): Promise<void> {
  const at = edits
  try {
    const got = await api.pageLinks()
    if (at === edits) pageLinks.all = got
  } catch (e) { failed(e) }
}
export async function editPageLinks(change: PageLinkEdits): Promise<boolean> {
  edits++
  try {
    pageLinks.all = await api.editPageLinks(change)
    return true
  } catch (e) {
    failed(e)
    void refreshPageLinks() // what is written now, whatever this did
    return false
  }
}

// the pages a link is on, by its address
const NONE: PageLinkOn[] = []
const onPages = computed(() => {
  const by = new Map<string, PageLinkOn[]>()
  for (const l of pageLinks.all) {
    const k = addressKey(l.url)
    const at = by.get(k)
    if (at) at.push(l)
    else by.set(k, [l])
  }
  return by
})
export const pagesOf = (url: string): PageLinkOn[] => onPages.value.get(addressKey(url)) ?? NONE
// as the sidecar folds a value into its page's key (str.casefold), near enough
const fold = (s: string) => s.trim().toLowerCase().replace(/ß/g, 'ss').replace(/ς/g, 'σ')
const sameValue = (a: string, b: string) => fold(a) === fold(b)
export const onPage = (url: string, field: string, value: string) =>
  pagesOf(url).find((l) => l.field === field && sameValue(l.value, value))

// the saved link an address is, and the site it is kept under — the first, when
// it is saved twice
const saved = computed(() => {
  const by = new Map<string, { b: Bookmark; domain: string }>()
  for (const s of store.sources) {
    for (const b of s.bookmarks) {
      const k = addressKey(b.url)
      if (!by.has(k)) by.set(k, { b, domain: s.domain })
    }
  }
  return by
})
export const savedAt = (url: string) => saved.value.get(addressKey(url))

// Saved links put on a value's page under their names — one of each address;
// those already on it stay as they are — or taken off it, every copy.
export function tie(links: Bookmark[], field: string, value: string): Promise<boolean> {
  const seen = new Set<string>()
  const add = links.filter((b) => {
    const k = addressKey(b.url)
    if (seen.has(k) || onPage(b.url, field, value)) return false
    seen.add(k)
    return true
  }).map((b) => ({ field, value, url: b.url, label: b.name }))
  return add.length ? editPageLinks({ add }) : Promise.resolve(true)
}
export function untie(url: string, field: string, value: string): Promise<boolean> {
  const remove = pagesOf(url).filter((l) => l.field === field && sameValue(l.value, value))
    .map((l) => ({ field: l.field, value: l.value, url: l.url }))
  return remove.length ? editPageLinks({ remove }) : Promise.resolve(true)
}
// After a saved link changed (`now`, written already): the pages holding its
// old address follow it — unless a saved link still has that address, which
// they then are, and whose name they take.
export function follow(was: string, now: Bookmark): Promise<boolean> {
  const to = savedAt(was)?.b ?? now
  const on = pagesOf(was).filter((l) => l.url !== to.url || l.label !== to.name)
  return on.length
    ? editPageLinks({ relink: on.map((l) => ({ field: l.field, value: l.value, url: l.url, to: { url: to.url, label: to.name } })) })
    : Promise.resolve(true)
}

// ---- the values a link can be put on: every value that has a page ----
// `words`: its name as it is matched — lower case, words apart
export interface ValueHit { field: string; value: string; what: string; n: number; words: string }
const words = (s: string) => s.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim()
const values = computed<ValueHit[]>(() => store.fields.filter((f) => hasValuePage(f.id))
  .flatMap((f) => (store.globalFacets[f.id] ?? []).map((x) => ({ field: f.id, value: x.v, what: f.label, n: x.n, words: words(x.v) }))))

// by what is typed: every word in the name, those it starts with first, then the most held
export function findValues(typed: string, limit = 40): ValueHit[] {
  const want = words(typed).split(' ').filter(Boolean)
  if (!want.length) return []
  const starts = (h: ValueHit) => (h.words.startsWith(want[0]) ? 0 : 1)
  return values.value.filter((h) => want.every((x) => h.words.includes(x)))
    .sort((a, b) => starts(a) - starts(b) || b.n - a.n).slice(0, limit)
}
// the values whose names stand, as words, in a saved link's name or address
export function namedIn(b: Bookmark, limit = 5): ValueHit[] {
  let path = ''
  try { path = decodeURIComponent(new URL(b.url).pathname) } catch { /* no address to read */ }
  const text = ` ${words(b.name)} ${words(path)} `
  return values.value.filter((h) => h.words.length > 2 && text.includes(` ${h.words} `))
    .sort((a, b2) => b2.value.length - a.value.length || b2.n - a.n).slice(0, limit)
}
