<script setup lang="ts">
// Sources (design/sources.md): every link saved from the browser, as one tree
// in the order the browser's side panel draws it — the groups, the sites in
// each, a site's folders, the links in them, then the links in none. A line
// folds what is under it; the site listed is the dropdown's. Links are picked
// here, several at once, and filed, moved, changed or deleted, and each change
// can be taken back. The sites themselves are managed in a window of their own
// (ManageSites.vue), and one site's settings in another (SiteSettings.vue).
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import AddLink from '../components/AddLink.vue'
import CopyFolders from '../components/CopyFolders.vue'
import Dropdown from '../components/Dropdown.vue'
import EmptyState from '../components/EmptyState.vue'
import Icon from '../components/Icon.vue'
import LinkRow from '../components/LinkRow.vue'
import ManageSites from '../components/ManageSites.vue'
import MenuButton from '../components/MenuButton.vue'
import PlaceMenu from '../components/PlaceMenu.vue'
import SearchBox from '../components/SearchBox.vue'
import SiteSettings from '../components/SiteSettings.vue'
import TiePanel from '../components/TiePanel.vue'
import Toast from '../components/Toast.vue'
import { newTab, newTabBackground } from '../browser'
import { addressKey, hostOf, movedBefore, type Bookmark, type SitePrefs, type Source } from '../data'
import { vFocus } from '../focus'
import { follow, pagesOf, refreshPageLinks } from '../pagelinks'
import { usePopover } from '../popover'
import { showLoginsIn } from '../logins'
import {
  changed, changeSources, folderLine, many, NO_FOLDER, siteLine, siteOf, siteTyped, sourcesPage, takeBack, wholeAddress,
} from '../sources'
import { sourceGroupNames, store } from '../store'

// ---- what is listed ----
// A link is addressed by its place in its site's list (`i`): the same page can
// be saved twice. So a change to the list drops what pointed into the old one.
interface Link { key: string; s: Source; b: Bookmark; i: number }
// a line over what it holds, or one link; `in`: the folder a link dropped on it goes into
type Line =
  | { kind: 'group' | 'name' | 'same'; key: string; name: string; links: Link[] }
  | { kind: 'site' | 'folder' | 'loose'; key: string; s: Source; name: string; in: string; links: Link[]; shut: boolean }
  | { kind: 'link'; key: string; link: Link }
type Branch = Extract<Line, { in: string }>

const q = ref('')
const words = computed(() => q.value.trim().toLowerCase().split(/\s+/).filter(Boolean))
// A folder chosen is a name: on every site listed, the folder of that name.
const sameName = (a: string, b: string) => a.toLowerCase() === b.toLowerCase()
const inFolder = (b: Bookmark) => !sourcesPage.folder
  || (sourcesPage.folder === NO_FOLDER ? !b.folder : sameName(b.folder || '', sourcesPage.folder))
const hit = (b: Bookmark) => inFolder(b) && words.value.every((w) => `${b.name} ${b.url}`.toLowerCase().includes(w))
// a search or a folder narrows the list: every line is open, and one holding nothing is not drawn
const narrowed = computed(() => words.value.length > 0 || !!sourcesPage.folder)
const bare = (url: string) => url.replace(/^https?:\/\//, '')
const naming = ref<{ domain: string; folder: string } | null>(null) // a folder's name being typed; '' for a new one

const site = computed(() => siteOf(sourcesPage.site))
// the sites with something kept under them
const kept = computed(() => store.sources.filter((s) => s.bookmarks.length || s.folders.length))
const siteOptions = computed(() => [
  { v: '', l: 'All sites', meta: kept.value.reduce((n, s) => n + s.bookmarks.length, 0) },
  ...[...sourceGroupNames(), ''].flatMap((g) => kept.value.filter((s) => (s.group || '') === g)
    .map((s) => ({ v: s.domain, l: s.domain, group: g || 'No group', meta: s.bookmarks.length }))),
  // narrowed to one with nothing under it: asked for so, or just emptied
  ...(site.value && !kept.value.includes(site.value) ? [{ v: site.value.domain, l: site.value.domain, group: 'No links', meta: 0 }] : []),
])
watch([site, () => store.sourcesRead], () => { if (!site.value && store.sourcesRead) sourcesPage.site = '' }, { immediate: true })
// the folders of the sites listed, a name once, in the order the sites have them
const folderOptions = computed(() => {
  const sites = site.value ? [site.value] : store.sources
  const named = new Map<string, { l: string; n: number }>()
  for (const s of sites) for (const f of s.folders) if (!named.has(f.toLowerCase())) named.set(f.toLowerCase(), { l: f, n: 0 })
  let none = 0
  for (const s of sites) {
    for (const b of s.bookmarks) {
      const at = b.folder && named.get(b.folder.toLowerCase())
      if (at) at.n++
      else if (!b.folder) none++
    }
  }
  return [{ v: '', l: 'All folders' }, ...[...named.values()].map((x) => ({ v: x.l, l: x.l, meta: x.n })),
    ...(none ? [{ v: NO_FOLDER, l: 'No folder', meta: none }] : [])]
})
const anyFolder = computed(() => folderOptions.value.length > 1 && folderOptions.value[1].v !== NO_FOLDER)
watch(folderOptions, (o) => { if (!o.some((x) => x.v === sourcesPage.folder)) sourcesPage.folder = '' }, { immediate: true })
const linksOf = (s: Source): Link[] => s.bookmarks.map((b, i) => ({ key: `${s.domain}#${i}`, s, b, i }))

// the addresses saved more than once, each with its links
const repeats = computed(() => {
  const by = new Map<string, Link[]>()
  for (const s of site.value ? [site.value] : store.sources) {
    for (const l of linksOf(s)) by.set(addressKey(l.b.url), [...(by.get(addressKey(l.b.url)) ?? []), l])
  }
  return [...by.values()].filter((l) => l.length > 1)
})
const twice = ref(false) // only those are listed
watch(() => repeats.value.length, (n) => { if (!n) twice.value = false })

// a search opens every line
const opened = (key: string, starts: boolean) => narrowed.value || sourcesPage.turned.has(key) !== starts
function fold(x: Line) {
  if (narrowed.value || naming.value || (x.kind !== 'site' && x.kind !== 'folder')) return
  if (!sourcesPage.turned.delete(x.key)) sourcesPage.turned.add(x.key)
}

const lines = computed<Line[]>(() => {
  const out: Line[] = []
  const rows = (links: Link[]) => { for (const link of links) out.push({ kind: 'link', key: link.key, link }) }
  if (twice.value) {
    for (const all of repeats.value) {
      const links = all.filter((l) => hit(l.b))
      if (!links.length) continue
      out.push({ kind: 'same', key: `= ${all[0].key}`, name: bare(all[0].b.url), links })
      rows(links)
    }
    return out
  }
  const draw = (s: Source) => {
    const links = linksOf(s).filter((l) => hit(l.b))
    if (!links.length && (narrowed.value || (!site.value && !s.folders.length))) return
    const open = opened(siteLine(s.domain), true)
    out.push({ kind: 'site', key: siteLine(s.domain), s, name: s.domain, in: '', links, shut: !open })
    if (!open) return
    if (naming.value?.domain === s.domain && !naming.value.folder) out.push({ kind: 'name', key: 'naming', name: '', links: [] })
    for (const f of s.folders) {
      const inside = links.filter((l) => l.b.folder === f)
      if (narrowed.value && !inside.length) continue
      const key = folderLine(s.domain, f), shut = !opened(key, false)
      out.push({ kind: 'folder', key, s, name: f, in: f, links: inside, shut })
      if (!shut) rows(inside)
    }
    const loose = links.filter((l) => !l.b.folder)
    if (s.folders.length && loose.length) out.push({ kind: 'loose', key: `n ${s.domain}`, s, name: 'No folder', in: '', links: loose, shut: false })
    rows(loose)
  }
  if (site.value) {
    draw(site.value)
    return out
  }
  for (const g of [...sourceGroupNames(), '']) {
    const at = out.length
    for (const s of store.sources) if ((s.group || '') === g) draw(s)
    if (out.length > at) out.splice(at, 0, { kind: 'group', key: `g ${g}`, name: g || 'No group', links: [] })
  }
  return out
})
const seen = computed(() => lines.value.flatMap((x) => (x.kind === 'link' ? [x.link] : [])))
// Every site listed and every folder in them shut at once — or, all shut, open.
const sitesListed = computed(() => (site.value ? [site.value] : store.sources))
const anyOpen = computed(() => lines.value.some((x) => (x.kind === 'site' || x.kind === 'folder') && !x.shut))
function foldAll() {
  const shut = anyOpen.value, turned = sourcesPage.turned
  for (const s of sitesListed.value) {
    if (shut) turned.add(siteLine(s.domain))
    else turned.delete(siteLine(s.domain))
    for (const f of s.folders) {
      if (shut) turned.delete(folderLine(s.domain, f))
      else turned.add(folderLine(s.domain, f))
    }
  }
}
// everything listed: what a folded line holds too
const listed = computed(() => lines.value.flatMap((x) => (x.kind === 'link' ? [x.link] : 'in' in x && x.shut ? x.links : [])))

// ---- picking ----
const ticks = reactive(new Set<string>())
const picked = computed(() => listed.value.filter((l) => ticks.has(l.key)))
watch(listed, (l) => {
  const there = new Set(l.map((x) => x.key))
  for (const key of ticks) if (!there.has(key)) ticks.delete(key)
})
watch([() => sourcesPage.site, twice], () => ticks.clear())
// a site's list is another: what pointed into the old one points nowhere
watch(() => new Map(store.sources.map((s) => [s.domain, JSON.stringify(s.bookmarks)])), (now, was) => {
  const stale = (key: string) => {
    const domain = key.slice(0, key.lastIndexOf('#'))
    return now.get(domain) !== was.get(domain)
  }
  for (const key of ticks) if (stale(key)) ticks.delete(key)
  if (editing.value && stale(editing.value)) editing.value = ''
  if (anchor && stale(anchor)) anchor = ''
})
let anchor = ''
function tick(l: Link, e: MouseEvent) {
  const order = seen.value.map((x) => x.key)
  if (e.shiftKey && order.includes(anchor)) {
    const [a, b] = [order.indexOf(anchor), order.indexOf(l.key)].sort((x, y) => x - y)
    for (const key of order.slice(a, b + 1)) ticks.add(key)
  } else if (!ticks.delete(l.key)) ticks.add(l.key)
  anchor = l.key
}
const held = (links: Link[]) => links.filter((l) => ticks.has(l.key)).length
function tickAll(links: Link[]) {
  const on = held(links) < links.length
  for (const l of links) {
    if (on) ticks.add(l.key)
    else ticks.delete(l.key)
  }
}
// of each address all but one: what is in a folder stays, else what was saved first
function tickExtra() {
  ticks.clear()
  for (const all of repeats.value) {
    const keep = all.find((l) => l.b.folder) ?? [...all].sort((a, b) => (a.b.added ?? '').localeCompare(b.b.added ?? ''))[0]
    for (const l of all) if (l !== keep) ticks.add(l.key)
  }
}

// ---- changing what is kept ----
const change = (text: string, sites: Record<string, SitePrefs>) => changeSources(text, { sites })
const are = (n: number) => (n === 1 ? 'is' : 'are')
const called = (l: Link[]) => (l.length === 1 ? `"${l[0].b.name}"` : many(l.length, 'link'))

// just put somewhere: found by a flash, and brought into sight
const fresh = reactive(new Set<string>())
const list = ref<HTMLElement | null>(null)
async function show(s: Source | undefined, test: (b: Bookmark) => boolean) {
  fresh.clear()
  for (const l of s ? linksOf(s) : []) if (test(l.b)) fresh.add(l.key)
  window.setTimeout(() => fresh.clear(), 1700)
  await nextTick()
  list.value?.querySelector('.tr.fresh')?.scrollIntoView({ block: 'nearest' })
}

// links of one site, into a folder of it ('': none): at the end of it, or
// before the place `at` in the site's list
async function moveTo(links: Link[], folder: string, at?: number) {
  const s = links[0]?.s
  if (!s) return
  const moving = new Set(links.map((l) => l.i))
  const rest = linksOf(s).filter((l) => !moving.has(l.i))
  const last = rest.map((l) => l.b.folder || '').lastIndexOf(folder)
  const cut = at !== undefined ? rest.filter((l) => l.i < at).length : last < 0 ? rest.length : last + 1
  const going = links.map((l) => ({ ...l.b, folder }))
  const moved = links.filter((l) => (l.b.folder || '') !== folder)
  const said = !moved.length ? 'The order is changed'
    : `${called(moved)} ${are(moved.length)} ${folder ? `in "${folder}"` : 'in no folder'} now`
  const ok = await change(said, { [s.domain]: {
    bookmarks: [...rest.slice(0, cut).map((l) => l.b), ...going, ...rest.slice(cut).map((l) => l.b)],
    folders: folder && !s.folders.includes(folder) ? [...s.folders, folder] : s.folders,
  } })
  if (!ok || links.length > 5) return
  const urls = new Set(going.map((b) => b.url))
  await show(siteOf(s.domain), (b) => urls.has(b.url) && (b.folder || '') === folder)
}
async function remove(links: Link[]) {
  const gone = new Set(links.map((l) => l.key))
  const sites = [...new Set(links.map((l) => l.s))]
  await change(`${called(links)} ${are(links.length)} deleted`, Object.fromEntries(sites.map((s) =>
    [s.domain, { bookmarks: linksOf(s).filter((l) => !gone.has(l.key)).map((l) => l.b) }])))
}

// A folder is one site's: of the links of several, whose are moved first?
const moveSite = ref('')
const pickedSites = computed(() => [...new Set(picked.value.map((l) => l.s))])
const moveFrom = computed(() => (pickedSites.value.length === 1 ? pickedSites.value[0]
  : pickedSites.value.find((s) => s.domain === moveSite.value)))
const toMove = computed(() => picked.value.filter((l) => l.s === moveFrom.value))
const toMoveIn = computed(() => {
  const at = new Set(toMove.value.map((l) => l.b.folder || ''))
  return at.size === 1 ? [...at][0] : null
})
const places = computed(() => (moveFrom.value?.folders ?? []).map((name) =>
  ({ name, count: moveFrom.value!.bookmarks.filter((b) => b.folder === name).length })))
watch(pickedSites, () => { moveSite.value = '' })

// ---- one link, changed in its row ----
const editing = ref('') // its key
const eName = ref('')
const eUrl = ref('')
const eBad = ref(false)
function startEdit(l: Link) {
  editing.value = l.key
  eName.value = l.b.name
  eUrl.value = l.b.url
  eBad.value = false
}
async function commitEdit(l: Link) {
  const url = wholeAddress(eUrl.value)
  eBad.value = !siteTyped(eUrl.value)
  if (eBad.value) return
  const b = { ...l.b, name: eName.value.trim() || url, url }
  // given an address on another site it is that site's link, in none of its folders
  const to = hostOf(url) !== hostOf(l.b.url) ? hostOf(url) : l.s.domain
  const ok = to === l.s.domain
    ? await change('', { [to]: { bookmarks: l.s.bookmarks.map((x, i) => (i === l.i ? b : x)) } })
    : await change(`"${b.name}" is on ${to} now, where its address is`, {
        [l.s.domain]: { bookmarks: l.s.bookmarks.filter((_, i) => i !== l.i) },
        [to]: { bookmarks: [...(siteOf(to)?.bookmarks ?? []), { ...b, folder: '' }] },
      })
  if (!ok) return
  editing.value = ''
  if (b.url === l.b.url && b.name === l.b.name) return
  // the pages it is on go after it — and back with it, if the move is undone
  const after = follow(l.b.url, b)
  if (changed.value && to !== l.s.domain) changed.value.also = async () => { await after; await follow(b.url, l.b) }
  await after
}

// One "Tie to a page" panel for every line, hung from the line's button: a
// panel of its own on each of thousands of lines would be thousands of them.
const tieFor = ref<Bookmark | null>(null)
const { open: tieOpen, root: tieAt, panel: tiePanel, pos: tiePos, show: tieShow, close: tieClose } = usePopover(() => 300)
function tieOne(b: Bookmark, at: HTMLElement) {
  if (tieOpen.value && tieAt.value === at) return tieClose()
  tieAt.value = at
  tieFor.value = b
  void tieShow()
}

// ---- folders ----
const nameTo = ref('')
function startName(s: Source, folder: string) {
  if (!folder) sourcesPage.turned.delete(siteLine(s.domain)) // its site opens, to show it
  naming.value = { domain: s.domain, folder }
  nameTo.value = folder
}
async function named() {
  const what = naming.value, to = nameTo.value.trim()
  naming.value = null
  const s = what && siteOf(what.domain)
  if (!s || !to || to === what.folder) return
  if (s.folders.some((f) => f !== what.folder && f.toLowerCase() === to.toLowerCase())) {
    store.error = `A folder called "${to}" is there already.`
    return
  }
  if (!what.folder) {
    await change('', { [s.domain]: { folders: [...s.folders, to] } })
    return
  }
  const as = (f: string) => (f === what.folder ? to : f)
  if (sourcesPage.turned.delete(folderLine(s.domain, what.folder))) sourcesPage.turned.add(folderLine(s.domain, to))
  await change('', { [s.domain]: { folders: s.folders.map(as), saveTo: as(s.saveTo),
    bookmarks: s.bookmarks.map((b) => ({ ...b, folder: as(b.folder || '') })) } })
}
async function deleteFolder(s: Source, folder: string) {
  const n = s.bookmarks.filter((b) => b.folder === folder).length
  const left = (f: string) => (f === folder ? '' : f)
  await change(`"${folder}" is deleted${n ? `; its ${many(n, 'link')} ${are(n)} in no folder now` : ''}`, { [s.domain]: {
    folders: s.folders.filter((f) => f !== folder), saveTo: left(s.saveTo),
    bookmarks: s.bookmarks.map((b) => ({ ...b, folder: left(b.folder || '') })) } })
}

// ---- dragging: links into an order or a folder of their site, a folder among its others ----
const drag = ref<{ links?: Link[]; folder?: Branch } | null>(null)
const landing = ref<{ key: string; how: 'before' | 'after' | 'into' } | null>(null)
const markOf = (key: string) => (landing.value?.key === key ? landing.value.how : '')
const half = (e: DragEvent) => {
  const box = (e.currentTarget as HTMLElement).getBoundingClientRect()
  return e.clientY > box.top + box.height / 2 ? 'after' as const : 'before' as const
}
function lift(l: Link) {
  const links = ticks.has(l.key) ? picked.value : [l]
  // a folder and an order are one site's: the links of several land nowhere
  drag.value = { links: links.every((x) => x.s === l.s) ? links : [] }
}
function overLink(l: Link, e: DragEvent) {
  if (drag.value?.links?.[0]?.s !== l.s || words.value.length || twice.value) return
  e.preventDefault()
  landing.value = { key: l.key, how: half(e) }
}
function overLine(x: Line, e: DragEvent) {
  if (!('in' in x)) return
  const f = drag.value?.folder
  if (f ? x.kind !== 'folder' || f.s !== x.s : drag.value?.links?.[0]?.s !== x.s) return
  e.preventDefault()
  landing.value = { key: x.key, how: f ? half(e) : 'into' }
}
function end() {
  drag.value = landing.value = null
}
async function land(on: Line) {
  const what = drag.value, at = landing.value
  end()
  if (!what || !at) return
  const past = at.how === 'after' ? 1 : 0
  if (what.folder && 'in' in on) {
    const s = on.s
    const folders = movedBefore(s.folders, s.folders.indexOf(what.folder.name), s.folders.indexOf(on.name) + past)
    if (folders.some((f, i) => f !== s.folders[i])) await change('The order is changed', { [s.domain]: { folders } })
  } else if (what.links?.length && on.kind === 'link') {
    if (!what.links.some((l) => l.key === on.key)) await moveTo(what.links, on.link.b.folder || '', on.link.i + past)
  } else if (what.links?.length && 'in' in on) await moveTo(what.links, on.in)
}

// ---- the windows over the list, and the answers ----
const managing = ref(false)
const adding = ref(false)
const settings = ref('') // the site whose settings are open
watch(() => showLoginsIn.domain, (domain) => { // asked from the key's popover
  if (!domain) return
  showLoginsIn.domain = ''
  if (siteOf(domain)) settings.value = domain
}, { immediate: true })
function showLinksOf(domain: string) {
  managing.value = false
  q.value = ''
  sourcesPage.site = domain
}
async function added(domain: string) {
  adding.value = false
  q.value = ''
  twice.value = false
  if (sourcesPage.site) sourcesPage.site = domain
  const s = siteOf(domain), b = s?.bookmarks[s.bookmarks.length - 1]
  if (!b) return
  sourcesPage.turned.delete(siteLine(domain))
  if (b.folder) sourcesPage.turned.add(folderLine(domain, b.folder))
  await show(s, (x) => x === b)
}

const opening = ref('') // the page just opened in a tab, behind
function open(url: string, what: string) {
  newTabBackground(url)
  changed.value = null // the newer answer is the one to read
  opening.value = what
}
let timer: number | undefined
watch([changed, opening], () => {
  window.clearTimeout(timer)
  if (changed.value) opening.value = ''
  timer = window.setTimeout(() => { changed.value = null; opening.value = '' }, 12000)
})
function onEsc(e: KeyboardEvent) {
  if (e.key !== 'Escape' || e.defaultPrevented || document.querySelector('[data-modal]')) return
  if (editing.value) editing.value = ''
  else ticks.clear()
}
// a Metadata run may rename or merge a value whose page holds links
watch(() => store.globalFacets, () => void refreshPageLinks())
onMounted(() => {
  changed.value = null // one that came in after the page was left
  void refreshPageLinks()
  document.addEventListener('keydown', onEsc)
})
onBeforeUnmount(() => {
  document.removeEventListener('keydown', onEsc)
  window.clearTimeout(timer)
  changed.value = null
})
</script>

<template>
  <div class="viewcol sources">
    <div class="band">
      <h1 class="h1">Sources</h1>
      <span class="count">{{ many(listed.length, 'link') }}</span>
      <div v-if="picked.length" class="right">
        <span class="meta hot">{{ picked.length }} selected</span>
        <button v-if="picked.length < listed.length" class="btn ghost" title="Select every link listed" @click="tickAll(listed)">All {{ listed.length }}</button>
        <MenuButton v-slot="{ close }" label="Move to folder" icon="folder" tone="accent" title="Put them in a folder of their site" :width="264">
          <PlaceMenu v-if="moveFrom" :key="moveFrom.domain" kind="folder" :label="`Move ${many(toMove.length, 'link')} to`" :places="places"
                     :now="toMoveIn" @pick="close(); moveTo(toMove, $event)" />
          <template v-else>
            <div class="eyebrow mlabel">Move the links of which site?</div>
            <button v-for="s in pickedSites" :key="s.domain" class="item" :title="s.domain" @click="moveSite = s.domain">
              <Icon name="browser" :size="14" /><span class="v">{{ s.domain }}</span><span class="meta">{{ held(linksOf(s)) }}</span></button>
          </template>
        </MenuButton>
        <MenuButton v-slot="{ close }" label="Tie to a page" icon="tag" tone="accent" title="Put them on the page of an author, a tag…" :width="300">
          <TiePanel :links="picked.map((l) => l.b)" @done="close(); ticks.clear()" />
        </MenuButton>
        <button class="btn danger" @click="remove(picked)"><Icon name="trash" :size="14" />Delete</button>
        <button class="btn ghost" @click="ticks.clear()">Cancel</button>
      </div>
      <div v-else-if="store.sources.length" class="right">
        <SearchBox v-model="q" :width="240" placeholder="Find a link…" />
        <div class="sitepick"><Dropdown :model-value="sourcesPage.site" block label="Site" :options="siteOptions"
                                        @update:model-value="sourcesPage.site = String($event)" /></div>
        <div v-if="anyFolder" class="folderpick"><Dropdown :model-value="sourcesPage.folder" block label="Folder" :options="folderOptions"
                                                           @update:model-value="sourcesPage.folder = String($event)" /></div>
        <button v-if="!narrowed && lines.length" class="iconbtn" :title="anyOpen ? 'Fold every site and folder' : 'Unfold every site and folder'"
                @click="foldAll"><Icon :name="anyOpen ? 'fold' : 'unfold'" :size="14" /></button>
        <button class="btn managebtn" title="Manage sites" @click="managing = true"><Icon name="meta" :size="14" /><span class="lbl">Manage sites</span></button>
        <button v-if="twice" class="btn" title="All but one of each address" @click="tickExtra">Select the extra copies</button>
        <button v-else class="btn addbtn" :title="`Add a link to ${site ? 'this' : 'any'} site`" @click="adding = true">
          <Icon name="plus" :size="14" /><span class="lbl">Add a link to {{ site ? 'this' : 'any' }} site</span></button>
      </div>
    </div>

    <div ref="list" class="links scroll">
      <EmptyState v-if="!store.sources.length" icon="sources" title="No sources yet">
        Sources appear here once your titles reference them, or once you save a page in the browser.
        <template #actions><button class="btn accent" @click="newTab()"><Icon name="browser" :size="14" />Open browser</button></template>
      </EmptyState>
      <EmptyState v-else-if="!lines.length && narrowed" icon="search" title="No link matches">
        <template #actions><button class="btn" @click="q = ''; sourcesPage.folder = ''">Show every link</button></template>
      </EmptyState>
      <EmptyState v-else-if="!lines.length" icon="star" title="No links saved yet">
        In the browser, the star saves the page you are on.
      </EmptyState>
      <div v-else class="table flush tree">
        <template v-for="x in lines" :key="x.key">
          <div v-if="x.kind === 'group'" class="grp label"><span class="eyebrow">{{ x.name }}</span></div>

          <div v-else-if="x.kind === 'name'" class="grp folder naming">
            <Icon name="folder" :size="14" class="ficon" />
            <input v-model="nameTo" v-focus class="in small" placeholder="Name the folder, then Enter" spellcheck="false"
                   @keydown.enter="named" @keydown.esc.prevent="naming = null" @blur="named" />
          </div>

          <div v-else-if="x.kind !== 'link'" class="grp"
               :class="[x.kind, { head: x.kind === 'site', link: x.kind === 'site' || x.kind === 'folder', shut: 'in' in x && x.shut }, markOf(x.key)]"
               :draggable="x.kind === 'folder' && !naming && !narrowed" @click="fold(x)"
               @dragstart="x.kind === 'folder' && (drag = { folder: x })" @dragend="end" @dragover="overLine(x, $event)" @drop.prevent="land(x)">
            <span v-if="x.kind === 'folder' && !narrowed" class="grip"><Icon name="more" :size="14" /></span>
            <button v-if="x.links.length" class="check" :title="`Select all ${x.links.length}`" @click.stop="tickAll(x.links)">
              <span class="fbox" :class="{ on: held(x.links) }"><Icon v-if="held(x.links)" :name="held(x.links) === x.links.length ? 'check' : 'minus'" :size="10" /></span>
            </button>
            <span v-else class="check nobox"></span>
            <Icon v-if="x.kind === 'site' || x.kind === 'folder'" name="chevron" :size="12" class="chev" />
            <Icon v-if="x.kind === 'site'" name="browser" :size="14" />
            <Icon v-else-if="x.kind === 'folder'" name="folder" :size="14" class="ficon" />
            <input v-if="x.kind === 'folder' && naming?.domain === x.s.domain && naming.folder === x.name" v-model="nameTo" v-focus class="in small"
                   spellcheck="false" @click.stop @keydown.enter="named" @keydown.esc.prevent="naming = null" @blur="named" />
            <template v-else><span class="name" :title="x.name">{{ x.name }}</span><span class="meta">{{ x.links.length }}</span></template>
            <span v-if="x.kind === 'site'" class="right">
              <span class="acts">
                <button class="iconbtn small plain" title="Open its homepage in the browser" @click.stop="open(x.s.homepage, x.name)"><Icon name="browser" :size="14" /></button>
                <span v-if="x.s.folders.length" @click.stop>
                  <MenuButton v-slot="{ close }" icon="copy" plain small title="Copy its folders to other sites, without their links" :width="280">
                    <CopyFolders :from="x.s" @done="close()" />
                  </MenuButton>
                </span>
                <button class="iconbtn small plain" :title="`Settings of ${x.name}`" @click.stop="settings = x.name"><Icon name="settings" :size="14" /></button>
              </span>
              <button class="lnk plain newf" @click.stop="startName(x.s, '')"><Icon name="plus" :size="12" />New folder</button>
            </span>
            <span v-else-if="x.kind === 'folder'" class="right"><span class="acts">
              <button class="iconbtn small plain" title="Rename" @click.stop="startName(x.s, x.name)"><Icon name="edit" :size="14" /></button>
              <button class="iconbtn small plain danger" title="Delete the folder, keep its links" @click.stop="deleteFolder(x.s, x.name)"><Icon name="trash" :size="14" /></button>
            </span></span>
          </div>

          <form v-else-if="editing === x.key" class="tr two" :class="{ deep: x.link.b.folder && !twice, flat: twice }" @submit.prevent="commitEdit(x.link)">
            <span></span>
            <div class="edit">
              <input v-model="eName" v-focus class="in" placeholder="Name" spellcheck="false" />
              <input v-model="eUrl" class="in mono" :class="{ bad: eBad }" placeholder="https://…" spellcheck="false" @input="eBad = false" />
              <button class="btn accent">Save</button>
              <button type="button" class="iconbtn plain" title="Cancel" @click="editing = ''"><Icon name="x" :size="14" /></button>
            </div>
          </form>

          <LinkRow v-else :b="x.link.b" :on="ticks.has(x.key)" :flat="twice" :pages="pagesOf(x.link.b.url)"
                   :class="[{ fresh: fresh.has(x.key), deep: x.link.b.folder && !twice, flat: twice }, markOf(x.key)]"
                   @tick="tick(x.link, $event)" @open="open(x.link.b.url, x.link.b.name)" @edit="startEdit(x.link)" @remove="remove([x.link])"
                   @tie="tieOne(x.link.b, $event)"
                   @lift="lift(x.link)" @over="overLink(x.link, $event)" @land="land(x)" @end="end" />
        </template>
      </div>
    </div>

    <div class="lfoot">
      <span class="hint">The browser's side panel shows sites, folders and links in the order they have here</span>
      <span class="right">
        <button v-if="twice" class="lnk" @click="twice = false">Show all links</button>
        <button v-else-if="repeats.length" class="lnk" @click="twice = true">{{ many(repeats.length, 'link') }} saved twice</button>
      </span>
    </div>

    <ManageSites v-if="managing" :site="sourcesPage.site" @close="managing = false" @settings="settings = $event" @links="showLinksOf"
                 @open="open($event.homepage, $event.domain)" />
    <SiteSettings v-if="settings" :key="settings" :domain="settings" @close="settings = ''" @open="open($event.homepage, $event.domain)" />
    <AddLink v-if="adding" :site="sourcesPage.site" @close="adding = false" @added="added" />
    <Teleport to="body">
      <div v-if="tieOpen && tieFor" ref="tiePanel" class="menu tiemenu" :style="{ left: `${tiePos.left}px`, top: `${tiePos.top}px` }">
        <TiePanel :key="tieFor.url" :links="[tieFor]" @done="tieClose()" />
      </div>
    </Teleport>
    <Teleport defer to="#toasts">
      <Toast v-if="changed" tone="good" @close="changed = null">{{ changed.text }}
        <template v-if="changed.back" #action><button class="lnk" @click="takeBack">Undo</button></template>
      </Toast>
      <Toast v-else-if="opening" icon="browser" @close="opening = ''">Opened in a browser tab: {{ opening }}</Toast>
    </Teleport>
  </div>
</template>

<style scoped>
.sources { container-type: inline-size; }
.right { min-width: 0; }
.right > * { flex: none; }
.right > .sbox { flex: 0 1 240px; }
.sitepick { width: 232px; }
.folderpick { width: 200px; }
/* as wide whatever it says: what stands before it stays put */
.addbtn { min-width: 186px; }
/* what is brought into sight clears the site's line, which stays at the top */
.links { flex: 1; min-height: 0; scrollbar-gutter: stable; scroll-padding-top: var(--h-row); }
.table { --cols: 14px minmax(0, 1fr) 170px 84px 108px; }
.tiemenu { position: fixed; width: 300px; max-height: calc(100vh - 24px); overflow-y: auto; }
/* the pages a link is on give way first */
@container (max-width: 940px) { .table { --cols: 14px minmax(0, 1fr) 0 84px 108px; } .table :deep(.pgs) { visibility: hidden; } }
/* a site's own links, then a folder's line and the links in it */
.tr { --in: 40px; }
.tr.deep { --in: 60px; }
.tr.flat { --in: 0px; }
.grp.folder { --in: 20px; }
.grp.loose { --in: 62px; }
.grp.loose > .name { font-weight: 500; color: var(--tx2); }
/* its icon where the other folders' are */
.grp.naming { padding-left: calc(var(--edge) + 66px); }
.nobox { width: 14px; flex: none; cursor: inherit; }
.grp > .ficon { color: var(--tx2); fill: var(--tx2); }
.grp.folder:hover > .ficon, .grp.folder:not(.shut) > .ficon { color: var(--tx); fill: var(--tx); }
.newf { display: inline-flex; align-items: center; gap: var(--sp-1); flex: none; }
.edit { grid-column: 2 / -1; display: flex; align-items: center; gap: var(--sp-3); min-width: 0; padding-left: calc(var(--in) + 12px); }
.edit .in { flex: 1; min-width: 0; }
.edit .in.mono { flex: 1.3; }
.edit > :is(.btn, .iconbtn) { flex: none; }
/* a narrower window */
/* a narrower window: the pickers narrow, then the buttons keep their icons (their names in their tooltips) */
@container (max-width: 1150px) {
  .sitepick { width: 180px; } .folderpick { width: 160px; }
  .addbtn { min-width: 0; } .addbtn > .lbl { display: none; }
}
@container (max-width: 900px) {
  .sitepick { width: 140px; } .folderpick { width: 130px; }
  .managebtn > .lbl, :is(.sitepick, .folderpick) :deep(.k) { display: none; }
}
@container (max-width: 780px) { .count { display: none; } }
</style>
