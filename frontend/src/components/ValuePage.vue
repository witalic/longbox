<script setup lang="ts">
// A VALUE PAGE (design/value-pages.md): one person, tag, character, studio,
// genre or list value of the owner's. It is the library's own list, of the
// titles that hold the value, under a head that says what the value is: what
// the owner writes about it (a description, links, an image, other spellings —
// edited here, explicitly, and kept in the vault), and what the sidecar works
// out every time — numbers, neighbours, where it came from, the rules about it.
// A page is a tab of its own (design/navigation.md): a neighbour followed from
// here continues in it, and its Back returns.
import { computed, nextTick, onActivated, onBeforeUnmount, ref, watch } from 'vue'
import Icon from './Icon.vue'
import Avatar from './Avatar.vue'
import BulkEdit from './BulkEdit.vue'
import HistoryNav from './HistoryNav.vue'
import FilterBlock from './FilterBlock.vue'
import Pager from './Pager.vue'
import EmptyState from './EmptyState.vue'
import MenuButton from './MenuButton.vue'
import SavedPicker from './SavedPicker.vue'
import TitleControls from './TitleControls.vue'
import TitleGrid from './TitleGrid.vue'
import { api } from '../api'
import { newTab, searchUrl } from '../browser'
import { usePages, usePicking } from '../listing'
import { readLocalOne, writeLocalOne } from '../local'
import { buildQuery, cacheCards, resetFilters, runVaultPass, store } from '../store'
import { editValueInMetadata, followValue, openAxis, openValuePage, showInLibrary, useShown, useTab } from '../nav'
import { askConfirm } from '../confirm'
import {
  addressKey, coverAt, coverStyle, emptyFacets, hueFor, initials, linkLabel, nameColor, readableUrl, siteOf,
  type Bookmark, type Facets, type PageLink, type PageRuleNote, type TitleCard, type ValuePage,
} from '../data'
import { savedAt } from '../pagelinks'

const tab = useTab()
const at = computed(() => (tab.place.kind === 'page' ? tab.place : null))
const { shown, whenShown } = useShown()
const p = ref<ValuePage | null>(null)
const loading = ref(false)

function failed(e: unknown): string {
  return e instanceof Error ? e.message : String(e)
}

// true: the page read now is the one in front
let seq = 0
async function load(): Promise<boolean> {
  const r = at.value
  if (!r) return false
  const n = ++seq
  loading.value = true
  try {
    const got = await api.page(r.field, r.value)
    if (n === seq) p.value = got
    return n === seq
  } catch (e) {
    if (n === seq) store.error = failed(e)
    return false
  } finally {
    if (n === seq) loading.value = false
  }
}

const labelOf = (id: string) => store.fields.find((f) => f.id === id)?.label ?? id
const axisLabel = computed(() => (at.value ? labelOf(at.value.field) : ''))
const isPerson = computed(() => p.value?.vocab === 'authors')

// ---- the works: the library, scoped to this value ----
// The same query the library runs, with the value as a filter the page always
// carries — so every work is reachable, a page at a time, under the library's
// own search, sort and filter block. The page's selection and the page number
// live in its place: Back and Forward keep them, another page starts clean, and
// the library's own filters are never touched.
function worksQuery() {
  const r = at.value!
  const q = buildQuery(r.sel)
  return { ...q, f: [...(q.f ?? []), `${r.field}:${r.value}`] }
}
const results = ref<TitleCard[]>([])
const workFacets = ref<Facets>(emptyFacets())
const worksLoading = ref(false)
let wseq = 0
async function loadWorks() {
  if (!at.value) return
  const n = ++wseq
  worksLoading.value = true
  try {
    const q = worksQuery()
    const [list, counts] = await Promise.all([api.library(q), api.facets(q)])
    if (n !== wseq) return
    cacheCards(list)
    results.value = list.map((t) => store.cards[t.id] ?? t)
    workFacets.value = counts
  } catch (e) {
    if (n === wseq) store.error = failed(e)
  } finally {
    if (n === wseq) worksLoading.value = false
  }
}
// A changed selection starts from page 1 and asks again — a burst of typing
// once. Arriving at another place (Back, Forward, a neighbour) keeps its page.
let worksTimer: ReturnType<typeof setTimeout> | undefined
watch(() => [at.value, at.value ? JSON.stringify(worksQuery()) : ''] as const, ([place, key], prev) => {
  if (!place || !key) return
  const samePlace = !!prev && prev[0] === place
  if (samePlace && prev[1] !== key) place.page = 1
  if (!samePlace) results.value = [] // another value's works are not this one's, even for a moment
  clearTimeout(worksTimer)
  worksTimer = setTimeout(() => whenShown(loadWorks), samePlace ? 140 : 0)
}, { immediate: true })
onBeforeUnmount(() => clearTimeout(worksTimer))

const pages = usePages(() => results.value, () => at.value)
const picking = usePicking(() => results.value)
watch(() => [at.value, at.value?.sel.density] as const, ([place], [was]) => {
  if (place && place === was) place.page = 1 // another view holds another number of them
})
const worksEl = ref<HTMLElement | null>(null)
function goPage(v: number) {
  pages.go(v)
  worksEl.value?.scrollIntoView({ block: 'start' })
}
// narrowed below what holds the value — not yet known while the first answer is on its way
const filtered = computed(() => !!p.value && !(worksLoading.value && !results.value.length)
  && results.value.length !== p.value.titles)
const countLabel = computed(() => {
  const n = p.value?.titles ?? 0
  return `${filtered.value ? `${results.value.length} of ` : ''}${n} title${n === 1 ? '' : 's'}`
})
const filtersOpen = ref(false)
// shown first among the filter block's chips: what the page IS, not a filter
const baseChip = computed(() => (p.value ? `${p.value.kind.toLowerCase()}: ${p.value.value}` : ''))
function clearWorkFilters() {
  if (!at.value) return
  resetFilters(at.value.sel)
}

// ---- the head: a few lines of it, or all ----
const headOpen = ref(readLocalOne('lb.pageHead', ['on', 'off'] as const, 'off') === 'on')
watch(headOpen, (v) => writeLocalOne('lb.pageHead', v ? 'on' : 'off'))
// what it goes with, in one line while the head is folded
const near = computed(() => (p.value?.groups ?? []).flatMap((g) => g.items))
const infoEl = ref<HTMLElement | null>(null)
const cut = ref(false) // a line of it is cut short while it is folded
function measure() {
  if (infoEl.value && !headOpen.value) {
    cut.value = [...infoEl.value.querySelectorAll('.desc p, .fits')].some((el) => el.scrollHeight > el.clientHeight + 1)
  }
}
const resized = new ResizeObserver(measure)
watch(infoEl, (el, was) => {
  if (was) resized.unobserve(was)
  if (el) resized.observe(el)
})
watch([p, headOpen], () => void nextTick(measure))
onBeforeUnmount(() => resized.disconnect())
// whether the head folded leaves anything out
const more = computed(() => headOpen.value || cut.value || paragraphs.value.length > 1 || near.value.length > 0
  || !!p.value?.sources.length || !!p.value?.rules.length)

// the library filtered to this value — and to what the page has filtered it to
function inLibrary() {
  const v = p.value
  if (v && at.value) showInLibrary(at.value.field, v.value, at.value.sel)
}
// the crumb: the list this value belongs to, in the library tab
function toList() {
  if (at.value && !editing.value) openAxis(at.value.field)
}

// ---- the face: its image, a person's initials, or its works' covers ----
const mosaic = computed(() => (p.value?.works ?? []).filter((w) => w.cover).slice(0, 4))

// ---- the rules about it ----
// other spellings, each once — a site's rule and a general one may share one
const alsoWritten = computed(() => {
  const out = new Map<string, number[]>()
  for (const n of p.value?.rules ?? []) {
    if (n.kind !== 'spelling' || !n.enabled) continue
    for (const v of n.values) out.set(v, [...(out.get(v) ?? []), n.n])
  }
  return [...out].map(([value, rules]) => ({ value, rules }))
})
function heldBy(n: PageRuleNote): number {
  return n.values.reduce((sum, v) => sum + (p.value?.held[v] ?? 0), 0)
}
function ruleText(n: PageRuleNote): string {
  switch (n.kind) {
    case 'renames': return `renamed to ${n.target}`
    case 'removes': return 'removed on the way in'
    case 'moves': return `moved to ${labelOf(n.targetField).toLowerCase()}${n.target ? `: ${n.target}` : ''}`
    case 'implies': return `adds ${labelOf(n.targetField).toLowerCase()} ${n.target}`
    case 'impliedBy': return `${labelOf(n.field).toLowerCase()} ${n.values.join(', ')} adds it`
    default: return ''
  }
}
const RULE_KIND: Record<PageRuleNote['kind'], string> = {
  spelling: 'SPELLING', renames: 'RENAMED', removes: 'REMOVED', moves: 'MOVED',
  implies: 'IMPLIES', impliedBy: 'FROM',
}
// A spelling's rule applied to the titles that still hold it: the rule's own
// operation, previewed by the count and confirmed.
async function applySpelling(n: PageRuleNote) {
  const held = heldBy(n)
  const ok = await askConfirm({
    title: 'Apply the spelling', okLabel: 'Rename',
    message: `Rename ${n.values.join(', ')} to “${p.value?.value}” in ${held} title${held === 1 ? '' : 's'}? `
      + 'The run is kept in Metadata › History and can be reverted.',
  })
  if (!ok) return
  await runVaultPass(() => api.ruleRun(n.id, {}))
  await load()
}

// ---- the favourite mark people already have (authors.json) ----
async function toggleFav() {
  const v = p.value
  if (!v || !v.personId) return
  const next = !v.fav
  v.fav = next
  try {
    const people = await api.setAuthorFav(v.personId, next)
    v.fav = people.find((x) => x.id === v.personId)?.fav ?? next
  } catch (e) {
    v.fav = !next
    store.error = failed(e)
  }
}

// ---- edit: explicit, Save or Cancel ----
type PendingImage =
  | { kind: 'file'; file: Blob; preview: string }
  | { kind: 'title'; titleId: string; preview: string }
  | { kind: 'drop' }
const editing = ref(false)
const saving = ref(false)
const edDesc = ref('')
// a row is a saved link from when it is put there: typing never turns one into the other
type EdLink = PageLink & { saved?: boolean }
const edLinks = ref<EdLink[]>([])
let edBase: PageLink[] = [] // the links as Edit found them
const edSpell = ref<string[]>([])
const spellInput = ref('')
const linkInput = ref('')
const edImage = ref<PendingImage | null>(null) // null: the image stays as it is

// Edit what is stored NOW: spellings are rules, and a rule added elsewhere while
// this tab waited must not be dropped by a save that sends the whole list.
async function startEdit() {
  const read = await load()
  const v = p.value
  if (!read || !v) return
  edDesc.value = v.desc
  edLinks.value = v.links.map((l) => ({ ...l, saved: !!savedAt(l.url) }))
  edBase = v.links.map((l) => ({ ...l }))
  edSpell.value = [...v.spellings]
  spellInput.value = ''
  linkInput.value = ''
  tiedNow.value = ''
  setImage(null)
  picking.turn(false)
  editing.value = true
}
function cancelEdit() {
  editing.value = false
  setImage(null)
}
function setImage(next: PendingImage | null) {
  const cur = edImage.value
  if (cur?.kind === 'file') URL.revokeObjectURL(cur.preview)
  edImage.value = next
}
onBeforeUnmount(() => setImage(null))

// Below the edit state on purpose: the first run is immediate, and it leaves
// edit mode — which must exist by then.
watch(at, () => { cancelEdit(); picking.turn(false); void load() }, { immediate: true })
// a commit or a metadata run changes the works and the counts — a page behind
// another tab reads itself again when it comes back (below)
watch(() => store.titles, () => {
  whenShown(loadWorks)
  if (shown.value) reloadIdle()
})
function reloadIdle() {
  if (!editing.value) void load()
}
// A page being edited holds its tab, and so do its works in the bulk editor:
// Back waits, and closing it asks.
watch([editing, () => picking.editing], ([page, works]) => {
  tab.hold = page ? `The page of “${at.value?.value ?? ''}” is being edited.`
    : works ? `Titles on the page of “${at.value?.value ?? ''}” are being edited.` : ''
})
// a work rated here counts in what the head says of them all
let rateTimer: ReturnType<typeof setTimeout> | undefined
watch(() => [results.value, results.value.map((t) => t.rating).join()] as const, ([list], [was]) => {
  if (list !== was) return // other works, not another rating
  clearTimeout(rateTimer)
  rateTimer = setTimeout(() => { if (shown.value) reloadIdle() }, 600)
})
onBeforeUnmount(() => clearTimeout(rateTimer))
// a neighbour continues in this tab — unless titles are picked in it
function follow(field: string, value: string) {
  if (picking.on) openValuePage(field, value)
  else followValue(field, value)
}
onBeforeUnmount(() => { tab.hold = '' })
// back in front: what was written here or about it elsewhere is read again
onActivated(() => { if (p.value) reloadIdle() })

const shownImage = computed(() => {
  const im = edImage.value
  if (im?.kind === 'drop') return ''
  if (im) return im.preview
  return p.value?.image ? coverAt(p.value.image, 264) : ''
})
// a work's own first cover can become the face; a stand-in page cannot
const coverPicks = computed(() => (p.value?.works ?? [])
  .filter((w) => w.cover.startsWith(`/api/titles/${w.id}/cover`)).slice(0, 6))

function takeFile(file: File | undefined | null) {
  if (!file || !file.type.startsWith('image/')) return
  setImage({ kind: 'file', file, preview: URL.createObjectURL(file) })
}
const fileEl = ref<HTMLInputElement | null>(null)
function onFile(e: Event) {
  const input = e.target as HTMLInputElement
  takeFile(input.files?.[0])
  input.value = ''
}
function onDrop(e: DragEvent) {
  takeFile(e.dataTransfer?.files?.[0])
}
function onPaste(e: ClipboardEvent) {
  if (!editing.value || !shown.value) return
  const file = [...(e.clipboardData?.files ?? [])].find((f) => f.type.startsWith('image/'))
  if (file) {
    e.preventDefault()
    takeFile(file)
  }
}
window.addEventListener('paste', onPaste)
onBeforeUnmount(() => window.removeEventListener('paste', onPaste))

function addLink() {
  const url = linkInput.value.trim()
  if (!url) return
  const full = /^https?:\/\//i.test(url) ? url : `https://${url}`
  if (!siteOf(full).host) return
  linkInput.value = ''
  put(full, true)
}
// A link is on a page once. A saved one is that saved link — tied, not copied:
// under the name and the address it has in Sources, which it follows.
const tiedNow = ref('') // the saved link a paste just tied, by addressKey, to say so
const chosen = computed(() => new Set(edLinks.value.map((l) => addressKey(l.url))))
function put(url: string, pasted = false) {
  const k = addressKey(url)
  if (chosen.value.has(k)) return
  const s = savedAt(url)
  edLinks.value.push(s ? { url: s.b.url, label: s.b.name, saved: true } : { url, label: linkLabel(url) })
  tiedNow.value = s && pasted ? k : ''
}
function toggleSaved(b: Bookmark) {
  const k = addressKey(b.url)
  if (!chosen.value.has(k)) return put(b.url)
  edLinks.value = edLinks.value.filter((l) => addressKey(l.url) !== k)
  if (tiedNow.value === k) tiedNow.value = ''
}
const kept = (l: PageLink) => savedAt(l.url)
const keptRow = (l: EdLink) => (l.saved ? savedAt(l.url) : undefined)
// What Save sends: this editor's links over the page's as they are NOW — a link
// put on it or taken off elsewhere meanwhile (a saved link tied, moved, untied)
// stays so — each address once.
async function linksToSave(field: string, value: string): Promise<PageLink[]> {
  const now = (await api.page(field, value)).links
  const k = (l: PageLink) => addressKey(l.url)
  const was = new Map(edBase.map((l) => [k(l), l])), is = new Map(now.map((l) => [k(l), l]))
  const mine = edLinks.value.filter((l) => l.url.trim()).map((l) => ({ url: l.url.trim(), label: l.label.trim() }))
  const ours = new Set(mine.map(k))
  const all = [
    ...mine.flatMap((l) => {
      const b = was.get(k(l)), n = is.get(k(l))
      if (!b) return [l] // put on it here
      if (!n) return [] // taken off elsewhere since
      return [b.url === l.url && b.label === l.label ? n : l] // as it is now, unless changed here
    }),
    ...now.filter((l) => !was.has(k(l)) && !ours.has(k(l))), // put on it elsewhere since
  ]
  return all.filter((l, i) => all.findIndex((x) => k(x) === k(l)) === i)
}
const shownName = (l: PageLink) => kept(l)?.b.name ?? (l.label || siteOf(l.url).name)
let dragFrom = -1
function dropLink(to: number) {
  if (dragFrom < 0 || dragFrom === to) return
  const [moved] = edLinks.value.splice(dragFrom, 1)
  edLinks.value.splice(to, 0, moved)
  dragFrom = -1
}
// a pasted address is a link already — the input's value lands a tick later
function onLinkPaste() {
  window.setTimeout(addLink, 0)
}
function addSpelling() {
  const s = spellInput.value.trim()
  spellInput.value = ''
  if (!s || s.toLowerCase() === p.value?.value.toLowerCase()) return
  if (!edSpell.value.some((x) => x.toLowerCase() === s.toLowerCase())) edSpell.value.push(s)
}

async function saveEdit() {
  const r = at.value
  if (!r || saving.value) return
  saving.value = true
  // the rules are touched only when the spellings actually changed
  const was = p.value?.spellings ?? []
  const spellingsChanged = edSpell.value.length !== was.length
    || edSpell.value.some((s, i) => s !== was[i])
  try {
    let out = await api.savePage(r.field, r.value, {
      desc: edDesc.value,
      links: await linksToSave(r.field, r.value),
      ...(spellingsChanged ? { spellings: edSpell.value } : {}),
    })
    const im = edImage.value
    if (im?.kind === 'file') out = await api.pageImage(r.field, r.value, im.file)
    else if (im?.kind === 'title') out = await api.pageImageFromTitle(r.field, r.value, im.titleId)
    else if (im?.kind === 'drop') out = await api.dropPageImage(r.field, r.value)
    if (at.value !== r) return // another page took this one's place meanwhile
    p.value = out
    cancelEdit()
  } catch (e) {
    store.error = failed(e)
  } finally {
    saving.value = false
  }
}

// a description's addresses are links; everything else is the text as written
function pieces(text: string): { t: string; url?: string }[] {
  return text.split(/(https?:\/\/[^\s)]+)/g).filter(Boolean)
    .map((t) => (/^https?:\/\//.test(t) ? { t, url: t } : { t }))
}
const paragraphs = computed(() => (p.value?.desc ?? '').split(/\n\s*\n/).map((s) => s.trim()).filter(Boolean))

function lookUp() {
  const v = p.value
  if (v) newTab(searchUrl(`${v.value} ${v.kind.toLowerCase()}`))
}
</script>

<template>
  <div class="vp">
    <div class="col">
      <div class="band">
        <HistoryNav />
        <span class="crumb"><span class="cl axis" :title="`All ${axisLabel.toLowerCase()} — Browse by`" @click="toList">{{ axisLabel }}</span>
          <span class="axis">›</span><b :title="p?.value ?? at?.value">{{ p?.value ?? at?.value }}</b></span>
        <template v-if="editing">
          <span class="eyebrow editing">Editing</span>
          <div class="right">
            <button class="btn ghost" :disabled="saving" @click="cancelEdit">Cancel</button>
            <button class="btn accent" :disabled="saving" @click="saveEdit">
              <Icon name="check" :size="14" />{{ saving ? 'Saving…' : 'Save' }}</button>
          </div>
        </template>
        <template v-else-if="p && at">
          <span class="count">{{ countLabel }}</span>
          <TitleControls v-model:filters="filtersOpen" :sel="at.sel" :picking="picking" :found="results.length" :bare="!p.titles">
            <template #menu="{ close }">
              <button v-if="p.titles" class="item" @click="close(); inLibrary()"><Icon name="library" :size="14" />Show in library</button>
              <button class="item" @click="close(); editValueInMetadata(p.field, p.value)"><Icon name="meta" :size="14" />Rename or merge in Metadata</button>
            </template>
          </TitleControls>
        </template>
      </div>

      <div v-if="p" class="viewscroll">
        <div class="hero">
        <!-- EDIT: the image is a copy — dropped, pasted, or a cover of its works -->
        <div v-if="editing" class="facecol">
          <div class="drop" :class="{ round: isPerson, has: !!shownImage }" @click="fileEl?.click()"
               @dragover.prevent @drop.prevent="onDrop">
            <img v-if="shownImage" :src="shownImage" alt="" />
            <span v-else><Icon name="download" :size="20" /><br />Drop, paste or pick an image</span>
          </div>
          <input ref="fileEl" type="file" accept="image/*" style="display:none" @change="onFile" />
          <template v-if="coverPicks.length">
            <span class="hint">or a cover of its works:</span>
            <div class="picks">
              <span v-for="w in coverPicks" :key="w.id" class="cover link"
                    :class="{ on: edImage?.kind === 'title' && edImage.titleId === w.id }" :title="w.title"
                    :style="coverStyle(w.cover, 90)"
                    @click="setImage({ kind: 'title', titleId: w.id, preview: coverAt(w.cover, 264) })"></span>
            </div>
          </template>
          <button v-if="p.image && edImage?.kind !== 'drop'" class="btn small ghost" @click="setImage({ kind: 'drop' })">Remove image</button>
        </div>
        <div v-else class="face" :class="{ round: isPerson && !p.image }">
          <img v-if="p.image" :src="coverAt(p.image, 264)" alt="" />
          <span v-else-if="isPerson" class="ini" :style="{ background: nameColor(p.value) }">{{ initials(p.value) }}</span>
          <template v-else-if="mosaic.length">
            <span v-for="w in mosaic" :key="w.id" class="mt"
                  :style="coverStyle(w.cover, 140)"></span>
          </template>
          <span v-else class="ini" :style="{ background: hueFor(p.value) }">{{ (p.value[0] || '?').toUpperCase() }}</span>
        </div>

        <div v-if="editing" class="editform">
          <div class="frow"><span class="eyebrow">Description</span>
            <div><textarea v-model="edDesc" class="in area ta" rows="5" placeholder="What it is, in your words — a pasted address becomes a link"></textarea></div>
          </div>
          <div class="frow"><span class="eyebrow">Links</span>
            <div>
              <div v-for="(l, i) in edLinks" :key="i" class="lrow" draggable="true"
                   @dragstart="dragFrom = i" @dragover.prevent @drop.prevent="dropLink(i)">
                <span class="grip" title="Drag to reorder">⋮⋮</span>
                <span class="g" :style="{ background: siteOf(l.url).color }">{{ siteOf(l.url).mark }}</span>
                <template v-if="keptRow(l)">
                  <span class="kept in" title="A saved link: its name and its address are kept in Sources">
                    <Icon name="star" :size="12" fill="currentColor" class="star" /><b>{{ keptRow(l)!.b.name }}</b>
                    <span class="hint">{{ readableUrl(l.url).replace(/^https?:\/\//, '') }}</span></span>
                  <span class="meta where" :title="keptRow(l)!.domain">{{ keptRow(l)!.b.folder || keptRow(l)!.domain }}</span>
                  <button class="iconbtn plain" title="Untie — it stays saved" @click="toggleSaved(keptRow(l)!.b)"><Icon name="x" :size="14" /></button>
                </template>
                <template v-else>
                  <input v-model="l.url" class="in" spellcheck="false" />
                  <input v-model="l.label" class="in" :placeholder="siteOf(l.url).name" />
                  <button class="iconbtn plain" title="Remove" @click="edLinks.splice(i, 1)"><Icon name="x" :size="14" /></button>
                </template>
                <div v-if="tiedNow && addressKey(l.url) === tiedNow" class="hint tiedsay">
                  <Icon name="star" :size="10" fill="currentColor" class="star" />The address is saved already, so it is tied, not copied.</div>
              </div>
              <div class="lrow">
                <span class="grip"></span>
                <span class="g add">+</span>
                <input v-model="linkInput" class="in" spellcheck="false" placeholder="Paste a link — the site names itself"
                       @keydown.enter.prevent="addLink" @blur="addLink" @paste="onLinkPaste" />
                <span class="fromsaved"><MenuButton label="From saved links" icon="star" title="Tie links you saved in the browser" :width="340">
                  <SavedPicker :value="p.value" :chosen="chosen" @toggle="toggleSaved" />
                </MenuButton></span>
              </div>
            </div>
          </div>
          <div class="frow"><span class="eyebrow">{{ isPerson ? 'Other names' : 'Also written' }}</span>
            <div>
              <div class="chips">
                <span v-for="(s, i) in edSpell" :key="s" class="chip rm" :title="s"><span class="v">{{ s }}</span>
                  <button class="iconbtn inline" title="Remove" @click="edSpell.splice(i, 1)"><Icon name="x" :size="10" /></button></span>
                <input v-model="spellInput" class="in small spellin" :placeholder="isPerson ? 'add a name…' : 'add a spelling…'"
                       @keydown.enter.prevent="addSpelling" @blur="addSpelling" />
              </div>
              <div class="hint">Each {{ isPerson ? 'name' : 'spelling' }} is a <b>rename rule</b>
                (Metadata › Rules): capture and your typing turn it into “{{ p.value }}” from now on. Titles that already
                hold one can be renamed from the Rules list here.</div>
            </div>
          </div>
        </div>

        <div v-else ref="infoEl" class="info">
          <div class="idline">
            <h1 class="pname">{{ p.value }}</h1><span class="badge large accent">{{ p.kind }}</span>
            <div v-if="!picking.on" class="idacts">
              <button v-if="isPerson" class="iconbtn" :title="p.fav ? 'Unfavourite' : 'Favourite this person'" @click="toggleFav">
                <Icon name="star" :size="14" :fill="p.fav ? 'var(--fav)' : 'none'" />
              </button>
              <button class="btn" @click="startEdit"><Icon name="edit" :size="14" />Edit</button>
            </div>
          </div>
          <div class="stats">
            <template v-if="p.titles">
              <span class="mono"><b>{{ p.chapters.toLocaleString() }}</b> chapter{{ p.chapters === 1 ? '' : 's' }}</span>
              <span class="mono"><b>{{ p.read }}</b> of {{ p.titles }} read</span>
              <span v-if="p.rated" class="mono" :title="`${p.rated} rated`">your rating <b>{{ p.rating }}</b></span>
            </template>
            <span v-if="alsoWritten.length" class="also">{{ isPerson ? 'also known as' : 'also written' }}
              <template v-for="(a, i) in alsoWritten" :key="a.value"><template v-if="i">, </template><span :title="`rule ${a.rules.join(', ')}`">{{ a.value }}</span></template></span>
          </div>
          <!-- its description: the first lines of it, or all -->
          <div v-if="p.rulesError" class="err">{{ p.rulesError }}</div>
          <div v-if="paragraphs.length" class="prose desc" :class="{ cut: !headOpen }">
            <p v-for="(para, i) in (headOpen ? paragraphs : paragraphs.slice(0, 1))" :key="i">
              <template v-for="(bit, j) in pieces(para)" :key="j"><a v-if="bit.url" @click="newTab(bit.url)">{{ bit.t }}</a><template v-else>{{ bit.t }}</template></template>
            </p>
          </div>
          <!-- the unknown value: an empty description that says so -->
          <div v-else-if="!p.links.length" class="unsaid">
            <span class="hint">Nothing written yet.</span>
            <button class="btn small" @click="lookUp">Look it up</button>
            <button class="btn small" @click="startEdit">Write about it</button>
          </div>
          <div v-if="p.links.length" class="oneline" :class="{ whole: headOpen }"><span class="eyebrow">Links</span>
            <div class="fits">
              <button v-for="l in p.links" :key="l.url" class="chip" :title="readableUrl(l.url)" @click="newTab(l.url)">
                <span class="g" :style="{ background: siteOf(l.url).color }">{{ siteOf(l.url).mark }}</span><span class="v">{{ shownName(l) }}</span>
                <Icon v-if="kept(l)" name="star" :size="10" fill="currentColor" class="star" /></button>
            </div>
          </div>
          <!-- what it goes with: one line of it all, or its kinds line by line -->
          <div v-for="g in (headOpen ? p.groups : near.length ? [{ label: 'Often with', items: near }] : [])" :key="g.label"
               class="oneline" :class="{ whole: headOpen }"><span class="eyebrow">{{ g.label }}</span>
            <div class="fits">
              <button v-for="n in g.items" :key="n.field + n.value" class="chip" :title="`${n.value} — ${labelOf(n.field).toLowerCase()}, on ${n.n} of the same titles`"
                      @click="follow(n.field, n.value)" @mousedown.middle.prevent="openValuePage(n.field, n.value, true)">
                <Avatar v-if="isPerson && n.field === 'authors'" :name="n.value" :size="20" />
                <span class="v">{{ n.value }}</span><span class="meta">{{ n.n }}</span>
              </button>
            </div>
          </div>
          <div v-if="headOpen" class="known">
            <div v-if="p.sources.length">
              <div class="sechead"><span class="eyebrow">Came from</span></div>
              <div v-for="s in p.sources" :key="s.source + s.typed" class="src">
                <span class="sname">{{ s.typed ? 'typed by you' : s.source || 'no source' }}</span>
                <span class="meta">{{ s.n }}</span>
                <span class="bar quiet"><span :style="{ width: `${Math.round(100 * s.n / Math.max(1, p.titles))}%` }"></span></span>
              </div>
            </div>
            <div>
              <div class="sechead"><span class="eyebrow">Rules</span>
                <div class="right"><button class="lnk" @click="startEdit">{{ isPerson ? 'Add a name' : 'Add a spelling' }}</button></div></div>
              <div v-if="!p.rules.length && !p.rulesError" class="hint">No rule mentions it.</div>
              <div v-for="n in p.rules" :key="n.id" class="rule" :class="{ off: !n.enabled }">
                <span class="eyebrow k">{{ n.kind === 'spelling' && isPerson ? 'NAME' : RULE_KIND[n.kind] }}</span>
                <span class="rt">
                  <template v-if="n.kind === 'spelling'"><b>{{ n.values.join(', ') }}</b> → {{ p.value }}</template>
                  <template v-else>{{ ruleText(n) }}</template>
                  <template v-if="n.domains.length"> · on {{ n.domains.join(', ') }}</template>
                  <template v-if="!n.enabled"> · off</template>
                  <template v-if="n.kind === 'spelling' && heldBy(n)">
                    <br /><span class="held">{{ heldBy(n) }} title{{ heldBy(n) === 1 ? '' : 's' }} still hold it —
                      <a class="lnk" @click="applySpelling(n)">rename them</a></span></template>
                </span>
                <span class="meta rn">rule {{ n.n }}</span>
              </div>
            </div>
          </div>
        </div>
        <button v-if="!editing && more" class="btn ghost small headmore" :title="headOpen ? 'Show less of it' : 'Show everything known about it'"
                @click="headOpen = !headOpen">
          <Icon name="chevron" :size="12" :style="headOpen ? 'transform:rotate(180deg)' : ''" />{{ headOpen ? 'Less' : 'More' }}</button>
        </div>

        <!-- its works: the library's own list. While editing, they are not a way out of the form -->
        <div ref="worksEl" :class="{ inert: editing }">
          <div v-if="!results.length && worksLoading" class="hint pad">Loading…</div>
          <EmptyState v-else-if="!results.length && !p.titles" title="No title holds it now">
            What is written here is kept, and shows again with the next title that has it.
          </EmptyState>
          <EmptyState v-else-if="!results.length" title="No titles match these filters">
            <template #actions><button class="btn ghost" @click="clearWorkFilters">Clear filters</button></template>
          </EmptyState>
          <TitleGrid v-else-if="at" :titles="pages.titles" :density="at.sel.density" :picking="picking" />
        </div>
      </div>
      <div v-else-if="loading" class="hint pad">Loading…</div>

      <div v-if="p" class="lfoot">
        <span class="meta">{{ pages.range }}</span>
        <div style="flex:1"></div>
        <Pager :page="pages.page" :pages="pages.total" @go="goPage" />
      </div>
    </div>

    <BulkEdit v-if="picking.on && picking.editing" :ids="picking.ids" @close="picking.editing = false" @applied="picking.done" />
    <!-- the library's own filter block, on this page's selection and its works' counts -->
    <FilterBlock v-else-if="filtersOpen && at && !editing" :sel="at.sel" :facets="workFacets" :base="baseChip"
                 @close="filtersOpen = false" />
  </div>
</template>

<style scoped>
/* relative: the filter block floats over the page, as it does over the library */
.vp { position: relative; display: flex; height: 100%; overflow: hidden; }
.col { flex: 1; min-width: 0; display: flex; flex-direction: column; container-type: inline-size; }
.crumb { display: flex; align-items: center; gap: 7px; min-width: 60px; font: 500 var(--fs-ui)/1.3 var(--sans); color: var(--tx3); white-space: nowrap; }
.crumb .axis { flex: none; }
.crumb .cl { cursor: pointer; }
.crumb .cl:hover { color: var(--accent); }
.crumb b { min-width: 0; color: var(--tx); font-weight: 600; overflow: hidden; text-overflow: ellipsis; }
.editing { color: var(--warn); }

/* ---- what it is: a few lines, or all of it ---- */
.hero { position: relative; display: flex; gap: var(--sp-6); padding: 22px 24px 20px; border-bottom: 1px solid var(--line); }
.face { width: 104px; height: 104px; flex: none; border-radius: var(--r-box); border: 1px solid var(--line); overflow: hidden; display: grid; grid-template-columns: 1fr 1fr; grid-template-rows: 1fr 1fr; gap: 2px; background: var(--line); }
.face.round { border-radius: 50%; }
.face img { grid-column: 1 / -1; grid-row: 1 / -1; width: 100%; height: 100%; object-fit: cover; }
.face .ini { grid-column: 1 / -1; grid-row: 1 / -1; display: flex; align-items: center; justify-content: center; font: 600 var(--fs-initial)/1 var(--sans); color: var(--on-media); }
.info { flex: 1; min-width: 0; }
.idline { display: flex; align-items: center; gap: var(--sp-4); min-height: 34px; }
.idline > .badge { margin-top: 5px; }
.pname { margin: 0; min-width: 0; font: 600 var(--fs-name)/1.1 var(--sans); letter-spacing: -.6px; color: var(--tx); overflow-wrap: anywhere; }
.idacts { display: flex; flex: none; align-self: flex-start; gap: var(--sp-3); margin-left: auto; }
.stats { margin-top: 7px; display: flex; flex-wrap: wrap; gap: 4px 14px; font-size: var(--fs-small); line-height: 1.4; color: var(--tx2); }
.stats b { color: var(--tx); font-weight: 600; }
.stats .also { color: var(--tx3); }
.desc { margin-top: 10px; max-width: 78ch; }
.desc p { margin: 0 0 8px; white-space: pre-line; }
.desc p:last-child { margin-bottom: 0; }
.desc.cut p { display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; overflow: hidden; }
.desc a { color: var(--accent); cursor: pointer; }
.unsaid { display: flex; align-items: center; flex-wrap: wrap; gap: var(--sp-3) var(--sp-4); margin-top: 10px; }
/* one row of chips: those that do not fit it are there when the head is whole */
.oneline { display: flex; align-items: flex-start; gap: var(--sp-3); margin-top: 12px; }
.oneline > .eyebrow { flex: none; line-height: var(--h-chip); }
.fits { min-width: 0; display: flex; flex-wrap: wrap; gap: var(--sp-2); height: var(--h-chip); overflow: hidden; }
.oneline.whole > .fits { height: auto; }
.g { width: 16px; height: 16px; margin-left: -4px; flex: none; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center; font: 700 var(--fs-label)/1 var(--sans); color: var(--on-media); }
/* beside the last line, whichever it is */
.headmore { position: absolute; right: 24px; bottom: 18px; }
.info > :last-child { padding-right: 96px; }
.known { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: var(--sp-5) var(--sp-7); margin-top: 18px; }

/* edit */
.facecol { display: flex; flex-direction: column; align-items: center; gap: 10px; width: 104px; flex: none; }
.drop { width: 104px; height: 104px; border-radius: var(--r-box); border: 1.5px dashed var(--accent); background: var(--accentSoft); display: flex; align-items: center; justify-content: center; text-align: center; padding: 0 12px; color: var(--accent); font: 600 var(--fs-small)/1.35 var(--sans); cursor: pointer; overflow: hidden; }
.drop.round { border-radius: 50%; }
.drop.has { padding: 0; border-style: solid; }
.drop img { width: 100%; height: 100%; object-fit: cover; }
.picks { display: flex; flex-wrap: wrap; gap: 6px; justify-content: center; }
.picks .cover { width: 38px; }
.editform { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 14px; max-width: 780px; }
.frow { display: grid; grid-template-columns: 110px minmax(0, 1fr); gap: 12px; align-items: start; }
.frow > .eyebrow { line-height: 30px; }
.ta { min-height: 104px; }
.lrow { display: grid; grid-template-columns: 14px 22px minmax(0, 1fr) 150px 26px; gap: 8px; align-items: center; margin-bottom: 6px; }
.lrow .grip { color: var(--tx3); font: 700 var(--fs-small)/1 var(--sans); letter-spacing: -1px; cursor: grab; }
.lrow .g { width: 22px; height: 22px; margin: 0; border-radius: var(--r-ctl); }
.g.add { background: var(--line); color: var(--tx3); }
/* a saved link on the page: its name and its address are the saved link's */
.kept { display: flex; align-items: center; gap: var(--sp-2); min-width: 0; background: var(--bg2); cursor: default; }
.kept > b { flex: none; max-width: 55%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-weight: 500; line-height: 1.3; }
.kept > .hint { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; line-height: 1.3; }
.star { flex: none; color: var(--fav); }
.lrow > .where { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; line-height: 1.3; }
.tiedsay { grid-column: 3 / -1; display: flex; align-items: center; gap: var(--sp-2); }
.fromsaved { grid-column: 4 / -1; display: flex; }
.chips { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.spellin { width: 160px; }
.chips + .hint { margin-top: 6px; }
.hint b { color: var(--tx2); font-weight: 600; }

.inert { opacity: .45; pointer-events: none; }
.pad { padding: 24px; }
.src { display: flex; align-items: center; gap: 8px; height: 24px; font: 500 var(--fs-ui)/1 var(--sans); color: var(--tx2); }
.src .sname { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; line-height: 1.3; }
.src .bar { width: 60px; flex: none; }
.rule { display: flex; gap: 9px; align-items: flex-start; padding: 8px 0; border-top: 1px solid color-mix(in srgb, var(--line) 60%, transparent); font: 400 var(--fs-ui)/1.4 var(--sans); color: var(--tx2); }
.rule:first-of-type { border-top: 0; padding-top: 0; }
.rule.off { opacity: .6; }
.rule .k { line-height: 1.6; min-width: 58px; }
.rule .rt { flex: 1; min-width: 0; overflow-wrap: anywhere; }
.rule b { color: var(--tx); font-weight: 600; }
.rule .rn { line-height: 1.5; color: var(--accent); }
.rule .held { color: var(--warn); font-size: var(--fs-small); }

/* a narrower page, or the bulk editor beside it */
@container (max-width: 860px) { .crumb .axis, .count { display: none; } }
</style>
