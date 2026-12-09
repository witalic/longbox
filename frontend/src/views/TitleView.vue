<script setup lang="ts">
// The record's home. Metadata is edited HERE, through THE draft (one working
// copy, one editor — design/state-model.md §4): entering edit seeds the draft
// from this title and hands it to MetadataEditor; a brand-new title is the same
// editor with no seed. The capture dock edits the same draft when you are on a
// page. Metadata edit and contents edit are exclusive, so Save is never
// ambiguous. The user layer (favorite, rating, read state) writes through
// instantly in either mode.
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import Icon from '../components/Icon.vue'
import HistoryNav from '../components/HistoryNav.vue'
import SubtitleForm from '../components/SubtitleForm.vue'
import FieldVisibility from '../components/FieldVisibility.vue'
import MenuButton from '../components/MenuButton.vue'
import MetadataEditor from '../components/MetadataEditor.vue'
import VideoSurface from '../components/VideoSurface.vue'
import EntryFields from '../components/EntryFields.vue'
import EntryPreview from '../components/EntryPreview.vue'
import Dropdown from '../components/Dropdown.vue'
import { openInBrowser } from '../browser'
import { hasValuePage, peekOff, peekOn } from '../peek'
import {
  commitDraft, confirmDiscard, discardDraft, draftFromTitle, draftState, isDirty,
} from '../draft'
import { readLocal, readLocalOne, writeLocal, writeLocalOne } from '../local'
import { api, type Gap } from '../api'
import {
  ARCHIVE_RE, FILE_ACCEPT, FLAG_DEFS, IMAGE_RE, MAX_COVERS, MEDIA_ACCEPT, VIDEO_RE, compareChapterNums,
  coverAt, coverStyle, downloadSites, hostOf,
  faviconFor, filterOptions, isReadable, isUnsupported, mediaLabel, mediaTitle, movedBefore,
  orderedChaptersOf,
  chaptersInScope, fieldValue, hasValue, labelChoices, nextLabel, nextLabels,
  unsupportedNote, type FieldDef,
} from '../data'

// domains whose favicon failed to load → fall back to the initial letters
const noIcon = reactive<Record<string, boolean>>({})
import { addChapterRow, cache, commitChapterOrder, editChapterRow, groupRings, hiddenOf, langRings, mediaJobs, queueMedia, setFavorite, setFieldHidden, setRating, setRead, store, titleById, visibleFields, type MediaEntry } from '../store'
import { deleteTitle, goLibrary, openReader, openTitle, openValuePage, showInLibrary } from '../nav'
import { askConfirm } from '../confirm'
import {
  READ_COLOR as readColor, groupByNum, opensSection, statusColor, initials,
  type Chapter, type ContentsView, type ReadState, type Title,
} from '../data'

const t = computed<Title | undefined>(() => titleById(store.activeTitle))

// Metadata editing binds to the draft. Creating a title is the same state with
// nothing to seed from: no record yet, so the page IS the draft.
const metaEdit = ref(false)
const creating = computed(() => !t.value && !!draftState.cur && !draftState.cur.targetId)
const editing = computed(() => metaEdit.value || creating.value)
const pageTitle = computed(() => t.value?.title || draftState.cur?.meta.title || 'New title')

// The rows this page offers, and the ones you told it to stop offering.
const editableFields = computed(() => store.fields.filter((f) => f.editable))
const shownFields = computed(() => visibleFields('title', editableFields.value))
const hiddenFieldsHere = computed(() => hiddenOf('title', editableFields.value))

// A handful of fields are drawn by hand above because each earns it — avatars
// for people, a colour per flag, badges that sit beside the title. EVERY other
// field the registry offers is drawn here, by its TYPE, whether it is built in
// or one of yours: `studio` was invisible for the same reason a user-defined
// field was, and "add a field and every screen offers it" has to be true of
// this screen too.
//
// The order is the REGISTRY's, which is the order the editor draws them in —
// so a field appears where you would look for it, and one source decides that.
const DRAWN = new Set(['title', 'alt', 'cover', 'type', 'status', 'year', 'flags',
                       'authors', 'studio', 'characters', 'genres', 'tags', 'desc'])

const extraRows = computed(() => {
  const title = t.value
  if (!title) return []
  return shownFields.value
    .filter((f) => !DRAWN.has(f.id) && hasValue(title, f))
    .map((f) => {
      const v = fieldValue(title, f)
      // A value can outlive the shape its field had: never let it reach the
      // page through JavaScript's own idea of joining a list, which is a comma
      // and no space. The vault repairs these on the field's next save.
      return { f, list: asList(v), text: Array.isArray(v) ? v.join(', ') : v }
    })
})

function asList(v: string | string[]): string[] {
  return Array.isArray(v) ? v : []
}
// Who made it and the studio are two rows, not two runs on one line.
const makers = computed(() => {
  const title = t.value
  if (!title) return []
  return [
    { label: 'BY', field: 'authors', names: title.authors },
    { label: 'STUDIO', field: 'studio', names: title.studio },
  ].filter((r) => r.names.length)
})

// A value opens its page (design/navigation.md, D3) — a field it has never
// heard of included; a value with no page of its own (one line of text, a
// number) shows its titles in the library.
const linked = (f: FieldDef) => hasValuePage(f.id) || f.facet
function jumpTo(f: FieldDef, value: string, background = false) {
  if (hasValuePage(f.id)) openValuePage(f.id, value, background)
  else if (f.facet && !background) showInLibrary(f.id, value)
}

watch(() => store.activeTitle, () => { metaEdit.value = false })

// Numbering gaps, asked of the backend that owns the rule — the detector is
// deliberate about when it speaks at all (a hand-made order, an image set and a
// handful of loose entries are never a sequence), so an empty answer is the
// normal one and the line simply is not there.
const gaps = ref<Gap[]>([])
watch(() => [t.value?.id, t.value?.chapters.length] as const, async ([id]) => {
  gaps.value = []
  if (!id) return
  try { gaps.value = await api.gaps(id) } catch { /* a quiet line stays quiet */ }
}, { immediate: true })

const gapLine = computed(() => gaps.value.map((g) => {
  const scope = [g.lang, g.group].filter(Boolean).join(' · ')
  const nums = g.missing.join(', ')
  return gaps.value.length > 1 && scope ? `${scope}: ${nums}` : nums
}).join(' · '))

async function startMetaEdit() {
  if (!t.value || !(await confirmDiscard())) return
  draftFromTitle(t.value)
  editMode.value = false // contents editing steps aside; one Save, one meaning
  metaEdit.value = true
}
function startContentsEdit() {
  metaEdit.value = false
  editMode.value = true
}
async function cancelMetaEdit() {
  if (!(await confirmDiscard())) return
  discardDraft() // a new title's draft gone: App returns to the tab it came from
  metaEdit.value = false
}
async function saveMeta() {
  const id = await commitDraft()
  if (!id) return
  discardDraft() // committed: the page reads the vault again, not a working copy
  metaEdit.value = false
  if (store.activeTitle !== id) void openTitle(id)
}

const NEXT_READ: Record<ReadState, ReadState> = { unread: 'reading', reading: 'read', read: 'unread' }

async function removeTitle() {
  if (!t.value) return
  const ok = await askConfirm({
    title: 'Delete title', danger: true, okLabel: 'Delete',
    message: `Delete “${t.value.title}” from the library? This removes its files on disk.`,
  })
  if (ok) await deleteTitle(t.value.id)
}
function cycleRead(c: Chapter) {
  if (t.value) void setRead(t.value, c.id, NEXT_READ[c.read])
}
// The source the title is bound to, then every other site an entry was
// downloaded from — a title captured on one site is often fetched from another.
const sourceChips = computed(() => {
  const tt = t.value
  if (!tt) return []
  const sites = downloadSites(tt.chapters)
  const own = tt.source.url ? (hostOf(tt.source.url) || tt.source.domain.replace(/^www\./, '')) : ''
  return [
    ...(tt.source.url ? [{ domain: tt.source.domain || own, url: tt.source.url, bound: true,
                           count: sites.find((s) => s.domain === own)?.count ?? 0 }] : []),
    ...sites.filter((s) => s.domain !== own).map((s) => ({ ...s, bound: false })),
  ]
})
// the desktop shell opens folders; a plain browser has no file manager to hand one to
const canOpenFolder = !!window.longbox?.openFolder
async function openFolder() {
  if (!t.value) return
  try {
    const { path } = await api.titleFolder(t.value.id)
    if (!(await window.longbox?.openFolder(path))) store.error = `Could not open ${path}`
  } catch (e) { store.error = e instanceof Error ? e.message : String(e) }
}
const activeFlags = computed(() => FLAG_DEFS.filter((f) => t.value?.flags[f.key]))

// ---- the chapter TREE: one node per number, leaves per translation ----
// Display order: smart by number ('auto'), or exactly as the user arranged it
// ('manual' — set by dragging rows in edit mode).
interface ChapterNode { num: string; rows: Chapter[] }
const orderedChapters = computed<Chapter[]>(() =>
  orderedChaptersOf(t.value?.chapters, t.value?.chapterOrder))
// language / translator filters over the chapter list — the TITLE's, like its
// edit mode: this screen is one for every title tab, and a filter picked on one
// title emptied the next one's list, where no control was there to undo it
const chapterFilters = reactive<Record<string, { lang: string; group: string }>>({})
const filtersHere = computed(() => (t.value && chapterFilters[t.value.id]) || { lang: 'all', group: 'all' })
const langFilter = computed(() => filtersHere.value.lang)
const groupFilter = computed(() => filtersHere.value.group)
function setFilter(change: Partial<{ lang: string; group: string }>) {
  if (t.value) chapterFilters[t.value.id] = { ...filtersHere.value, ...change }
}
const langOpts = computed(() => filterOptions(orderedChapters.value, (c) => c.lang))
const groupOpts = computed(() => filterOptions(orderedChapters.value, (c) => c.group))
const filtersActive = computed(() => langFilter.value !== 'all' || groupFilter.value !== 'all')

const tree = computed<ChapterNode[]>(() => groupByNum(orderedChapters.value.filter((c) =>
  (langFilter.value === 'all' || c.lang === langFilter.value)
  && (groupFilter.value === 'all' || c.group === groupFilter.value))))
const closedNums = reactive<Record<string, boolean>>({}) // tree nodes default to open

// ---- edit mode: reorder (drag num-groups), delete rows/files/pages ----
// Per TITLE: this screen is one for every title tab, and the contents being
// edited on one are not the next one's — each keeps its own mode, and what was
// open on the last (a form, a row, a selection) closes with the switch.
const editingContents = reactive(new Set<string>())
const editMode = computed({
  get: () => !!t.value && editingContents.has(t.value.id),
  set: (on: boolean) => {
    if (!t.value) return
    if (on) editingContents.add(t.value.id)
    else editingContents.delete(t.value.id)
  },
})
// How the entries are laid out (design/contents-views-mockup.html), and how many
// cards side by side, are chosen per TYPE — the title's shelf: every manga alike,
// every collection alike — and kept with the window's settings, in the vault. A
// type never chosen for lays out by what the entries are: episodes on the wall,
// page entries as rows. Editing them is always the list: dragging and the row
// actions live there. Pages is offered where there are pages to show.
const VIEWS: { id: ContentsView; icon: string; title: string }[] = [
  { id: 'list', icon: 'rows', title: 'List' },
  { id: 'tiles', icon: 'tiles', title: 'Tiles — a card per entry beside the open one' },
  { id: 'wall', icon: 'grid', title: 'Wall — cards across the whole width; a card opens the reader or the player' },
  { id: 'pages', icon: 'pages', title: 'Pages — every page of every entry; a page opens the reader there' },
]
const COLS = { tiles: [1, 2], wall: [3, 4, 5, 6, 7, 8], pages: [4, 5, 6, 7, 8, 9, 10, 11, 12] } as const
interface TypeView { view?: unknown; tiles?: unknown; wall?: unknown; pages?: unknown }
const hasPages = computed(() => !!t.value?.chapters.some((c) => c.kind === 'pages'))
const views = computed(() => VIEWS.filter((v) => v.id !== 'pages' || hasPages.value))
const isTypeViews = (v: unknown): v is Record<string, TypeView> =>
  !!v && typeof v === 'object' && !Array.isArray(v) && Object.values(v).every((x) => !!x && typeof x === 'object')
const typeViews = reactive(readLocal('lb.contentsViews', isTypeViews, {}))
const ofType = computed<TypeView>(() => typeViews[t.value?.type ?? ''] ?? {})
function setOfType(change: TypeView) {
  typeViews[t.value?.type ?? ''] = { ...ofType.value, ...change }
  writeLocal('lb.contentsViews', typeViews)
}
const chosenView = computed<ContentsView>(() => {
  const v = ofType.value.view
  if (v === 'list' || v === 'tiles' || v === 'wall' || (v === 'pages' && hasPages.value)) return v
  const tt = t.value
  return tt?.chapters.length && tt.chapters.every((c) => c.kind === 'video') ? 'wall' : 'list'
})
const shownView = computed<ContentsView>(() => (editMode.value ? 'list' : chosenView.value))
const cardView = computed(() => (shownView.value === 'list' ? null : shownView.value))
// the wall and the pages have the whole width: no pane beside them
const paneless = computed(() => shownView.value === 'wall' || shownView.value === 'pages')
const allowed = (opts: readonly number[], v: unknown, fallback: number) =>
  (typeof v === 'number' && opts.includes(v) ? v : fallback)
const cols = computed(() => ({
  tiles: allowed(COLS.tiles, ofType.value.tiles, 1),
  wall: allowed(COLS.wall, ofType.value.wall, 3),
  pages: allowed(COLS.pages, ofType.value.pages, 8),
}))
// The entries in blocks, sections marked where they begin. As cards or pages, a
// title in more than one language shows each as a block of its own, its
// sections inside.
const entryBlocks = computed(() => {
  const rows = tree.value.flatMap((n) => n.rows.map((c) => ({
    c, title: c.title || n.rows.find((r) => r.title)?.title || '' })))
  const langs = cardView.value ? [...new Set(rows.map((r) => r.c.lang))] : []
  const groups = langs.length > 1
    ? langs.map((lang) => ({ lang: lang as string | null, rows: rows.filter((r) => r.c.lang === lang) }))
    : [{ lang: null, rows }]
  return groups.map((g) => ({
    lang: g.lang,
    cards: g.rows.map((r, i) => ({
      ...r, section: r.c.section && (i === 0 || g.rows[i - 1].c.section !== r.c.section) ? r.c.section : '' })),
  }))
})
// a card opens what a row opens; on the wall, with no pane, straight into the reader or the player
function openCard(c: Chapter) {
  if (!t.value || !isReadable(c)) return
  if (shownView.value === 'wall') openReader(t.value.id, c.id, 0)
  else void selectPages(c)
}
const dragNum = ref<string | null>(null)
const dropTarget = ref<string | null>(null) // num we'd land BEFORE; '#end' = the end
const canDrag = computed(() => editMode.value && !filtersActive.value)
function onDragOverNum(num: string) {
  if ((dragNum.value && dragNum.value !== num) || (dragRow.value && dragRow.value.num !== num)) dropTarget.value = num
}
function clearDrag() {
  dragNum.value = null
  dragRow.value = null
  dropTarget.value = null
}

// re-grouping: dragging a TRANSLATION row onto any label makes it adopt that
// label (the group is derived from the label, nothing else is stored)
const dragRow = ref<Chapter | null>(null)
function onRowDrop(targetNum: string) {
  const moved = dragRow.value
  if (moved) {
    clearDrag()
    if (!t.value || moved.num === targetNum) return
    void editChapterRow(t.value, moved.id,
      { num: targetNum, lang: moved.lang, group: moved.group, url: moved.url, section: moved.section })
    return
  }
  dropOnNum(targetNum)
}

// ---- inline entry edit: LABEL · LANGUAGE · GROUP · SOURCE LINK (id stable) ----
const editRow = ref<string | null>(null)
// the episode whose subtitles are open under its row (design/subtitles.md)
const subsRow = ref<string | null>(null)
const ccLangs = (c: Chapter) => (c.subtitles ?? []).map((x) => (x.lang || '?').toUpperCase()).join(' · ')
const ccTitle = (c: Chapter) => `Subtitles: ${(c.subtitles ?? []).map((x) => x.label + (x.default ? ' (default)' : '')).join(', ')}`
const eLabel = ref('')
const eLang = ref('')
const eGroup = ref('')
const eUrl = ref('')
const eSection = ref('')
function openEntryEdit(c: Chapter) {
  editRow.value = editRow.value === c.id ? null : c.id
  eLabel.value = [c.num, c.title].filter(Boolean).join(' ')
  eLang.value = c.lang
  eGroup.value = c.group
  eUrl.value = c.url
  eSection.value = c.section
}
async function saveEntryEdit() {
  if (!t.value || !editRow.value || !eLabel.value.trim()) return
  const ok = await editChapterRow(t.value, editRow.value, {
    num: eLabel.value.trim(), lang: eLang.value.trim(), group: eGroup.value.trim(), url: eUrl.value.trim(),
    section: eSection.value.trim(),
  })
  if (ok) editRow.value = null
}
function applyOrder(nums: string[]) {
  if (!t.value) return
  const byNum = new Map(groupByNum(orderedChapters.value).map((n) => [n.num, n.rows]))
  const ids = nums.flatMap((num) => (byNum.get(num) ?? []).map((c) => c.id))
  void commitChapterOrder(t.value, ids, 'manual')
}
function dropOnNum(targetNum: string) {
  const from = dragNum.value
  clearDrag()
  if (!t.value || from === null || from === targetNum) return
  const nums = groupByNum(orderedChapters.value).map((n) => n.num)
  const i = nums.indexOf(from)
  if (i < 0) return
  nums.splice(i, 1)
  const j = nums.indexOf(targetNum)
  nums.splice(j < 0 ? nums.length : j, 0, from)
  applyOrder(nums)
}
function dropAtEnd() {
  const from = dragNum.value
  clearDrag()
  if (!t.value || from === null) return
  const nums = groupByNum(orderedChapters.value).map((n) => n.num).filter((n) => n !== from)
  nums.push(from)
  applyOrder(nums)
}
function sortAuto() {
  if (!t.value) return
  const ids = [...t.value.chapters].sort((a, b) => compareChapterNums(a.num, b.num)).map((c) => c.id)
  void commitChapterOrder(t.value, ids, 'auto')
}

// ---- add entry: a row, optionally with an archive file (edit mode) ----
const importOpen = ref(false)
const iNum = ref('') // the single free-text LABEL
const iLang = ref('')
const iGroup = ref('')
const iUrl = ref('')
const iSection = ref('')
// what is still on its way into this title — the form is free the moment a job is queued
const addingHere = computed(() => mediaJobs.filter((j) => j.titleId === t.value?.id).length)
// the parts this title already has, in the order they first appear
const sectionSuggest = computed(() =>
  [...new Set((t.value?.chapters ?? []).map((c) => c.section).filter(Boolean))])
// This title's own entries first, then everything from the site it came from.
const iLangSuggest = computed(() => langRings(t.value?.chapters ?? [], t.value?.source.domain ?? ''))
const iGroupSuggest = computed(() => groupRings(t.value?.chapters ?? [], t.value?.source.domain ?? ''))
const iLabelScope = computed(() =>
  chaptersInScope(t.value?.chapters ?? [], iLang.value, iGroup.value))
const iLabelSuggest = computed(() => labelChoices(iLabelScope.value))
const iLabelNext = computed(() => nextLabels(iLabelScope.value))
// The next number is already in the box — the dropdown is for the exception, not
// the rule. A label the human typed stands until an entry is filed, and every
// title counts from its own beginning.
const iTouched = ref(false)
// What was open on the title being left closes with it: the add form, a row
// being edited, its subtitles, the pages picked.
watch(() => t.value?.id, () => {
  iTouched.value = false
  importOpen.value = false
  iUrl.value = ''
  editRow.value = null
  subsRow.value = null
  selPages.value = []
})
watch(iLabelNext, (next) => { if (!iTouched.value) iNum.value = next[0] ?? '' }, { immediate: true })

const formEntry = (): MediaEntry => ({
  num: iNum.value.trim(), lang: iLang.value.trim(), group: iGroup.value.trim(), url: iUrl.value.trim(),
  section: iSection.value.trim(),
})
// A job queued: the form is ready for the next entry at once. The label moves
// on and STANDS — the queued entry is no row yet, so the suggestion would
// offer its label again, and a row landing later must not take the box back.
function queued() {
  importOpen.value = false
  iNum.value = nextLabel(iNum.value.trim())
  iTouched.value = true
  iUrl.value = ''
}
function queueEntryArchive(file: File) {
  if (!t.value) return
  queueMedia({ titleId: t.value.id, entry: formEntry(), chapterId: '', kind: 'archive', files: [file] })
  queued()
}
// the same form, without a file: just create the chapter row
async function addRowOnly() {
  if (!t.value || !iNum.value.trim()) return
  if (await addChapterRow(t.value, formEntry())) {
    iNum.value = nextLabel(iNum.value.trim())
    iTouched.value = false
    iUrl.value = ''
  }
}
// the same form from loose images: the job reuses an identical row or makes
// one, then adds the files as its pages
function queueEntryImages(files: File[]) {
  if (!files.length || !t.value || !iNum.value.trim()) return
  queueMedia({ titleId: t.value.id, entry: formEntry(), chapterId: '', kind: 'images', files })
  queued()
}
// ONE entry point for the entry's media: an archive or a set of images — the
// branch is decided by what actually arrived. The OS can't offer files and a
// folder in one dialog: a folder of images has its own button, or is dropped.
const filesEl = ref<HTMLInputElement | null>(null)
const entryDirEl = ref<HTMLInputElement | null>(null)
async function handleEntryFiles(files: File[]) {
  if (!files.length) return
  // one file becomes the entry's media (an archive of pages, or an episode);
  // several images accumulate into one chapter's pages
  const whole = files.filter((f) => ARCHIVE_RE.test(f.name) || VIDEO_RE.test(f.name))
  const images = files.filter((f) => IMAGE_RE.test(f.name))
  if (whole.length === 1 && !images.length) queueEntryArchive(whole[0])
  else if (images.length) queueEntryImages(sortFilesNat(images))
  else store.error = 'Pick ONE archive or video file, or several images'
}
async function onEntryFiles(e: Event) {
  const input = e.target as HTMLInputElement
  const files = [...(input.files ?? [])]
  input.value = ''
  await handleEntryFiles(files)
}
// drag & drop onto the form: files AND folders (walked recursively)
const entryDropHot = ref(false)
async function filesFromDataTransfer(dt: DataTransfer): Promise<File[]> {
  const entries = [...dt.items].map((i) => i.webkitGetAsEntry?.()).filter((x): x is FileSystemEntry => !!x)
  if (!entries.length) return [...dt.files]
  const out: File[] = []
  async function walk(entry: FileSystemEntry): Promise<void> {
    if (entry.isFile) {
      out.push(await new Promise<File>((res, rej) => (entry as FileSystemFileEntry).file(res, rej)))
    } else if (entry.isDirectory) {
      const reader = (entry as FileSystemDirectoryEntry).createReader()
      // readEntries returns batches (≤100) — keep reading until it runs dry
      for (;;) {
        const batch = await new Promise<FileSystemEntry[]>((res, rej) => reader.readEntries(res, rej))
        if (!batch.length) break
        for (const e of batch) await walk(e)
      }
    }
  }
  for (const e of entries) await walk(e)
  return out
}
async function onEntryDrop(e: DragEvent) {
  entryDropHot.value = false
  if (!e.dataTransfer || !iNum.value.trim()) return
  await handleEntryFiles(await filesFromDataTransfer(e.dataTransfer))
}

// attach (or replace) an archive file on an EXISTING row — the per-row ⬇ button
const attachFor = ref<Chapter | null>(null)
const attachEl = ref<HTMLInputElement | null>(null)
function pickAttach(c: Chapter) {
  attachFor.value = c
  attachEl.value?.click()
}
async function onAttachFile(e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  const c = attachFor.value
  attachFor.value = null
  if (!file || !c || !t.value) return
  queueMedia({ titleId: t.value.id, entry: { num: c.num, lang: c.lang, group: c.group }, chapterId: c.id,
               kind: 'archive', files: [file] })
}

// ---- covers: a title may wear several ----
//
// Not draft state. Cover bytes have always been written straight to the vault
// (the draft carries at most the ONE the capture picked), so adding, removing
// and reordering are immediate write-throughs like fav and rating are.
const coverFileEl = ref<HTMLInputElement | null>(null)
// which slot the file picker is filling: -1 replaces the first, MAX appends
const coverSlot = ref(-1)

function pickCover(slot: number) {
  coverSlot.value = slot
  coverFileEl.value?.click()
}

async function onCoverFile(e: Event) {
  const input = e.target as HTMLInputElement
  const f = input.files?.[0]
  const append = coverSlot.value >= 0
  input.value = ''
  coverSlot.value = -1
  if (!f || !t.value) return
  const bytes = new Uint8Array(await f.arrayBuffer())
  let bin = ''
  for (let i = 0; i < bytes.length; i += 32768) bin += String.fromCharCode(...bytes.subarray(i, i + 32768))
  try {
    cache([await api.setCover(t.value.id, {
      data: btoa(bin), contentType: f.type || 'image/jpeg', append,
    })])
  } catch (err) {
    store.error = err instanceof Error ? err.message : String(err)
  }
}

async function removeCover(slot?: number) {
  const title = t.value
  // A slot is a position in the list the SERVER holds; mid-reorder the strip is
  // showing one it has not applied yet, so the × would take a different cover
  // than the one under the pointer.
  if (!title || (slot !== undefined && reordering.value)) return
  const many = title.ownCovers.length > 1
  const ok = await askConfirm({
    title: slot === undefined && many ? 'Remove every cover' : 'Remove cover',
    danger: true, okLabel: 'Remove',
    message: slot === undefined && many
      ? `Remove all ${title.ownCovers.length} stored cover images?`
      : 'Remove the stored cover image?',
  })
  if (!ok) return
  try { cache([await api.deleteCover(title.id, slot)]) } catch (e) { store.error = String(e) }
}

// Reorder is drag-and-drop over the strip. The move is shown at once and the
// server is told afterwards, like the chapter order is — a strip that waits for
// a round trip before it moves reads as a strip that ignored the drag.
const dragCover = ref<number | null>(null)
const coverDrop = ref<number | null>(null)
const shownCovers = ref<string[] | null>(null)   // the optimistic order, if any
// A reorder names the covers by their positions in the list the SERVER holds.
// While one is in flight the strip is showing a list the server has not applied
// yet, so a second drag would send positions into the wrong list — the strip
// simply does not drag until the first answer is in.
const reordering = ref(false)
const ownCovers = computed(() => shownCovers.value ?? t.value?.ownCovers ?? [])
watch(() => t.value?.ownCovers, () => { shownCovers.value = null })

function clearCoverDrag() {
  dragCover.value = null
  coverDrop.value = null
}

async function onCoverDrop(to: number) {
  const from = dragCover.value
  const title = t.value
  clearCoverDrag()
  if (from === null || to === from || !title || reordering.value) return
  // The strip outlines the tile you are ON, so the drop means "it lands here";
  // `movedBefore` inserts BEFORE its target, which is one short going right.
  const order = movedBefore(title.ownCovers.map((_c, i) => i), from, to > from ? to + 1 : to)
  shownCovers.value = order.map((i) => title.ownCovers[i])
  reordering.value = true
  try {
    cache([await api.reorderCovers(title.id, order)])
  } catch (e) {
    store.error = String(e)
    shownCovers.value = null
  } finally {
    reordering.value = false
  }
}

// ---- the pages pane (right column, open by default) ----
// Server-side thumbnails: the grid loads downscaled cached JPEGs, never the
// full-size pages — a 54-page chapter is a few MB of previews, not ~50 MB.
const openPages = ref<string | null>(null)
const pageCount = ref(0)
const selPages = ref<number[]>([])
const pagesError = ref('')

const THUMB_SIZES = { s: { grid: 104, w: 160 }, m: { grid: 150, w: 280 }, l: { grid: 220, w: 440 } } as const
type ThumbKey = keyof typeof THUMB_SIZES
const thumbKey = ref<ThumbKey>(readLocalOne('lb.pageThumb', ['s', 'm', 'l'] as const, 'm'))
watch(thumbKey, (v) => writeLocalOne('lb.pageThumb', v))
const thumb = computed(() => THUMB_SIZES[thumbKey.value])

const openChapter = computed<Chapter | undefined>(() =>
  t.value?.chapters.find((c) => c.id === openPages.value))

// How tall the pane may be. It is STICKY, so the viewport alone cannot answer:
// at the top of the page it begins below the metadata band, and a height taken
// from `100vh` there runs off the bottom of the window — which is what cut the
// player's controls off. So it is measured from where the pane actually begins,
// and only when the layout above it changes: a max-height that moved with the
// scroll would resize a playing video under the cursor.
// The page itself does not scroll: the record's head is the head, and what
// scrolls is the content under it — the entry list, or the pages.

// THE HEAD. Collapsed it is a fixed slab that always fits, so the page never
// grows a scrollbar of its own; opened it shows everything a title carries and
// takes its scroll with it. A record with little metadata never clips, and then
// there is nothing to open — the control only appears when something is hidden.
const bandEl = ref<HTMLElement | null>(null)
const headOpen = ref(readLocalOne('lb.titleHead', ['on', 'off'] as const, 'off') === 'on')
const headClipped = ref(false)
watch(headOpen, (v) => writeLocalOne('lb.titleHead', v ? 'on' : 'off'))
function measureHead() {
  const el = bandEl.value
  if (el) headClipped.value = el.scrollHeight > el.clientHeight + 4
}
// The pane is ONE box: the row's whole left side, the same for a page grid, a
// preview sheet and a playing episode. Nothing is measured and nothing resizes
// when playback starts — only what is drawn inside it changes.
let headWatch: ResizeObserver | null = null
onMounted(() => {
  headWatch = new ResizeObserver(measureHead)
  // the band's own box does not change when its CONTENT grows past the cap, so
  // what is watched is the content
  const band = bandEl.value
  if (band) for (const el of [band, ...band.children]) headWatch.observe(el)
  measureHead()
})
onBeforeUnmount(() => headWatch?.disconnect())
watch(() => [t.value?.id, editing.value, headOpen.value], () => void nextTick(() => {
  // A band that scrolled — the editor, an opened head — must not hand its offset
  // to the slab that replaces it: overflow:hidden keeps scrollTop, and the cover
  // came back from a save with its top cut off.
  if (bandEl.value) bandEl.value.scrollTop = 0
  measureHead()
}))

function pageSrc(cid: string, index: number, v: string): string {
  // cap 1.5 crops webtoon-length pages to the tiles' 2:3 shape (previews only)
  return api.chapterPageSrc(t.value!.id, cid, index, v, thumb.value.w, 1.5)
}
const pagesTitle = ref<string | null>(null) // which TITLE the pane belongs to
async function selectPages(c: Chapter) {
  // An episode opens in the SAME pane a chapter's pages do — it just shows a
  // player instead of a page grid, and plays right there. Only the pane's
  // fullscreen button hands over to the reader.
  if (c.kind === 'video') {
    pagesTitle.value = t.value?.id ?? null
    openPages.value = c.id
    selPages.value = []
    pageCount.value = 0
    pagesError.value = ''
    return
  }
  if (!c.dl || !c.pages) {
    // in edit mode a BARE entry opens too — an empty pane whose "Add images"
    // creates the archive; outside edit mode there is nothing to show
    if (!editMode.value || !t.value) return
    pagesTitle.value = t.value.id
    openPages.value = c.id
    selPages.value = []
    selAnchor.value = null
    pageCount.value = 0
    pagesError.value = ''
    return
  }
  const tid = t.value!.id
  pagesTitle.value = tid
  openPages.value = c.id
  selPages.value = []
  pageCount.value = 0
  pagesError.value = ''
  try {
    const n = (await api.chapterPages(tid, c.id)).count
    // a stale response (tab switched mid-flight) must not clobber the pane
    if (t.value?.id === tid && openPages.value === c.id) pageCount.value = n
  } catch (e) {
    if (t.value?.id === tid) pagesError.value = e instanceof Error ? e.message : String(e)
  }
}
// the pane opens BY DEFAULT on the first downloaded chapter. NOTE: chapter ids
// can COLLIDE across titles (same num+lang+group hash) — "the same chapter is
// still open" is only true when the TITLE hasn't changed either.
watch(() => [t.value?.id, t.value?.chapters], () => {
  const chapters = t.value?.chapters ?? []
  const current = chapters.find((c) => c.id === openPages.value && isReadable(c))
  if (current && pagesTitle.value === t.value?.id) return
  const first = chapters.find(isReadable)
  openPages.value = null
  pageCount.value = 0
  if (first) void selectPages(first)
}, { immediate: true, deep: false })
function togglePageSel(index: number) {
  if (!editMode.value) return
  const k = selPages.value.indexOf(index)
  if (k >= 0) selPages.value.splice(k, 1)
  else selPages.value.push(index)
}
// range selection: a plain click anchors, Shift+click selects anchor→here
const selAnchor = ref<number | null>(null) // display position of the last plain click
// outside edit mode a page tile opens the READER right at that page
function onTileClick(pos: number, srcIdx: number, e: MouseEvent) {
  if (editMode.value) {
    if (e.shiftKey && selAnchor.value !== null) {
      const [a, b] = selAnchor.value <= pos ? [selAnchor.value, pos] : [pos, selAnchor.value]
      const set = new Set(selPages.value)
      for (const idx of pageMap.value.slice(a, b + 1)) set.add(idx)
      selPages.value = [...set]
    } else {
      togglePageSel(srcIdx)
      selAnchor.value = pos
    }
    return
  }
  if (t.value && openPages.value) void openReader(t.value.id, openPages.value, pos)
}
// ---- pages: add loose images / a folder; move the selection between entries ----
const addImgEl = ref<HTMLInputElement | null>(null)
async function pickAddImagesRow(c: Chapter) {
  await selectPages(c)
  await nextTick() // the pane's hidden input mounts with the selection
  addImgEl.value?.click()
}
const addDirEl = ref<HTMLInputElement | null>(null)
// upload order = page order: natural-sort by file name ('page2' before 'page10'),
// because the OS file picker's order is arbitrary
function sortFilesNat(files: File[]): File[] {
  const key = (s: string) => s.split(/(\d+)/).map((t) => (/^\d+$/.test(t) ? t.padStart(8, '0') : t.toLowerCase())).join('')
  return files.sort((a, b) => key(a.name).localeCompare(key(b.name)))
}
async function onAddImages(e: Event) {
  const input = e.target as HTMLInputElement
  const files = sortFilesNat([...(input.files ?? [])])
  input.value = ''
  const cid = openPages.value
  const c = t.value?.chapters.find((x) => x.id === cid)
  if (!files.length || !t.value || !c) return
  queueMedia({ titleId: t.value.id, entry: { num: c.num, lang: c.lang, group: c.group }, chapterId: c.id,
               kind: 'images', files })
}
// The open entry's media changed — pages added from here, by the queue, or
// anywhere else: its pane counts them again. Only on the SAME title: entry ids
// can repeat across titles, and a switch is selectPages' business.
watch(() => [t.value?.id, t.value?.chapters.find((c) => c.id === openPages.value)?.v] as const,
  ([tid, v], [prevTid, prevV]) => {
    const cid = openPages.value
    if (!tid || !cid || tid !== prevTid || !v || v === prevV) return
    void api.chapterPages(tid, cid).then((r) => {
      if (t.value?.id === tid && openPages.value === cid) pageCount.value = r.count
    }).catch(() => { /* the pane keeps what it had */ })
  })

const moveOpen = ref(false)
const moveRoot = ref<HTMLElement | null>(null)
function onDocDown(e: MouseEvent) {
  if (moveRoot.value && !moveRoot.value.contains(e.target as Node)) moveOpen.value = false
}
onMounted(() => document.addEventListener('mousedown', onDocDown))
onBeforeUnmount(() => document.removeEventListener('mousedown', onDocDown))

// move targets: every OTHER entry, in display order (translations are concrete
// targets of their own — each is its own archive)
const moveTargets = computed<ChapterNode[]>(() => groupByNum(orderedChapters.value))
// (The pane counts the pages again by itself: the entry's media changed.)
async function movePagesTo(targetId: string) {
  const tid = t.value?.id
  const cid = openPages.value
  if (!tid || !cid || !selPages.value.length || targetId === cid) return
  moveOpen.value = false
  try {
    const saved = await api.moveChapterPages(tid, cid, targetId, selPages.value.map(serverIdx))
    cache([saved])
    if (t.value?.id !== tid || openPages.value !== cid) return // left meanwhile
    selPages.value = []
    // emptied, the entry has nothing to show: the pane's watch picks the first one
    if (!saved.chapters.some((c) => c.id === cid && c.dl && c.pages)) openPages.value = null
  } catch (err) {
    store.error = err instanceof Error ? err.message : String(err)
  }
}
// "New entry from selection": create the row, then move into it
const newFromSel = ref(false)
const nLabel = ref('')
const nLang = ref('')
const nGroup = ref('')
async function createEntryFromSelection() {
  if (!t.value || !nLabel.value.trim()) return
  const ch = { num: nLabel.value.trim(), lang: nLang.value.trim(), group: nGroup.value.trim() }
  const row = await addChapterRow(t.value, ch)
  if (!row) return
  newFromSel.value = false
  nLabel.value = ''
  await movePagesTo(row.id)
}

// Manual page order — LOCAL-FIRST with STABLE urls: pageMap maps display
// position → ORIGINAL page index (pane-open time); tiles keep their src for
// the whole edit session, so a move never reloads a single image. lastSync
// mirrors what the SERVER order currently is — each write is expressed
// relative to it; the mapping only resets (with a URL re-version) when the
// pane re-opens the chapter.
const dragPage = ref<number | null>(null)   // display position being dragged
const pageDrop = ref<number | null>(null)   // display position we land BEFORE; -1 = end
const pageMap = ref<number[]>([])
let lastSync: number[] = []
watch(pageCount, (n) => {
  pageMap.value = [...Array(n).keys()]
  lastSync = [...pageMap.value]
}, { immediate: true })
// selection and delete/move talk to the server in CURRENT server indexes
function serverIdx(orig: number): number {
  return lastSync.indexOf(orig)
}
function onPageDrop(target: number) {
  const from = dragPage.value
  dragPage.value = null
  pageDrop.value = null
  if (from === null || target === from || !t.value || !openPages.value) return
  const map = [...pageMap.value]
  const [moved] = map.splice(from, 1)
  const at = target < 0 ? map.length : target > from ? target - 1 : target
  map.splice(at, 0, moved)
  pageMap.value = map // the visual move happens NOW; no URL changes at all
  void applyPageOrder()
}
// Each write is expressed relative to lastSync, which only advances when the
// server answers — so a second drop while the first is in flight would compute
// its permutation against an order the vault has already left. They queue.
let orderChain: Promise<void> = Promise.resolve()
function applyPageOrder(): Promise<void> {
  orderChain = orderChain.then(sendPageOrder, sendPageOrder)
  return orderChain
}

async function sendPageOrder() {
  const want = [...pageMap.value]
  const order = want.map((orig) => lastSync.indexOf(orig))
  if (order.some((i) => i < 0)) return // the pane reset under us; nothing to send
  try {
    cache([await api.reorderChapterPages(t.value!.id, openPages.value!, order)])
    lastSync = want
  } catch (e) {
    store.error = e instanceof Error ? e.message : String(e)
    pageMap.value = [...lastSync] // revert the visual move on failure
  }
}

async function deleteSelectedPages() {
  const tid = t.value?.id
  const cid = openPages.value
  const picked = selPages.value.map(serverIdx)
  if (!tid || !cid || !picked.length) return
  const ok = await askConfirm({
    title: 'Delete pages', danger: true, okLabel: 'Delete',
    message: `Delete ${picked.length} page(s) from this chapter's archive? The file is rewritten without them.`,
  })
  if (!ok) return
  try {
    cache([await api.deleteChapterPages(tid, cid, picked)])
    if (t.value?.id === tid && openPages.value === cid) selPages.value = []
  } catch (e) { store.error = String(e) }
}
// Windows refuses to unlink a file that is still open, and the surface showing
// this very entry is the one holding it. So it is closed FIRST and given a beat
// to drop the connection — otherwise deleting the episode you are watching
// fails, and (before the vault deleted in a safe order) left the entry gutted.
async function releaseIfOpen(cid: string) {
  if (openPages.value !== cid) return
  openPages.value = null
  await nextTick()
  await new Promise((r) => setTimeout(r, 150))
}

async function removeDownload(c: Chapter) {
  if (!t.value) return
  const ok = await askConfirm({
    title: 'Remove download', danger: true, okLabel: 'Remove',
    message: `Remove the downloaded file for ch. ${c.num}${c.lang ? ' · ' + c.lang : ''}? The chapter row stays.`,
  })
  if (!ok) return
  try {
    await releaseIfOpen(c.id)
    cache([await api.deleteChapterMedia(t.value.id, c.id)])
  } catch (e) { store.error = String(e) }
}
async function removeRow(c: Chapter) {
  if (!t.value) return
  const ok = await askConfirm({
    title: 'Remove chapter', danger: true, okLabel: 'Remove',
    message: `Remove chapter ${c.num}${c.lang ? ' · ' + c.lang : ''}${c.group ? ' · ' + c.group : ''} AND its downloaded file?`,
  })
  if (!ok) return
  try {
    await releaseIfOpen(c.id)
    cache([await api.deleteChapterRow(t.value.id, c.id)])
  } catch (e) { store.error = String(e) }
}
</script>

<template>
  <div class="tv viewcol" v-if="t || editing">
    <!-- ONE band over the record: where you are, and what you can do to it -->
    <div class="head">
      <template v-if="!editing">
        <HistoryNav />
        <span class="crumb" @click="goLibrary()">Library</span>
        <span class="csep">›</span>
        <span class="cnow">{{ pageTitle }}</span>
        <div style="flex:1"></div>
        <button class="btn" @click="startMetaEdit"><Icon name="edit" :size="14" :sw="1.9" />Edit metadata</button>
        <button v-if="t" class="btn" title="Open the source page with this title as the capture target"
                @click="openInBrowser(t.id)">
          <Icon name="browser" :size="14" :sw="1.9" />Capture from web
        </button>
        <button v-if="t && canOpenFolder" class="btn" title="Open the title's own folder in the library"
                @click="openFolder">
          <Icon name="folder" :size="14" :sw="1.9" />Show in folder
        </button>
        <button v-if="t" class="btn danger" title="Delete the title and its files on disk" @click="removeTitle">
          <Icon name="x" :size="14" :sw="2" />Delete title
        </button>
      </template>
      <template v-else>
        <span class="editing"><Icon name="edit" :size="14" :sw="1.9" />{{ creating ? 'New title' : 'Editing metadata' }}</span>
        <span v-if="isDirty()" class="dirtymark">· unsaved</span>
        <div style="flex:1"></div>
        <MenuButton icon="settings" title="Which fields this page shows" :width="300">
          <FieldVisibility title="FIELDS ON TITLE PAGES" :fields="shownFields" :hidden="hiddenFieldsHere"
                           note="Your setting — it applies to every title. What a source offers the capture picker is set in the capture panel."
                           @set="(id, h) => setFieldHidden('title', id, h)" />
        </MenuButton>
        <button class="btn ghost" @click="cancelMetaEdit">Cancel</button>
        <button class="btn accent" :disabled="!draftState.cur?.meta.title.trim() || draftState.cur?.saving"
                @click="saveMeta">
          <Icon name="check" :size="13" :sw="2.2" />{{ draftState.cur?.saving ? 'Saving…' : (creating ? 'Create' : 'Save') }}
        </button>
      </template>
    </div>

    <div class="viewscroll">
    <div ref="bandEl" class="band" :class="{ open: headOpen, edit: editing, clipped: headClipped && !headOpen && !editing }">
      <!-- editing? the cover is a field of the editor like any other -->
      <div v-if="t && !editing" class="coverwrap">
        <div class="cover" :style="coverStyle(t, 480)">
          <template v-if="!t.cover">
            <div class="ctitle">{{ t.title }}</div>
            <div class="cstory mono">{{ t.authors.join(', ') }}</div>
          </template>
          <button class="favbtn" :style="{ color: t.fav ? 'var(--fav)' : '#cfd3dc' }" @click="setFavorite(t, !t.fav)">
            <Icon name="star" :size="16" :sw="1.8" :fill="t.fav ? 'var(--fav)' : 'none'" />
          </button>
          <div class="covacts">
            <button class="covbtn" :title="ownCovers.length ? 'Replace the first cover with an image file' : 'Set a cover from an image file'" @click="pickCover(-1)">
              <Icon name="image" :size="13" :sw="1.9" />
            </button>
            <button v-if="ownCovers.length" class="covbtn"
                    :title="ownCovers.length > 1 ? 'Remove every cover' : 'Remove cover'" @click="removeCover()">
              <Icon name="x" :size="12" :sw="2.2" />
            </button>
          </div>
          <input ref="coverFileEl" type="file" accept="image/*" style="display:none" @change="onCoverFile" />
        </div>

        <!-- the STORED covers, in the order they rotate in. A title showing a
             stand-in cut from its own media has none, so the strip is just + -->
        <div class="striplbl">
          <span>COVERS</span>
          <span v-if="ownCovers.length" class="cnt mono">{{ ownCovers.length }} of {{ MAX_COVERS }}</span>
        </div>
        <div class="strip">
          <div v-for="(c, i) in ownCovers" :key="c" class="ctile"
               :class="{ first: i === 0, drop: coverDrop === i }"
               :style="{ backgroundImage: `url(&quot;${coverAt(c, 120)}&quot;)` }"
               :title="i === 0 ? 'Shown everywhere; drag to reorder' : 'Drag to reorder'"
               :draggable="!reordering" @dragstart="dragCover = i" @dragend="clearCoverDrag"
               @dragover.prevent="coverDrop = i" @drop.prevent="onCoverDrop(i)">
            <span class="no mono">{{ i + 1 }}</span>
            <button class="kill" title="Remove this cover" :disabled="reordering"
                    @click.stop="removeCover(i)">
              <Icon name="x" :size="10" :sw="2.6" />
            </button>
          </div>
          <button v-if="ownCovers.length < MAX_COVERS" class="cadd" title="Add another cover"
                  :class="{ drop: coverDrop === ownCovers.length }"
                  @click="pickCover(ownCovers.length)"
                  @dragover.prevent="coverDrop = ownCovers.length" @drop.prevent="onCoverDrop(ownCovers.length)">
            <Icon name="plus" :size="14" :sw="2.2" />
          </button>
        </div>
      </div>

      <div v-if="t && !editing" class="info">
        <div class="badges">
          <span v-if="t.type" class="typebadge">{{ t.type }}</span>
          <span v-if="t.status" class="statusbadge"><span class="sdot" :style="{ background: statusColor(t.status) }"></span>{{ t.status }}</span>
          <span v-if="t.year" class="yearbadge mono">{{ t.year }}</span>
        </div>

        <h1 class="title">{{ t.title }}</h1>
        <div v-if="t.alt" class="alt">{{ t.alt }}</div>

        <!-- empty fields simply don't render — the page shows what IS known -->
        <div v-if="activeFlags.length" class="metarow">
          <span class="eyebrow">FLAGS</span>
          <div class="wrap">
            <span v-for="f in activeFlags" :key="f.key" class="flagtag"
                  :style="{ color: f.color, borderColor: f.color }">{{ f.label.toUpperCase() }}</span>
          </div>
        </div>

        <!-- one row per role, so every label sits in the one column: two roles
             sharing a line put the second one wherever the first happened to
             end -->
        <div v-for="role in makers" :key="role.label" class="metarow">
          <span class="eyebrow">{{ role.label }}</span>
          <div class="wrap">
            <a v-for="name in role.names" :key="name" class="authorlink"
               :title="`${name} — open the page`" @click="openValuePage(role.field, name)"
               @mousedown.middle.prevent="openValuePage(role.field, name, true)"
               @mouseenter="peekOn($event, role.field, name)" @mouseleave="peekOff">
              <span class="avatar">{{ initials(name) }}</span><span class="pname">{{ name }}</span>
            </a>
          </div>
        </div>

        <div v-if="sourceChips.length" class="metarow">
          <span class="eyebrow">{{ sourceChips.length > 1 ? 'SOURCES' : 'SOURCE' }}</span>
          <div class="wrap">
            <template v-for="s in sourceChips" :key="s.domain">
              <span class="srcchip"
                    :title="s.bound
                      ? `${s.url}${s.count ? `\n${s.count} downloaded from here` : ''}`
                      : `${s.count} downloaded from ${s.domain} — open the latest one's page`"
                    @click="openInBrowser(t.id, s.url)">
                <span class="srcinit">
                  <img v-if="!noIcon[s.domain]" class="favimg" :src="faviconFor(s.domain)" alt=""
                       @error="noIcon[s.domain] = true" />
                  <template v-else>{{ (s.domain.slice(0, 2) || '?').toUpperCase() }}</template>
                </span>{{ s.domain }}
                <span v-if="s.count" class="srcn mono">{{ s.count }}</span>
                <Icon name="forward" :size="11" :sw="2" style="color:var(--tx3)" />
              </span>
            </template>
          </div>
        </div>

        <div class="metarow">
          <span class="eyebrow">MY RATING</span>
          <div class="wrap">
            <span v-for="i in 5" :key="i" class="ratestar"
                  :style="{ color: i <= t.rating ? 'var(--warn)' : 'var(--tx3)' }"
                  @click="setRating(t, i)">
              <Icon name="star" :size="20" :sw="1.4" :fill="i <= t.rating ? 'var(--warn)' : 'none'" />
            </span>
            <span class="rateval">{{ t.rating }}/5</span>
          </div>
        </div>

        <div v-if="t.characters.length" class="metarow">
          <span class="eyebrow">CAST</span>
          <div class="wrap"><span v-for="ch in t.characters" :key="ch" class="genre link" :title="`${ch} — open the page`" @click="openValuePage('characters', ch)"
                                  @mousedown.middle.prevent="openValuePage('characters', ch, true)"
                                  @mouseenter="peekOn($event, 'characters', ch)" @mouseleave="peekOff">{{ ch }}</span></div>
        </div>
        <div v-if="t.genres.length" class="metarow">
          <span class="eyebrow">GENRES</span>
          <div class="wrap"><span v-for="g in t.genres" :key="g" class="genre link" :title="`${g} — open the page`" @click="openValuePage('genres', g)"
                                  @mousedown.middle.prevent="openValuePage('genres', g, true)"
                                  @mouseenter="peekOn($event, 'genres', g)" @mouseleave="peekOff">{{ g }}</span></div>
        </div>
        <div v-if="t.tags.length" class="metarow">
          <span class="eyebrow">TAGS</span>
          <div class="wrap"><span v-for="tg in t.tags" :key="tg" class="tag link" :title="`${tg} — open the page`" @click="openValuePage('tags', tg)"
                                  @mousedown.middle.prevent="openValuePage('tags', tg, true)"
                                  @mouseenter="peekOn($event, 'tags', tg)" @mouseleave="peekOff">{{ tg }}</span></div>
        </div>

        <!-- one row per filled field, drawn by its type -->
        <div v-for="row in extraRows" :key="row.f.id" class="metarow">
          <span class="eyebrow">{{ row.f.label.toUpperCase() }}</span>
          <div v-if="row.f.type === 'list'" class="wrap">
            <span v-for="v in row.list" :key="v" class="genre" :class="{ link: linked(row.f) }"
                  :title="hasValuePage(row.f.id) ? `${v} — open the page` : row.f.facet ? `Show ${v} in the library` : undefined"
                  @click="jumpTo(row.f, v)" @mousedown.middle.prevent="jumpTo(row.f, v, true)"
                  @mouseenter="peekOn($event, row.f.id, v)" @mouseleave="peekOff">
              {{ v }}
            </span>
          </div>
          <p v-else-if="row.f.control === 'multiline'" class="plainval multi">{{ row.text }}</p>
          <div v-else class="wrap">
            <span class="plainval" :class="{ num: row.f.type === 'number' || row.f.type === 'date',
                                             link: row.f.facet }"
                  :title="row.f.facet ? `Show ${row.text} in the library` : undefined"
                  @click="jumpTo(row.f, row.text)">{{ row.text }}</span>
          </div>
        </div>

        <p v-if="t.desc" class="desc">{{ t.desc }}</p>
      </div>

      <!-- THE editor — the same component the capture dock renders, with room -->
      <div v-else class="info">
        <MetadataEditor wide surface="title" />
      </div>

      <button v-if="!editing && (headClipped || headOpen)" class="btn ghost small headmore"
              :title="headOpen ? 'Show less of the record' : 'Show everything this record carries'"
              @click="headOpen = !headOpen">
        <Icon name="chevron" :size="12" :sw="2.2" :style="headOpen ? 'transform:rotate(180deg)' : ''" />
        {{ headOpen ? 'Less' : 'More' }}
      </button>
    </div>

    <!-- CONTENTS: entries with ONE free-text label; a label with several
         translations groups into a guide-lined block (contents-editor-mockup v3) -->
    <div v-if="t && !editing" class="lower">
      <!-- the pages pane: what is open, on the left — the reader and the player
           keep their list on the right too. Open by default; the wall has none. -->
      <div v-if="!paneless && (editMode || t.chapters.some(isReadable))" class="pagespane">
        <div class="pghead">
          <span v-if="openChapter" class="mono pglabel">{{ openChapter.num }}<template v-if="openChapter.lang"> · {{ openChapter.lang }}</template> — {{ openChapter.kind === 'video' ? (mediaLabel(openChapter) || 'video') : `${pageCount} pages` }}<template v-if="selPages.length"> · <span style="color:var(--accent)">{{ selPages.length }} selected</span></template></span>
          <div style="flex:1"></div>
          <button v-if="openChapter?.kind === 'video' && openChapter.dl" class="btn ghost small"
                  title="Open this episode in the full window — the episode list travels with it. The player's own button is what fills the screen."
                  @click="t && openReader(t.id, openChapter.id, 0)">
            <Icon name="forward" :size="12" :sw="2" />Open player
          </button>
          <template v-if="editMode && openChapter">
            <!-- pages are added to page media only: an episode is its video file -->
            <template v-if="openChapter.kind !== 'video'">
              <button class="btn ghost small" title="Append image files to this entry (its archive is created on first add)" @click="addImgEl?.click()">
                <Icon name="plus" :size="12" :sw="2.2" />Add images
              </button>
              <button class="btn ghost small" title="Pick a folder and append every image in it to this entry" @click="addDirEl?.click()">Add folder…</button>
            </template>
            <span ref="moveRoot" class="movewrap">
              <button v-if="selPages.length" class="btn small" title="Move the selected pages into another entry" @click="moveOpen = !moveOpen">Move to…</button>
              <div v-if="moveOpen" class="movemenu">
                <template v-for="node in moveTargets" :key="node.num">
                  <div v-if="node.rows.length > 1" class="mvhead mono">{{ node.num }}</div>
                  <template v-for="c in node.rows" :key="c.id">
                    <div v-if="c.id !== openPages" class="mvrow" :class="{ sub: node.rows.length > 1 }" @click="movePagesTo(c.id)">
                      <span v-if="node.rows.length === 1" class="mono mvnum">{{ c.num }}</span>
                      <span v-if="node.rows.length > 1 || c.lang || c.group" class="trbadge"><span class="mono" style="color:var(--accent);font-size:9px">{{ c.lang || '?' }}</span><template v-if="c.group">{{ c.group }}</template></span>
                      <span class="mvpg mono">{{ mediaLabel(c, '+ creates file') || '+ creates file' }}</span>
                    </div>
                  </template>
                </template>
                <div v-if="!newFromSel" class="mvrow new" @click.stop="newFromSel = true">+ New entry from selection…</div>
                <div v-else class="mvform" @click.stop>
                  <input v-model="nLabel" class="iin" placeholder="Label *" />
                  <div style="display:flex;gap:6px">
                    <input v-model="nLang" class="iin" style="width:64px" placeholder="EN" />
                    <input v-model="nGroup" class="iin" style="flex:1;min-width:0" placeholder="group" />
                  </div>
                  <button class="btn accent small" :disabled="!nLabel.trim()" @click="createEntryFromSelection">Create + move {{ selPages.length }}</button>
                </div>
              </div>
            </span>
            <button v-if="selPages.length" class="btn dangerbtn small" @click="deleteSelectedPages">
              <Icon name="x" :size="12" :sw="2.2" />Delete {{ selPages.length }}
            </button>
            <input ref="addImgEl" type="file" accept="image/*" multiple style="display:none" @change="onAddImages" />
            <input ref="addDirEl" type="file" webkitdirectory style="display:none" @change="onAddImages" />
          </template>
          <!-- page thumbnails have a size; an episode's surface is the pane -->
          <div v-if="openChapter?.kind !== 'video'" class="seg zseg">
            <button v-for="k in (['s', 'm', 'l'] as const)" :key="k" :class="{ on: thumbKey === k }"
                    :title="`Thumbnail size: ${k.toUpperCase()}`" @click="thumbKey = k">{{ k.toUpperCase() }}</button>
          </div>
        </div>
        <VideoSurface v-if="openChapter?.kind === 'video' && openChapter.dl && t"
                      :title="t" :chapter="openChapter" class="panevideo" />
        <div v-else-if="pagesError" class="pgerror">Could not read the archive's pages: {{ pagesError }}</div>
        <div v-else-if="openChapter && openChapter.kind !== 'video' && !pageCount" class="pgerror">
          {{ openChapter.dl ? "No readable pages in this archive." : "No pages yet — use “Add images” to start this entry." }}
        </div>
        <div v-else-if="openChapter" class="pgrid scroll">
          <div v-for="(srcIdx, pos) in pageMap" :key="`${openChapter.id}-${srcIdx}`" class="ptile"
               :class="{ sel: selPages.includes(srcIdx), selectable: editMode, pdragging: dragPage === pos, pdrop: pageDrop === pos && dragPage !== null }"
               :style="{ width: thumb.grid + 'px' }"
               :title="editMode ? 'Click to select · Shift+click selects a range · drag to rearrange' : `Read from page ${pos + 1}`"
               :draggable="editMode"
               @dragstart="dragPage = pos" @dragend="dragPage = null; pageDrop = null"
               @dragover.prevent="pageDrop = pos" @drop.prevent="onPageDrop(pos)"
               @click="onTileClick(pos, srcIdx, $event)">
            <img :src="pageSrc(openChapter.id, srcIdx, openChapter.v)" loading="lazy" alt="" />
            <span class="pnum mono">{{ pos + 1 }}</span>
            <span v-if="editMode" class="pcheck" :class="{ on: selPages.includes(srcIdx) }">
              <Icon v-if="selPages.includes(srcIdx)" name="check" :size="10" :sw="3" />
            </span>
          </div>
          <div v-if="dragPage !== null" class="pgend" :class="{ hot: pageDrop === -1 }"
               @dragover.prevent="pageDrop = -1" @drop.prevent="onPageDrop(-1)">move to the end</div>
        </div>
      </div>
      <div class="chapters" :class="{ wide: paneless }">
        <div class="chhead">
          <h2>Contents</h2>
          <span class="mono" style="color:var(--tx3);font-size:12px">{{ t.chapters.length }}</span>
          <!-- media still on its way in, from the add form and the rows alike — Activity has each -->
          <span v-if="addingHere" class="adding mono" title="Being added in the background — see Activity">+ {{ addingHere }} being added</span>
          <Dropdown v-if="langOpts.length > 2" label="LANG" :model-value="langFilter" :options="langOpts" @update:model-value="setFilter({ lang: String($event) })" />
          <Dropdown v-if="groupOpts.length > 2" label="GROUP" :model-value="groupFilter" :options="groupOpts" @update:model-value="setFilter({ group: String($event) })" />
          <div style="flex:1"></div>
          <template v-if="editMode">
            <button class="btn ghost small" @click="importOpen = !importOpen"><Icon name="plus" :size="12" :sw="2.2" />Add entry</button>
            <button v-if="t.chapterOrder === 'manual'" class="btn ghost small" title="Back to smart number order" @click="sortAuto">Sort №</button>
            <button class="btn accent small" @click="editMode = false; selPages = []; importOpen = false; editRow = null">Done</button>
          </template>
          <div v-if="cardView" class="seg colseg" title="Cards side by side">
            <span class="k mono">COLS</span>
            <button v-for="n in COLS[cardView]" :key="n" class="opt" :class="{ on: cols[cardView] === n }"
                    @click="setOfType({ [cardView]: n })">{{ n }}</button>
          </div>
          <div v-if="!editMode" class="seg vseg">
            <button v-for="v in views" :key="v.id" class="opt" :class="{ on: shownView === v.id }" :title="v.title"
                    @click="setOfType({ view: v.id })"><Icon :name="v.icon" :size="14" :sw="1.9" /></button>
          </div>
          <button v-if="!editMode" class="iconbtn chedit" title="Edit contents: add/edit entries, attach files, drag to reorder" @click="startContentsEdit()">
            <Icon name="edit" :size="13" :sw="1.9" />
          </button>
        </div>
        <div v-if="editMode" class="chhint mono">
          drag to reorder{{ filtersActive ? ' (clear the filters first)' : '' }} · drag a translation onto another label to move it there · click pages to select
        </div>
        <!-- only where the labels provably form a run; silent for everything else -->
        <div v-else-if="gapLine" class="chhint mono">missing {{ gapLine }}</div>

        <!-- add entry — the SAME form design as the inline edit below -->
        <div v-if="editMode && importOpen" class="entryform addform" :class="{ drophot: entryDropHot }"
             @dragover.prevent="entryDropHot = true" @dragleave="entryDropHot = false" @drop.prevent="onEntryDrop">
          <EntryFields :label="iNum" @update:label="iNum = $event; iTouched = true"
                       v-model:lang="iLang" v-model:group="iGroup" v-model:url="iUrl" v-model:section="iSection"
                       :section-suggest="sectionSuggest"
                       :lang-suggest="iLangSuggest.near" :group-suggest="iGroupSuggest.near"
                       :lang-more="iLangSuggest.all" :group-more="iGroupSuggest.all"
                       :label-suggest="iLabelSuggest"
                       label-placeholder="5 / 2024 Artworks / Extra" />
          <div class="irow">
            <span class="drophint mono">drop an archive · a video · images · a whole folder</span>
            <div style="flex:1"></div>
            <button class="btn ghost small" @click="importOpen = false; iUrl = ''">Cancel</button>
            <button class="btn ghost small" :disabled="!iNum.trim()" title="Create the entry row without a file — add images later from the pages pane" @click="addRowOnly">Add row only</button>
            <button class="btn small" :disabled="!iNum.trim()" title="A folder of images: its pages, in name order" @click="entryDirEl?.click()">Choose a folder…</button>
            <button class="btn accent small" :disabled="!iNum.trim()" title="One archive (.zip/.cbz/.rar/.7z), a video, or a set of images (webp converts to a standard format)" @click="filesEl?.click()">
              Choose files…
            </button>
          </div>
          <input ref="filesEl" type="file"   :accept="MEDIA_ACCEPT" multiple style="display:none" @change="onEntryFiles" />
          <input ref="entryDirEl" type="file" webkitdirectory style="display:none" @change="onEntryFiles" />
        </div>
        <input ref="attachEl" type="file" :accept="FILE_ACCEPT" style="display:none" @change="onAttachFile" />

        <!-- PAGES: every page of every entry, under the entry it belongs to -->
        <div v-if="tree.length && shownView === 'pages'" class="pagewall scroll" :style="{ '--cols': cols.pages }">
          <template v-for="b in entryBlocks" :key="b.lang ?? ''">
            <div v-if="b.lang !== null" class="chsec langsec mono">{{ b.lang || 'No language' }}<span class="n">{{ b.cards.length }}</span></div>
            <template v-for="{ c, title, section } in b.cards" :key="c.id">
            <div v-if="section" class="chsec mono">{{ section }}</div>
            <div class="pwentry">
              <div class="pwhead">
                <span class="chdot s" :style="{ background: readColor[c.read] }" :title="`${c.read} — click to change`" @click.stop="cycleRead(c)"></span>
                <span class="chtitle"><b class="chnum mono">{{ c.num }}</b><template v-if="title"> {{ title }}</template></span>
                <span v-if="c.lang || c.group" class="trbadge"><span class="mono" style="color:var(--accent);font-size:9px">{{ c.lang || '?' }}</span><template v-if="c.group">{{ c.group }}</template></span>
                <span v-if="c.subtitles?.length" class="ccmark mono" :title="ccTitle(c)">CC {{ ccLangs(c) }}</span>
                <span class="pgcol mono" :class="{ unsup: isUnsupported(c) }"
                      :title="isUnsupported(c) ? unsupportedNote(c) : mediaTitle(c)">{{ mediaLabel(c) }}</span>
              </div>
              <div v-if="!isReadable(c)" class="pwnone mono">{{ c.dl ? 'nothing to show' : 'not downloaded' }}</div>
              <div v-else class="pwgrid">
                <!-- an episode among the pages: its poster, two pages wide -->
                <div v-if="c.kind === 'video'" class="pwep" :title="`Play ${c.num}`" @click="openReader(t.id, c.id, 0)">
                  <EntryPreview :title-id="t.id" :chapter="c" />
                </div>
                <template v-else>
                  <div v-for="i in c.pages" :key="i" class="pwtile" :title="`Read ${c.num} from page ${i}`"
                       @click="openReader(t.id, c.id, i - 1)">
                    <img :src="pageSrc(c.id, i - 1, c.v)" loading="lazy" alt="" />
                    <span class="n mono">{{ i }}</span>
                  </div>
                </template>
              </div>
            </div>
            </template>
          </template>
        </div>
        <div v-else-if="tree.length && cardView" class="cards scroll" :class="cardView" :style="{ '--cols': cols[cardView] }">
          <template v-for="b in entryBlocks" :key="b.lang ?? ''">
            <div v-if="b.lang !== null" class="chsec langsec mono">{{ b.lang || 'No language' }}<span class="n">{{ b.cards.length }}</span></div>
            <template v-for="{ c, title, section } in b.cards" :key="c.id">
            <div v-if="section" class="chsec mono">{{ section }}</div>
            <div class="card"
                 :class="{ open: cardView === 'tiles' && openPages === c.id, off: !isReadable(c) }"
                 @click="openCard(c)">
              <EntryPreview :title-id="t.id" :chapter="c" />
              <div class="cmeta">
                <div class="ct1"><b class="chnum mono">{{ c.num }}</b><span class="ctt">{{ title }}</span></div>
                <div class="ct2">
                  <span class="chdot s" :style="{ background: readColor[c.read] }" :title="`${c.read} — click to change`" @click.stop="cycleRead(c)"></span>
                  <span v-if="c.lang || c.group" class="trbadge"><span class="mono" style="color:var(--accent);font-size:9px">{{ c.lang || '?' }}</span><template v-if="c.group">{{ c.group }}</template></span>
                  <span v-if="c.subtitles?.length" class="ccmark mono" :title="ccTitle(c)">CC {{ ccLangs(c) }}</span>
                  <span class="pgcol mono" :class="{ unsup: isUnsupported(c) }"
                        :title="isUnsupported(c) ? unsupportedNote(c) : mediaTitle(c)">{{ mediaLabel(c) }}</span>
                </div>
              </div>
            </div>
            </template>
          </template>
        </div>
        <div v-else-if="tree.length" class="chlist scroll">
          <template v-for="(node, i) in tree" :key="node.num">
            <div v-if="opensSection(tree, i)" class="chsec mono">{{ node.rows[0].section }}</div>
            <!-- GROUP: header row + translations inside a guide-lined block -->
            <template v-if="node.rows.length > 1">
              <div class="chrow node" :class="{ dragging: dragNum === node.num, dropbefore: dropTarget === node.num }"
                   :draggable="canDrag" @dragstart="dragNum = node.num" @dragend="clearDrag"
                   @dragover.prevent="onDragOverNum(node.num)" @drop.prevent="onRowDrop(node.num)"
                   @click="closedNums[node.num] = !closedNums[node.num]">
                <span class="chslot">
                  <span v-if="canDrag" class="grip mono" title="Drag to reorder">&#8942;&#8942;</span>
                  <Icon v-else name="chevron" :size="12" :sw="2.2" :style="{ transform: closedNums[node.num] ? 'rotate(-90deg)' : '', transition: 'transform .12s' }" />
                </span>
                <span class="chtitle"><b class="chnum mono">{{ node.num }}</b><template v-if="node.rows.find((r) => r.title)"> {{ node.rows.find((r) => r.title)?.title }}</template></span>
                <span class="trcount mono">{{ node.rows.length }} translations</span>
              </div>
              <div v-if="!closedNums[node.num]" class="grp">
                <template v-for="c in node.rows" :key="c.id">
                  <div class="chrow tr" :class="{ open: openPages === c.id, openable: isReadable(c), dragging: dragRow?.id === c.id }"
                       :draggable="canDrag" @dragstart.stop="dragRow = c" @dragend="clearDrag"
                       @dragover.prevent="onDragOverNum(node.num)" @drop.prevent="onRowDrop(node.num)"
                       @click="selectPages(c)">
                    <span class="chslot">
                      <span v-if="canDrag" class="grip mono" title="Drag onto another label to move this translation">&#8942;&#8942;</span>
                      <span v-else class="chdot s" :style="{ background: readColor[c.read] }" :title="`${c.read} — click to change`" @click.stop="cycleRead(c)"></span>
                    </span>
                    <span class="trbadge"><span class="mono" style="color:var(--accent);font-size:9px">{{ c.lang || '?' }}</span><template v-if="c.group">{{ c.group }}</template></span>
                    <span class="chtitle"></span>
                    <span class="chright">
                      <span v-if="c.subtitles?.length" class="ccmark mono" :title="ccTitle(c)">CC {{ ccLangs(c) }}</span>
                      <span class="pgcol mono" :class="{ unsup: isUnsupported(c) }"
                            :title="isUnsupported(c) ? unsupportedNote(c) : mediaTitle(c)">{{ mediaLabel(c) }}</span>
                      <span v-if="editMode" class="chacts">
                        <button class="chact" title="Edit entry: label · language · group · source link" @click.stop="openEntryEdit(c)"><Icon name="edit" :size="12" :sw="1.9" /></button>
                        <button v-if="c.kind !== 'video'" class="chact" title="Add images to this entry" @click.stop="pickAddImagesRow(c)"><Icon name="image" :size="12" :sw="1.9" /></button>
                        <button class="chact" :title="c.dl ? 'Replace the file on this entry' : 'Attach a file — an archive of pages or a video'" @click.stop="pickAttach(c)"><Icon name="download" :size="12" :sw="2" /></button>
                        <button v-if="c.kind === 'video' && c.dl" class="chact cc mono" :class="{ on: subsRow === c.id }" title="Subtitles"
                                @click.stop="subsRow = subsRow === c.id ? null : c.id">CC</button>
                        <button v-if="c.dl" class="chact" title="Remove the file (keep the entry)" @click.stop="removeDownload(c)"><Icon name="minus" :size="12" :sw="2.4" /></button>
                        <button class="chact danger" title="Remove the entry AND its file" @click.stop="removeRow(c)"><Icon name="x" :size="12" :sw="2.4" /></button>
                      </span>
                    </span>
                  </div>
                  <SubtitleForm v-if="editMode && subsRow === c.id && t" class="entryform" :title="t" :chapter="c" />
                  <div v-if="editMode && editRow === c.id" class="entryform">
                    <EntryFields v-model:label="eLabel" v-model:lang="eLang" v-model:group="eGroup" v-model:url="eUrl"
                                 v-model:section="eSection" :section-suggest="sectionSuggest"
                                 :lang-suggest="iLangSuggest.near" :group-suggest="iGroupSuggest.near"
                       :lang-more="iLangSuggest.all" :group-more="iGroupSuggest.all"
                       :label-suggest="iLabelSuggest" />
                    <div class="irow" style="justify-content:flex-end">
                      <button class="btn ghost small" @click="editRow = null">Cancel</button>
                      <button class="btn accent small" :disabled="!eLabel.trim()" @click="saveEntryEdit">Save</button>
                    </div>
                  </div>
                </template>
              </div>
            </template>

            <!-- SINGLE entry -->
            <template v-else>
              <div class="chrow" :class="{ open: openPages === node.rows[0].id, openable: isReadable(node.rows[0]), dragging: dragNum === node.num, dropbefore: dropTarget === node.num }"
                   :draggable="canDrag"
                   @dragstart="dragNum = node.num" @dragend="clearDrag"
                   @dragover.prevent="onDragOverNum(node.num)" @drop.prevent="onRowDrop(node.num)"
                   @click="selectPages(node.rows[0])">
                <span class="chslot">
                  <span v-if="canDrag" class="grip mono" title="Drag to reorder">&#8942;&#8942;</span>
                  <span v-else class="chdot" :style="{ background: readColor[node.rows[0].read] }" :title="`${node.rows[0].read} — click to change`" @click.stop="cycleRead(node.rows[0])"></span>
                </span>
                <span class="chtitle"><b class="chnum mono">{{ node.rows[0].num }}</b><template v-if="node.rows[0].title"> {{ node.rows[0].title }}</template></span>
                <span class="chright">
                  <span v-if="node.rows[0].lang || node.rows[0].group" class="trbadge"><span class="mono" style="color:var(--accent);font-size:9px">{{ node.rows[0].lang || '?' }}</span><template v-if="node.rows[0].group">{{ node.rows[0].group }}</template></span>
                  <span v-if="node.rows[0].subtitles?.length" class="ccmark mono" :title="ccTitle(node.rows[0])">CC {{ ccLangs(node.rows[0]) }}</span>
                  <span class="pgcol mono" :class="{ unsup: isUnsupported(node.rows[0]) }"
                    :title="isUnsupported(node.rows[0]) ? unsupportedNote(node.rows[0]) : mediaTitle(node.rows[0])">{{ mediaLabel(node.rows[0]) }}</span>
                  <span v-if="editMode" class="chacts">
                    <button class="chact" title="Edit entry: label · language · group · source link" @click.stop="openEntryEdit(node.rows[0])"><Icon name="edit" :size="12" :sw="1.9" /></button>
                    <button v-if="node.rows[0].kind !== 'video'" class="chact" title="Add images to this entry" @click.stop="pickAddImagesRow(node.rows[0])"><Icon name="image" :size="12" :sw="1.9" /></button>
                    <button class="chact" :title="node.rows[0].dl ? 'Replace the file on this entry' : 'Attach a file — an archive of pages or a video'" @click.stop="pickAttach(node.rows[0])"><Icon name="download" :size="12" :sw="2" /></button>
                    <button v-if="node.rows[0].kind === 'video' && node.rows[0].dl" class="chact cc mono" :class="{ on: subsRow === node.rows[0].id }"
                            title="Subtitles" @click.stop="subsRow = subsRow === node.rows[0].id ? null : node.rows[0].id">CC</button>
                    <button v-if="node.rows[0].dl" class="chact" title="Remove the file (keep the entry)" @click.stop="removeDownload(node.rows[0])"><Icon name="minus" :size="12" :sw="2.4" /></button>
                    <button class="chact danger" title="Remove the entry AND its file" @click.stop="removeRow(node.rows[0])"><Icon name="x" :size="12" :sw="2.4" /></button>
                  </span>
                </span>
              </div>
              <SubtitleForm v-if="editMode && subsRow === node.rows[0].id && t" class="entryform" :title="t" :chapter="node.rows[0]" />
              <div v-if="editMode && editRow === node.rows[0].id" class="entryform">
                <EntryFields v-model:label="eLabel" v-model:lang="eLang" v-model:group="eGroup" v-model:url="eUrl"
                                 v-model:section="eSection" :section-suggest="sectionSuggest"
                             :lang-suggest="iLangSuggest.near" :group-suggest="iGroupSuggest.near"
                       :lang-more="iLangSuggest.all" :group-more="iGroupSuggest.all"
                       :label-suggest="iLabelSuggest" />
                <div class="irow" style="justify-content:flex-end">
                  <button class="btn ghost small" @click="editRow = null">Cancel</button>
                  <button class="btn accent small" :disabled="!eLabel.trim()" @click="saveEntryEdit">Save</button>
                </div>
              </div>
            </template>
          </template>
          <!-- a visible landing strip for "move to the end" -->
          <div v-if="dragNum" class="dropend" :class="{ hot: dropTarget === '#end' }"
               @dragover.prevent="dropTarget = '#end'" @drop.prevent="dropAtEnd">
            move to the end
          </div>
        </div>
        <div v-else class="emptychapters">
          No entries yet — capture or download them from the source in the browser,
          or <a class="emptyact" @click="startContentsEdit(); importOpen = true">add them by hand</a> (rows, archives, loose images).
        </div>
      </div>

    </div>
    </div>
  </div>
</template>

<style scoped>
.head { height: 44px; flex: none; border-bottom: 1px solid var(--line); display: flex; flex-wrap: nowrap; min-width: 0; align-items: center; gap: 10px; padding: 0 16px 0 24px; }
.crumb { font: 500 13px/1 system-ui; color: var(--tx3); cursor: pointer; flex: none; }
.crumb:hover { color: var(--accent); }
.csep { color: var(--tx3); flex: none; }
.cnow { font: 600 13px/1 system-ui; color: var(--tx); min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.editing { display: inline-flex; align-items: center; gap: 8px; font: 600 13px/1 system-ui; color: var(--warn); flex: none; }
.dirtymark { font: 500 10.5px/1 ui-monospace, monospace; color: var(--warn); flex: none; }
/* One screen: a head that always fits, a row under it that takes what is left,
   and scrolling only where content genuinely runs long — the entry list and the
   pages. Opening the head is what a long record gets instead of a scrollbar. */
.viewscroll { display: flex; flex-direction: column; overflow: hidden; }
/* The cap is ONE number for both states, and the open one is never the smaller
   of the two: `62%` of a short window is less than the collapsed slab, so on a
   small screen opening the head used to make it shrink. Both states shrink the
   same way when the row below claims its minimum, so the two never disagree
   about who gives way. */
.band { position: relative; display: flex; gap: 28px; padding: 26px 30px 24px; align-items: flex-start; flex: 0 1 auto; min-height: 0; max-height: var(--head-cap, 336px); overflow: hidden; }
.band.open { max-height: max(var(--head-cap, 336px), 62%); overflow-y: auto; }
/* editing is the whole page: the contents and the pane step aside for it */
.band.edit { max-height: none; flex: 1 1 auto; overflow-y: auto; }
.band.clipped::after {
  content: ''; position: absolute; left: 0; right: 0; bottom: 0; height: 56px; pointer-events: none;
  background: linear-gradient(to bottom, transparent, var(--bg));
}
.headmore { position: absolute; right: 26px; bottom: 10px; z-index: 2; }
.coverwrap { flex: none; width: 196px; }
.striplbl { display: flex; align-items: center; gap: 6px; margin-top: 12px; font: 700 9px/1 ui-monospace, monospace; letter-spacing: .12em; color: var(--tx3); }
.striplbl .cnt { color: var(--tx2); letter-spacing: 0; }
.strip { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
.ctile { position: relative; width: 44px; height: 62px; flex: none; border-radius: 6px; border: 1px solid var(--line); background: #181a1f center/cover no-repeat; cursor: grab; }
.ctile.first { border-color: var(--accent); }
.ctile.drop { outline: 2px solid var(--accent); outline-offset: -2px; }
.ctile .no { position: absolute; left: 3px; top: 3px; font: 700 8.5px/1 ui-monospace, monospace; color: #fff; background: rgba(10,10,14,.62); border-radius: 6px; padding: 2px 4px; }
.ctile .kill { position: absolute; right: 2px; bottom: 2px; width: 16px; height: 16px; border: none; border-radius: 6px; background: rgba(10,10,14,.62); color: #e6e8ee; cursor: pointer; display: none; align-items: center; justify-content: center; }
.ctile:hover .kill { display: flex; }
.ctile .kill:disabled { display: none; }
.cadd { width: 44px; height: 62px; flex: none; border-radius: 6px; border: 1px dashed var(--line); background: transparent; color: var(--tx3); cursor: pointer; display: flex; align-items: center; justify-content: center; }
.cadd:hover, .cadd.drop { border-color: var(--accent); color: var(--accent); }
.cover { position: relative; width: 196px; height: 284px; border-radius: 8px; overflow: hidden; box-shadow: 0 10px 28px rgba(0,0,0,.45); border: 1px solid var(--line); display: flex; flex-direction: column; justify-content: flex-end; padding: 16px; }
.ctitle { font: 600 26px/1.02 Georgia, serif; letter-spacing: -.5px; color: #f2ede6; text-shadow: 0 2px 10px rgba(0,0,0,.5); }
.cstory { margin-top: 6px; font-size: 10px; letter-spacing: .14em; color: rgba(242,237,230,.6); }
.favbtn { position: absolute; top: 8px; right: 8px; width: 32px; height: 32px; border: none; border-radius: 8px; background: rgba(10,10,14,.55); backdrop-filter: blur(6px); cursor: pointer; display: flex; align-items: center; justify-content: center; }
.covacts { position: absolute; bottom: 8px; right: 8px; display: flex; gap: 6px; opacity: 0; transition: opacity .12s; }
.cover:hover .covacts { opacity: 1; }
.covbtn { width: 28px; height: 28px; border: none; border-radius: 7px; background: rgba(10,10,14,.55); backdrop-filter: blur(6px); color: #cfd3dc; cursor: pointer; display: flex; align-items: center; justify-content: center; }
.covbtn:hover { color: #fff; background: rgba(10,10,14,.75); }
.emptyact { color: var(--accent); cursor: pointer; text-decoration: underline; }

.info { flex: 1; min-width: 0; }
.badges { display: flex; align-items: center; gap: 8px; margin-bottom: 12px; flex-wrap: wrap; }
.typebadge { display: inline-flex; align-items: center; height: 22px; padding: 0 8px; font: 600 10px/1 ui-monospace, monospace; letter-spacing: .12em; color: var(--accent); border: 1px solid var(--accent); border-radius: 5px; text-transform: uppercase; }
.statusbadge { display: inline-flex; align-items: center; gap: 6px; height: 22px; padding: 0 9px; font: 500 11px/1 system-ui; color: var(--tx2); border: 1px solid var(--line); border-radius: 5px; text-transform: capitalize; }
.yearbadge { display: inline-flex; align-items: center; height: 22px; padding: 0 9px; font: 500 11px/1 ui-monospace, monospace; color: var(--tx3); border: 1px solid var(--line); border-radius: 5px; }
.sdot { width: 6px; height: 6px; border-radius: 50%; display: inline-block; }
.title { margin: 0; font: 600 30px/1.08 system-ui; letter-spacing: -.6px; color: var(--tx); }
.alt { margin-top: 6px; font: 400 13px/1.4 system-ui; color: var(--tx3); }

.flagtag { font: 700 10px/1 ui-monospace, monospace; letter-spacing: .05em; border: 1px solid; padding: 4px 8px; border-radius: 5px; }
.authorlink { display: inline-flex; align-items: center; gap: 7px; cursor: pointer; border-radius: 6px; padding: 2px 6px 2px 2px; }
.authorlink:hover { background: var(--panel2); }
.authorlink .pname { font-weight: 500; color: var(--tx); }
.authorlink:hover .pname { color: var(--accent); }
.avatar { width: 22px; height: 22px; border-radius: 50%; background: linear-gradient(135deg, #4a4f5e, #2a2d38); display: inline-flex; align-items: center; justify-content: center; font: 600 9px/1 system-ui; color: #cfd3dc; }
.ratestar { cursor: pointer; display: flex; }
.ratestar:hover { transform: scale(1.12); }
/* One fact per row, one column of labels.
   The value's first line is a 24px box (the height of a chip), and the label is
   centred in that box — an eyebrow is 9px tall, so aligning the two at the top
   left it sitting seven pixels above what it names. The label width lives here
   rather than inline on every row, so the column cannot drift apart. */
.metarow { margin-top: 14px; display: flex; gap: 10px; align-items: flex-start; }
/* A label names its row and must never wrap to do it — 56px cut "TEST DATE"
   in half while the row beside it was mostly empty. Wide enough for the labels
   a registry actually produces, and a longer one pushes only its own value. */
.metarow > .eyebrow { min-width: 84px; flex: none; line-height: 24px; white-space: nowrap; }
.metarow .wrap { min-height: 24px; }
.plainval { font: 500 12.5px/24px system-ui; color: var(--tx); }
.rateval { font: 500 12px/24px system-ui; color: var(--tx3); margin-left: 4px; }
.plainval.num { font-family: ui-monospace, monospace; font-variant-numeric: tabular-nums; }
.plainval.link { cursor: pointer; }
.plainval.link:hover { color: var(--accent); }
.plainval.multi { margin: 0; max-width: 78ch; color: var(--tx2); font-size: 13px; line-height: 1.65; }
.metarow .wrap { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.genre { display: inline-flex; align-items: center; gap: 6px; font: 500 12px/1 system-ui; color: var(--tx); background: var(--panel2); border: 1px solid var(--line); padding: 5px 10px; border-radius: 6px; }
.tag { display: inline-flex; align-items: center; gap: 5px; font: 400 11px/1 system-ui; color: var(--tx2); padding: 4px 8px; border-radius: 5px; border: 1px dashed var(--line); }
.link { cursor: pointer; }
.genre.link:hover { border-color: var(--accent); color: var(--accent); }
.tag.link:hover { border-color: var(--accent); color: var(--accent); }
.desc { margin: 18px 0 0; max-width: 760px; font: 400 13.5px/1.65 system-ui; color: var(--tx2); }
.srcchip { display: inline-flex; align-items: center; gap: 7px; font: 500 12px/1 system-ui; color: var(--tx); background: var(--panel2); border: 1px solid var(--line); padding: 5px 9px 5px 5px; border-radius: 6px; cursor: pointer; }
.srcn { font-size: 11px; color: var(--tx3); }
.srcinit { width: 20px; height: 20px; border-radius: 5px; display: inline-flex; align-items: center; justify-content: center; font: 600 9px/1 system-ui; color: #fff; background: var(--panel); border: 1px solid var(--line); overflow: hidden; }
.favimg { width: 14px; height: 14px; object-fit: contain; }

.lower { border-top: 1px solid var(--line); padding: 22px 26px 24px; display: flex; gap: 20px; align-items: flex-start; flex: 1 1 0; min-height: 240px; overflow: hidden; }
/* The split is a PROPORTION of the window, never the content: a basis of `auto`
   measured what was in the column, so every chapter with a different page count
   moved the boundary. A third of the row is right at every size — 560px of
   entry list is generous beside a wide pane and absurd beside a narrow one —
   and the clamp keeps it readable at the bottom and sane at the top. */
.chapters { flex: 0 1 clamp(300px, 32%, 560px); min-width: 0; align-self: stretch; display: flex; flex-direction: column; min-height: 0; }
.chapters.wide { flex: 1 1 auto; }
.vseg .opt { width: 30px; padding: 0; }
/* cards: the entries as pictures — a column of them beside the pane, or a wall */
/* Rows are as tall as their cards: a card clips its picture, so its smallest
   size is nothing, and auto rows in a column of fixed height shrank to fit every
   card into it — forty-seven of them became five-pixel slivers. */
.cards { margin-top: 14px; flex: 1 1 auto; min-height: 0; overflow-y: auto; display: grid; grid-template-columns: repeat(var(--cols, 1), minmax(0, 1fr)); grid-auto-rows: max-content; gap: 10px; align-content: start; padding: 2px; }
.cards.wall { gap: 16px 14px; }
.cards .chsec { grid-column: 1 / -1; padding: 6px 0 0; }
.pagewall .chsec { padding: 8px 0 0; }
/* a language heads its block of cards or pages: louder than the sections inside it */
.cards .langsec, .pagewall .langsec { font-size: 12px; color: var(--accent); padding-top: 18px; }
.cards .langsec:first-child, .pagewall .langsec:first-child { padding-top: 2px; }
.langsec .n { color: var(--tx3); font-weight: 500; letter-spacing: .04em; }
/* pages: every page of every entry, under the entry it belongs to */
.pagewall { margin-top: 14px; flex: 1 1 auto; min-height: 0; overflow-y: auto; display: flex; flex-direction: column; gap: 4px; padding: 2px; }
/* an entry is drawn only near the view: a title can hold thousands of pages */
.pwentry { content-visibility: auto; contain-intrinsic-size: auto 420px; display: flex; flex-direction: column; gap: 8px; padding-bottom: 10px; }
.pwhead { display: flex; align-items: center; gap: 8px; min-width: 0; padding: 8px 2px 0; }
.pwhead .chtitle { flex: 0 1 auto; }
.pwhead .pgcol { width: auto; }
.pwgrid { display: grid; grid-template-columns: repeat(var(--cols, 8), minmax(0, 1fr)); gap: 8px; }
.pwtile { position: relative; aspect-ratio: 2 / 3; border-radius: 6px; overflow: hidden; border: 1px solid var(--line); background: var(--panel2); cursor: pointer; }
.pwtile:hover { outline: 2px solid var(--accent); outline-offset: 1px; }
.pwtile img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: contain; }
.pwtile .n { position: absolute; left: 4px; bottom: 4px; font-size: 9px; font-weight: 600; color: #f2ede6; background: rgba(9, 10, 13, .7); padding: 2px 4px; border-radius: 3px; }
.pwep { grid-column: span 2; border: 1px solid var(--line); border-radius: 6px; overflow: hidden; cursor: pointer; }
.pwep:hover { outline: 2px solid var(--accent); outline-offset: 1px; }
.pwnone { border: 1px dashed var(--line); border-radius: 6px; padding: 12px; font-size: 11px; color: var(--tx3); }
.colseg { align-items: center; }
.colseg .k { font-size: 9px; letter-spacing: .08em; color: var(--tx3); padding: 0 6px 0 7px; }
.colseg .opt { min-width: 24px; padding: 0 7px; }
/* the entries are a column of their own beside what is open */
.pagespane + .chapters { border-left: 1px solid var(--line); padding-left: 20px; }
.card { min-width: 0; display: flex; flex-direction: column; border: 1px solid var(--line); border-radius: 10px; background: var(--panel); overflow: hidden; cursor: pointer; }
.card:hover { border-color: color-mix(in srgb, var(--accent) 60%, var(--line)); }
.card.open { border-color: var(--accent); box-shadow: 0 0 0 1px var(--accent); }
.card.off { cursor: default; }
.card.off:hover { border-color: var(--line); }
.cmeta { padding: 8px 10px 10px; display: flex; flex-direction: column; gap: 7px; min-width: 0; }
.ct1 { display: flex; align-items: baseline; min-width: 0; font: 500 13px/1.3 system-ui; color: var(--tx); white-space: nowrap; }
.ct1 .chnum { flex: none; margin-right: .5em; }
.ctt { min-width: 0; overflow: hidden; text-overflow: ellipsis; }
.ct2 { display: flex; align-items: center; gap: 7px; min-width: 0; }
.ct2 .chdot { cursor: pointer; }
.ct2 .pgcol { margin-left: auto; }
.chhead { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
.chhead h2 { margin: 0; font: 600 16px/1 system-ui; color: var(--tx); }
.chlist { margin-top: 14px; display: flex; flex-direction: column; gap: 3px; flex: 1 1 auto; min-height: 0; overflow-y: auto; }
.chrow { display: flex; align-items: center; gap: 10px; padding: 9px 12px; border-radius: 8px; border: 1px solid transparent; }
.chsec { display: flex; align-items: center; gap: 10px; padding: 12px 12px 4px; font-size: 10px; font-weight: 700; letter-spacing: .12em; color: var(--tx3); text-transform: uppercase; }
.chsec::after { content: ''; flex: 1; height: 1px; background: var(--line); }
.chrow:hover { background: var(--panel2); }
.chrow.node { color: var(--tx2); cursor: pointer; }
/* ONE 14px lead slot: read dot / chevron / drag handle — the label text starts
   at the same x in every row (contents-editor-mockup v3) */
.chslot { flex: none; width: 14px; display: inline-flex; align-items: center; justify-content: center; color: var(--tx3); }
.grip { font-size: 14px; letter-spacing: -3px; color: var(--tx3); cursor: grab; user-select: none; line-height: 1; padding: 6px; margin: -6px; }
.grip:hover { color: var(--tx); }
/* the WHOLE row drags in edit mode — the grip is the affordance, not the handle */
.chrow[draggable="true"] { cursor: grab; }
.chnum { font: 600 13px/1 ui-monospace, monospace; color: var(--tx); }
/* the number and the name are two things: the template's space between them
   is whitespace Vue condenses away, so the gap is the number's own */
.chtitle .chnum { margin-right: .5em; }
.chright { margin-left: auto; display: inline-flex; align-items: center; gap: 8px; flex: none; }
.pgerror { padding: 12px 14px; font: 400 12px/1.5 system-ui; color: var(--warn); }
.chdot { flex: none; width: 10px; height: 10px; border-radius: 50%; cursor: pointer; }
.chdot.s { width: 8px; height: 8px; }
.chdot:hover { outline: 2px solid var(--accentSoft); outline-offset: 2px; }
.chtitle { flex: 1; min-width: 0; font: 500 13.5px/1.3 system-ui; color: var(--tx); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.trbadge { display: inline-flex; align-items: center; gap: 5px; font: 500 10.5px/1 system-ui; color: var(--tx2); background: var(--panel2); border: 1px solid var(--line); padding: 3px 7px; border-radius: 5px; flex: none; }
/* translations live in a guide-lined, tinted GROUP — nesting you can't miss */
.grp { margin-left: 19px; padding-left: 12px; border-left: 2px solid var(--line); display: flex; flex-direction: column; gap: 2px; }
.grp .chrow { background: color-mix(in srgb, var(--panel) 45%, transparent); }
.grp .chrow:hover { background: var(--panel2); }
.grp .chrow.open { background: var(--accentSoft); }
/* fixed right columns: pages(56px) then actions — buttons on one vertical */
.pgcol { flex: none; width: 56px; text-align: right; font-size: 10.5px; color: var(--good); }
/* the same column, saying the app cannot open this one */
.pgcol.unsup { color: var(--warn); }
.chacts { display: inline-flex; gap: 5px; flex: none; }
/* the inline entry form (LABEL · LANG · GROUP · LINK) */
.entryform { margin: 2px 0 4px 26px; padding: 11px; border: 1px solid var(--line); border-radius: 9px; background: var(--panel); display: flex; flex-direction: column; gap: 7px; }
/* the field rows render inside EntryFields (a child component) — style them
   from here via :deep so the form grammar keeps ONE CSS source */
.entryform :deep(.flabel) { flex: none; width: 46px; font: 700 8.5px/1 ui-monospace, monospace; letter-spacing: .08em; color: var(--tx3); }
.emptychapters { margin-top: 14px; padding: 24px; border: 1px dashed var(--line); border-radius: 10px; text-align: center; color: var(--tx3); font: 400 12.5px/1 system-ui; }
/* the Move-to menu (pages pane) */
.movewrap { position: relative; display: inline-flex; }
.movemenu { position: absolute; top: calc(100% + 6px); right: 0; z-index: 40; width: 250px; max-height: 300px; overflow: auto; background: var(--panel2); border: 1px solid var(--line); border-radius: 9px; box-shadow: 0 16px 40px rgba(0,0,0,.55); padding: 5px; }
.mvhead { padding: 6px 9px 3px; font: 600 10.5px/1 ui-monospace, monospace; color: var(--tx3); }
.mvrow { display: flex; align-items: center; gap: 8px; padding: 7px 9px; border-radius: 6px; cursor: pointer; font: 500 12px/1.3 system-ui; color: var(--tx2); }
.mvrow:hover { background: var(--hover); color: var(--tx); }
.mvrow.sub { padding-left: 22px; }
.mvrow.new { color: var(--accent); border-top: 1px solid var(--line); margin-top: 4px; border-radius: 0 0 6px 6px; }
.mvnum { font: 600 12px/1 ui-monospace, monospace; color: var(--tx); }
.mvpg { margin-left: auto; font-size: 9.5px; color: var(--tx3); flex: none; }
.mvform { display: flex; flex-direction: column; gap: 6px; padding: 8px; border-top: 1px solid var(--line); margin-top: 4px; }

/* the tree + edit mode + pages */
.chedit { width: 28px; height: 28px; }
.chhint { margin: 8px 0 2px; font-size: 10px; color: var(--tx3); }
.adding { font-size: 10.5px; color: var(--accent); }
.dragging { opacity: .45; }
/* the landing indicator: an accent line ABOVE the row the drag would land before */
.dropbefore { box-shadow: 0 -2px 0 var(--accent); border-top-left-radius: 0; border-top-right-radius: 0; }
.dropend { margin-top: 6px; padding: 10px; border: 1px dashed var(--line); border-radius: 8px; text-align: center; font: 600 11px/1 system-ui; color: var(--tx3); }
.dropend.hot { border-color: var(--accent); color: var(--accent); background: var(--accentSoft); }
.entryform.addform { margin: 10px 0 4px; }
.entryform.drophot { border-color: var(--accent); background: var(--accentSoft); }
.drophint { font-size: 9.5px; color: var(--tx3); }
.irow, .entryform :deep(.irow) { display: flex; align-items: center; gap: 8px; min-width: 0; }
.iin, .entryform :deep(.iin) { font: 500 12.5px/1.3 system-ui; color: var(--tx); background: var(--panel2); border: 1px solid var(--line); border-radius: 7px; padding: 8px 10px; outline: none; }
.iin:focus, .entryform :deep(.iin:focus) { border-color: var(--accent); box-shadow: 0 0 0 2px var(--accentSoft); }
.trcount { font-size: 10px; color: var(--accent); border: 1px solid color-mix(in srgb, var(--accent) 40%, var(--line)); padding: 3px 7px; border-radius: 5px; flex: none; }
.chrow.openable { cursor: pointer; }
.chrow.open { background: var(--accentSoft); border-color: color-mix(in srgb, var(--accent) 35%, var(--line)); }
.chact { width: 24px; height: 24px; border: 1px solid var(--line); border-radius: 6px; background: var(--panel); color: var(--tx2); cursor: pointer; display: inline-flex; align-items: center; justify-content: center; flex: none; }
.chact:hover { color: var(--warn); border-color: color-mix(in srgb, var(--warn) 45%, var(--line)); }
.chact.danger:hover { color: var(--adult); border-color: color-mix(in srgb, var(--adult) 45%, var(--line)); }
.chact.cc { font-size: 8.5px; font-weight: 700; }
.chact.on { color: var(--accent); border-color: var(--accent); background: var(--accentSoft); }
/* an episode's subtitles, by language — the player's CC menu switches them */
.ccmark { flex: none; font-size: 9px; font-weight: 700; letter-spacing: .04em; color: var(--accent); border: 1px solid color-mix(in srgb, var(--accent) 45%, var(--line)); border-radius: 4px; padding: 3px 5px; }

/* the pages pane: right column, its own scroll.
   The episode surface is EXACTLY the room left under the pane's head — a basis
   of zero and nothing else, so it can neither claim the head's band nor spill
   past the pane's bottom edge, where a play button and a player's own controls
   would be cut off with it. The same box for the preview and for playback. */
.panevideo { flex: 1 1 0; min-height: 0; }
.pagespane { flex: 1 1 0; min-width: 0; align-self: stretch; border: 1px solid var(--line); border-radius: 10px; background: var(--panel); overflow: hidden; display: flex; flex-direction: column; }
.pghead { display: flex; align-items: center; gap: 10px; padding: 9px 12px; border-bottom: 1px solid var(--line); flex: none; flex-wrap: wrap; }
.pglabel { flex: 0 1 auto; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.pglabel { font-size: 11px; color: var(--tx2); }
.zseg { display: inline-flex; border: 1px solid var(--line); border-radius: 6px; overflow: hidden; }
.zseg button { border: none; background: transparent; color: var(--tx3); font: 700 9.5px/1 ui-monospace, monospace; padding: 5px 8px; cursor: pointer; }
.zseg button + button { border-left: 1px solid var(--line); }
.zseg button.on { background: var(--accentSoft); color: var(--accent); }
.dangerbtn { color: var(--adult); border-color: color-mix(in srgb, var(--adult) 45%, var(--line)); padding: 5px 10px; font-size: 11.5px; }
.dangerbtn:hover { background: color-mix(in srgb, var(--adult) 12%, transparent); }
/* FLEX wrap, not grid: this Chromium mis-sizes auto grid rows under lazy
   images (tracks freeze at line-height and tiles paint over each other on
   resize/зум). Flex lines always grow with their items, and the tile's size is
   fully fixed (width + aspect-ratio) with the image ABSOLUTE inside — layout
   never depends on image loading, so overlap is impossible. */
.pgrid { padding: 12px; display: flex; flex-wrap: wrap; gap: 10px; align-items: flex-start; align-content: flex-start; overflow-y: auto; min-height: 0; user-select: none; }
.ptile { position: relative; flex: none; aspect-ratio: 2/3; border-radius: 6px; overflow: hidden; border: 1px solid var(--line); background: var(--panel2); cursor: pointer; }
.ptile:not(.selectable):hover { outline: 2px solid var(--accent); outline-offset: 1px; }
.ptile img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: contain; display: block; }
.ptile.selectable { cursor: pointer; }
.ptile.selectable:hover { outline: 2px solid var(--warn); outline-offset: 1px; }
.ptile.sel { outline: 2px solid var(--adult); outline-offset: 1px; }
.ptile.sel img { opacity: .45; }
.ptile.pdragging { opacity: .45; }
.ptile.pdrop { box-shadow: -4px 0 0 var(--accent); }
.pgend { flex: 1 1 100%; padding: 10px; border: 1px dashed var(--line); border-radius: 8px; text-align: center; font: 600 11px/1 system-ui; color: var(--tx3); }
.pgend.hot { border-color: var(--accent); color: var(--accent); background: var(--accentSoft); }
.pnum { position: absolute; bottom: 4px; right: 5px; font: 700 9px/1 ui-monospace, monospace; color: #fff; background: rgba(0,0,0,.55); padding: 2px 5px; border-radius: 4px; }
.pcheck { position: absolute; top: 5px; left: 5px; width: 18px; height: 18px; border-radius: 5px; border: 1.5px solid #fff; background: rgba(0,0,0,.45); display: inline-flex; align-items: center; justify-content: center; color: #fff; }
.pcheck.on { background: var(--adult); border-color: var(--adult); }
</style>
