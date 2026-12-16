<script setup lang="ts">
// The watch page (design/watch.md §5): the stage — the player for an episode,
// the pages for a chapter or a set — with who made it and all its buttons in one
// row under it, and what it is in one box; beside it the series as a playlist
// (one row a label, in the language being read), or its maker's other works when
// it is a work of one entry, and what comes next, by plain rules and narrowed by
// chips and the library's filters. What it opens stays in this tab: Back returns.
import { computed, onDeactivated, ref, shallowRef, watch } from 'vue'
import Avatar from '../components/Avatar.vue'
import ChipBar, { type Chip } from '../components/ChipBar.vue'
import Dropdown from '../components/Dropdown.vue'
import EmptyState from '../components/EmptyState.vue'
import FilterBlock from '../components/FilterBlock.vue'
import Icon from '../components/Icon.vue'
import PageStage from '../components/PageStage.vue'
import SideList, { type SideRow, type SideTab } from '../components/SideList.vue'
import Stars from '../components/Stars.vue'
import VideoSurface from '../components/VideoSurface.vue'
import WatchAbout from '../components/WatchAbout.vue'
import WatchFeed from '../components/WatchFeed.vue'
import { api } from '../api'
import { groupByNum, isReadable, orderedChaptersOf, translationLike, type Chapter, type Title, type WatchFeed as Feed, type WatchItem } from '../data'
import { openReader, openTitle, useShown } from '../nav'
import { cacheCards, loadTitle, setRating, setRead, store, titleById, toggleFav } from '../store'
import { autoplay, goWatch, leftAt, openValue, putLater, stepBeside, useFilters, useWatchTab, type SideKind, type WatchPlace } from '../watch'
import { capital, entryName, isPersonField, numbered, ordOf, plural, translationName, unitOf } from '../watchcards'

const tab = useWatchTab()
const at = computed(() => (tab.place.kind === 'watch' ? tab.place : null))
// What is drawn: the place, once its work is here — until then the page stands as
// it was, so a step along the list beside the stage changes the stage alone.
const drawn = shallowRef(at.value)
const gone = ref(false)
watch(at, async (place) => {
  if (!place) return
  if (titleById(place.title)) {
    drawn.value = place
    gone.value = false
    return
  }
  const here = await loadTitle(place.title)
  if (at.value !== place) return
  drawn.value = place
  gone.value = !here
}, { immediate: true })
const t = computed<Title | undefined>(() => titleById(drawn.value?.title ?? null))
const labelsOf = (x: Title | undefined) => groupByNum(orderedChaptersOf(x?.chapters, x?.chapterOrder).filter(isReadable), true)
// the work by label, each in the language (and group) being read now
const labels = computed(() => labelsOf(t.value))
const c = computed<Chapter | undefined>(() => labels.value.flatMap((l) => l.rows).find((x) => x.id === drawn.value?.entry))
const here = computed(() => labels.value.findIndex((l) => l.rows.some((x) => x.id === c.value?.id)))
const itemOf = (x: Chapter, order = 0): WatchItem => ({ entry: { ...x, titleId: t.value?.id ?? '', order } })
// the series is held in more than one translation somewhere: the choice keeps
// its place in the row on the entries that have only one
const translations = computed(() => (labels.value.some((l) => l.rows.length > 1) ? labels.value[here.value]?.rows ?? [] : []))
const one = computed(() => labels.value.length <= 1)
const name = computed(() => (c.value && t.value ? entryName(itemOf(c.value, here.value).entry, t.value) : ''))
watch([() => t.value?.title, () => c.value?.id], () => {
  if (t.value) tab.label = one.value || !c.value ? t.value.title : `${t.value.title} · ${c.value.num}`
}, { immediate: true })

// who made it: its authors — its studio, when it names none
const people = computed(() => t.value?.authors ?? [])
const maker = computed(() => {
  const [field, names] = people.value.length ? ['authors', people.value] : ['studio', t.value?.studio ?? []]
  return names.length ? { field, names } : null
})

const done = computed(() => c.value?.read === 'read')
function markDone() {
  if (t.value && c.value) void setRead(t.value, c.value.id, done.value ? 'unread' : 'read')
}
function toTranslation(id: string | number) {
  const x = translations.value.find((y) => y.id === id)
  if (x && t.value) stepBeside(tab, t.value.id, x.id)
}
const series = computed<WatchPlace>(() => ({ kind: 'series', title: t.value?.id ?? '' }))

// The column beside the stage is made for the entry the page was opened with: one
// picked from its list changes the stage, and the column stands.
const root = computed(() => drawn.value?.side ?? drawn.value)
const rt = computed(() => titleById(root.value?.title ?? null))
watch(() => root.value?.title, (id) => { if (id) void loadTitle(id) }, { immediate: true })

// It holds one of two lists, switched between: the entries of the work on the
// stage — where the page starts, when there are several — and what the maker of
// the work it was opened with made, where a work of one entry starts.
const made = shallowRef<Feed | null>(null)
const madeBeside = shallowRef<{ title: string; entry: string } | null>(null) // a long list is a stretch around an entry
const asksFor = computed(() => {
  const around = madeBeside.value ?? root.value
  const x = titleById(around?.title ?? null)
  return around && x && (x.authors.length || x.studio.length)
    ? JSON.stringify([around.title, around.entry, x.authors, x.studio]) : ''
})
watch(asksFor, async (what) => {
  if (!what) return
  const [title, entry] = JSON.parse(what)
  try {
    const got = await api.watchMaker(title, entry)
    if (asksFor.value !== what) return // the tab has gone on
    cacheCards(got.titles)
    made.value = got
  } catch { /* the stage stands without that list */ }
}, { immediate: true })
interface Side { name: string; count: string; hint: string; rows: SideRow[]; full: boolean; place: WatchPlace }
const ofSeries = computed<Side | null>(() => {
  const [title, entry] = [t.value, c.value]
  if (!title || !entry || one.value) return null
  return {
    name: title.title, hint: `${title.title} — the whole series; middle-click for a new tab`, place: { kind: 'series', title: title.id }, full: false,
    // a place among them says something only where they are numbered
    count: labels.value.every((l) => numbered(l.num)) ? `${here.value + 1} / ${labels.value.length}`
      : plural(labels.value.length, unitOf(entry.kind, title.type)),
    rows: labels.value.map((l, i) => ({ item: itemOf(translationLike(l.rows, entry)!, i), title, ord: ordOf(l.num), on: i === here.value })),
  }
})
const ofMaker = computed<Side | null>(() => {
  const [of, entry] = [made.value?.of, c.value]
  if (!of || !made.value || !entry) return null
  return {
    name: of.value, hint: `${of.value} — their page; middle-click for a new tab`, full: true,
    place: { kind: 'value', field: of.field, value: of.value, chip: '' }, count: plural(made.value.entries ?? 0, 'entry', 'entries'),
    rows: made.value.items.filter((i) => store.cards[i.entry.titleId]).map((item) => ({ item, title: store.cards[item.entry.titleId], ord: '',
      // a label listed by one of its translations is the one on the stage in any of them
      on: item.entry.titleId === t.value?.id && (item.entry.id === entry.id || (!!entry.num && item.entry.num === entry.num)) })),
  }
})
const picked = ref<SideKind | ''>((at.value && leftAt(at.value).page.list) ?? '')
const kind = computed<SideKind>({
  get: () => {
    const first = picked.value || (labelsOf(rt.value).length > 1 ? 'series' : 'maker')
    return (first === 'series' ? ofSeries.value : ofMaker.value) ? first : first === 'series' ? 'maker' : 'series'
  },
  set: (v) => {
    picked.value = v
    leftAt(tab.place).page.list = v // Back finds it so
  },
})
const side = computed(() => (kind.value === 'series' ? ofSeries.value : ofMaker.value))
// gone past the end of the stretch it holds: the next one, around the entry open
watch([() => kind.value === 'maker' && ofMaker.value, () => c.value?.id], () => {
  const rows = kind.value === 'maker' ? ofMaker.value?.rows : undefined
  if (!rows || !t.value || !c.value || (made.value?.entries ?? 0) <= rows.length) return
  const i = rows.findIndex((r) => r.on)
  if ((i < 0 || i === rows.length - 1) && madeBeside.value?.entry !== c.value.id) madeBeside.value = { title: t.value.id, entry: c.value.id }
})
const sideTabs = computed<SideTab[]>(() => [
  { v: 'series', label: capital(`${unitOf(c.value?.kind ?? '', t.value?.type)}s`), none: ofSeries.value ? '' : 'This work has only one' },
  { v: 'maker', label: made.value?.of?.field === 'studio' ? 'Studio' : 'Author',
    none: ofMaker.value ? '' : !asksFor.value ? 'It names no author and no studio' : made.value ? 'The vault holds nothing else of theirs' : 'Not read yet' },
])

// played through: the next of Later, or of the list beside it.
// Later is read after a wait: what it goes on from is the one that ended, and
// a tab moved on meanwhile (another entry picked, Back) is left where it went.
async function ended() {
  if (!autoplay.value || !t.value || !c.value || drawn.value !== at.value) return // another is on its way to the stage
  if (at.value?.list === 'later') {
    const place = tab.place
    const [titleId, entryId] = [t.value.id, c.value.id]
    try {
      const later = (await api.watchLater()).items
      if (tab.place !== place) return
      const i = later.findIndex((x) => x.entry.titleId === titleId && x.entry.id === entryId)
      const next = later[i + 1]
      if (next && i >= 0) goWatch({ kind: 'watch', title: next.entry.titleId, entry: next.entry.id, list: 'later' }, false, tab)
      if (i >= 0) return
    } catch { return /* Later could not be read: the episode just ends */ }
    // picked from the list beside it, this one is not in Later: the list goes on
  }
  const list = side.value?.rows ?? []
  const i = list.findIndex((r) => r.on)
  // an author's works come of every kind: an episode goes on to an episode
  const next = i < 0 ? undefined : list.slice(i + 1).find((r) => (r.item.entry.kind === 'video') === (c.value!.kind === 'video'))?.item.entry
  if (next) stepBeside(tab, next.titleId, next.id)
}

// The player plays only while its tab is in front: put away, it goes — keeping
// where it was — and comes back paused, with no keys of a hidden one.
const { shown } = useShown()
const fresh = ref(shown.value)
onDeactivated(() => { fresh.value = false })
// another entry on the stage: the page stays as it was, its stage brought into
// sight if it was scrolled away
const stage = ref<HTMLElement | null>(null)
watch(() => c.value && `${t.value?.id}/${c.value.id}`, (id, was) => {
  if (!id || !was) return
  fresh.value = true
  const box = stage.value
  const top = box?.closest('.wscroll')?.getBoundingClientRect().top ?? 0
  if (box && box.getBoundingClientRect().bottom < top + 120) box.scrollIntoView({ block: 'start', behavior: 'smooth' })
})

// what comes next: by plain rules, narrowed by a chip and the library's filters —
// the tab's, so they hold from one entry to the next
const chip = computed({ get: () => tab.beside.chip, set: (v: string) => { tab.beside.chip = v } })
const valueChip = (field: string, value: string): Chip =>
  ({ v: `v:${field}:${value}`, label: field === 'authors' ? `From ${value}` : value })
const chips = computed<Chip[]>(() => {
  const own = [...(rt.value?.authors ?? []).slice(0, 1).map((p) => valueChip('authors', p)),
               ...(rt.value?.tags ?? []).slice(0, 2).map((v) => valueChip('tags', v))]
  // a value picked beside another work stays in the line, to be seen and let go
  const [, field, value] = /^v:([^:]*):(.*)$/s.exec(chip.value) ?? []
  const kept = field && !own.some((x) => x.v === chip.value) ? [valueChip(field, value)] : []
  return [{ v: '', label: 'All' }, ...kept, ...own, { v: 'unseen', label: 'Not seen' }]
})
const sel = computed(() => tab.beside.sel)
const filters = useFilters(sel)
const narrowed = computed(() => !!chip.value || !!filters.count.value)
// works of this one's type alone, until let go — or while the filters ask for a
// type themselves, which says more than the work open does
const typePicked = computed(() => !!sel.value.include.type?.length)
const sameType = computed(() => tab.beside.sameType && !!rt.value?.type && !typePicked.value)
const asked = computed(() => JSON.stringify([root.value?.title, root.value?.entry, chip.value, sameType.value, filters.query.value]))
</script>

<template>
  <EmptyState v-if="gone" title="This work is not in the vault any more" />
  <EmptyState v-else-if="t && !c" title="This entry is not here any more">
    <template #actions><button class="btn" @click="goWatch(series, false, tab)" @mousedown.middle.prevent="goWatch(series, true)">Its series</button></template>
  </EmptyState>
  <div v-else-if="!t || !c" class="wpage hint opening">Opening…</div>
  <div v-else class="watch">
    <div class="stagecol">
      <div ref="stage" class="box" :class="c.kind === 'video' ? 'video' : 'pages'">
        <VideoSurface v-if="c.kind === 'video' && shown" :key="t.id" :title="t" :chapter="c" :autoplay="fresh" @ended="ended" />
        <PageStage v-else-if="c.kind !== 'video'" :key="t.id" :title="t" :chapter="c" @ended="ended" />
      </div>
    </div>

    <div class="infocol">
      <h1 class="h1 wtitle" :title="name">{{ name }}</h1>
      <!-- who made it, and every button of the page, in one row: the names give way, the buttons do not -->
      <div class="byline">
        <div class="maker">
          <template v-if="maker">
            <span class="face" :title="maker.names[0]" @click="openValue(maker.field, maker.names[0])"
                  @mousedown.middle.prevent="openValue(maker.field, maker.names[0], true)">
              <Avatar :name="maker.names[0]" :size="40" :square="!isPersonField(maker.field)" /></span>
            <span class="names" :title="maker.names.join(', ')"><template v-for="(who, i) in maker.names" :key="who">{{ i ? ', ' : '' }}<span
              class="lk" @click="openValue(maker.field, who)" @mousedown.middle.prevent="openValue(maker.field, who, true)">{{ who }}</span></template></span>
          </template>
        </div>
        <div class="acts">
          <Stars boxed :value="t.rating" :size="14" interactive title="Your rating of the work" @set="(v) => setRating(t!, v)" />
          <button class="btn" :class="{ on: done }" :aria-pressed="done" :title="done ? 'Take the mark off' : c.kind === 'video' ? 'Mark watched' : 'Mark read'"
                  @click="markDone">
            <Icon name="check" :size="14" />
            <!-- both words keep their room: the row stays as it is when the mark changes -->
            <span class="lbl swap"><span :class="{ off: done }">{{ c.kind === 'video' ? 'Mark watched' : 'Mark read' }}</span>
              <span :class="{ off: !done }">{{ c.kind === 'video' ? 'Watched' : 'Read' }}</span></span>
          </button>
          <button class="btn" :aria-pressed="t.fav" :title="t.fav ? 'Unfavourite' : 'Favourite this work'" @click="toggleFav(t)">
            <Icon name="star" :size="14" :fill="t.fav ? 'var(--fav)' : 'none'" /><span class="lbl">Favourite</span></button>
          <button class="btn" title="Put by in Later" @click="putLater(t.id, c.id)"><Icon name="later" :size="14" /><span class="lbl">Later</span></button>
          <button v-if="c.kind !== 'video'" class="btn" title="Open in the reader" @click="openReader(t.id, c.id, c.position)">
            <Icon name="pages" :size="14" /><span class="lbl">Reader</span></button>
          <button class="btn" title="Open the title in the library" @click="openTitle(t.id)">
            <Icon name="library" :size="14" /><span class="lbl">Library</span></button>
          <Dropdown v-if="translations.length" class="tongue" choice end title="The translation on the stage" :model-value="c.id"
                    :options="translations.map((x) => ({ v: x.id, l: translationName(x) }))" @update:model-value="toTranslation" />
        </div>
      </div>
      <WatchAbout :title="t" :chapter="c" :maker="maker?.field ?? ''" class="below" />
    </div>

    <div class="sidecol">
      <SideList v-if="side" v-model:folded="tab.beside.folded" v-model:kind="kind" :tabs="sideTabs" :name="side.name" :count="side.count"
                :hint="side.hint" :rows="side.rows" :full="side.full" @open="(bg) => goWatch(side!.place, bg, tab)" />
      <ChipBar v-model="chip" :chips="chips" lean>
        <template #end>
          <button v-if="rt?.type" class="btn" :class="{ on: sameType }" :aria-pressed="sameType" :disabled="typePicked"
                  :title="typePicked ? 'The filters ask for a type' : sameType ? `Only works of the type “${rt?.type}” — click to show every type`
                    : `Every type — click to show only “${rt.type}”`"
                  @click="tab.beside.sameType = !tab.beside.sameType">Type: {{ rt.type }}</button>
          <button class="iconbtn" :class="{ on: filters.open.value || !!filters.count.value }"
                  :title="filters.count.value ? `Filters: ${filters.count.value}` : 'Filters'" @click="filters.toggle">
            <Icon name="filter" :size="14" /></button>
        </template>
      </ChipBar>
      <WatchFeed :load="(cur) => api.watchRelated(root!.title, root!.entry, chip, sameType, cur, filters.query.value)" :what="asked" layout="side"
                 :empty-title="narrowed ? 'Nothing matches' : 'Nothing else'">
        <template #empty>{{ narrowed ? 'Nothing else holds what the chip and the filters ask' : 'The vault holds nothing else'
          }}{{ sameType ? ` of the type “${rt?.type}”.` : '.' }}</template>
        <template v-if="sameType" #actions><button class="btn" @click="tab.beside.sameType = false">Show every type</button></template>
      </WatchFeed>
    </div>
    <FilterBlock v-if="filters.open.value" :sel="sel" :facets="filters.facets.value" @close="filters.open.value = false" />
  </div>
</template>

<style scoped>
.opening { padding-top: var(--sp-6); }
/* the stage and what it is, four fifths; the series and what comes next, the fifth beside */
.watch { display: grid; grid-template-columns: minmax(0, 4fr) minmax(340px, 1fr); grid-template-rows: auto 1fr;
  grid-template-areas: 'stage side' 'info side'; column-gap: var(--sp-6); padding: var(--sp-1) var(--edge) var(--sp-7);
  align-items: start; }
.stagecol { grid-area: stage; min-width: 0; }
.infocol { grid-area: info; min-width: 0; }
.sidecol { grid-area: side; min-width: 0; display: flex; flex-direction: column; gap: var(--sp-4); }
@container (max-width: 1000px) {
  .watch { grid-template-columns: minmax(0, 1fr); grid-template-rows: auto auto auto; grid-template-areas: 'stage' 'info' 'side'; }
  .sidecol { margin-top: var(--sp-6); }
}
/* the stage never runs taller than the window: the name under it and its buttons stay in sight */
.box { position: relative; display: flex; overflow: hidden; border-radius: var(--r-box); background: var(--letterbox); }
.box.video { aspect-ratio: 16 / 9; max-height: calc(100vh - 210px); margin: 0 auto; }
.box.pages { height: calc(100vh - 210px); }
.box > * { flex: 1; min-width: 0; }
.wtitle { margin-top: var(--sp-4); line-height: 1.3; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
/* the words of the buttons go all at once, where the row would not hold them; the
   choice's list hangs over what is under the row */
.byline { position: relative; z-index: 2; container-type: inline-size; display: flex; align-items: center; gap: var(--sp-5);
  min-height: var(--h-chrome); margin-top: var(--sp-3); }
.maker { display: flex; align-items: center; gap: var(--sp-4); flex: 1 1 0; min-width: 0; }
.face { flex: none; display: flex; cursor: pointer; }
.names { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font: 600 var(--fs-body)/1.35 var(--sans); color: var(--tx); }
.names .lk { cursor: pointer; }
.names .lk:hover { color: var(--accent); }
.acts { flex: none; display: flex; align-items: center; gap: var(--sp-3); }
.swap { display: inline-grid; justify-items: center; }
.swap > * { grid-area: 1 / 1; }
.swap > .off { visibility: hidden; }
.tongue { width: 168px; }
@container (max-width: 900px) { .acts .lbl { display: none; } }
.below { margin-top: var(--sp-4); }
</style>
