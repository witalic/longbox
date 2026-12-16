<script setup lang="ts">
// The watch page (design/watch.md §5): the stage — the player for an episode,
// the pages for a chapter or a set — with what it is under it, and beside it
// the series as a playlist (one row a label, in the language being read) and
// what comes next, by plain rules and narrowed by chips and the library's
// filters. Episodes and chapters it opens stay in this tab: Back returns.
import { computed, nextTick, onDeactivated, ref, watch } from 'vue'
import Avatar from '../components/Avatar.vue'
import ChipBar, { type Chip } from '../components/ChipBar.vue'
import ClipTile from '../components/ClipTile.vue'
import EmptyState from '../components/EmptyState.vue'
import FilterBlock from '../components/FilterBlock.vue'
import Icon from '../components/Icon.vue'
import MenuButton from '../components/MenuButton.vue'
import PageStage from '../components/PageStage.vue'
import Stars from '../components/Stars.vue'
import VideoSurface from '../components/VideoSurface.vue'
import WatchFeed from '../components/WatchFeed.vue'
import { api } from '../api'
import { ago, groupByNum, isReadable, orderedChaptersOf, translationLike, type Chapter, type Title, type WatchItem } from '../data'
import { openReader, openTitle, useShown } from '../nav'
import { loadTitle, setRating, setRead, titleById, toggleFav } from '../store'
import { autoplay, goWatch, openValue, putLater, useFilters, useWatchTab, type WatchPlace } from '../watch'
import { entryLength, entryName, entryNumber, entryWhen, kindLabel } from '../watchcards'

const tab = useWatchTab()
const at = computed(() => (tab.place.kind === 'watch' ? tab.place : null))
const t = computed<Title | undefined>(() => titleById(at.value?.title ?? null))
const gone = ref(false)
watch(() => at.value?.title, async (id) => {
  if (id) gone.value = !(await loadTitle(id))
}, { immediate: true })

const entries = computed(() => orderedChaptersOf(t.value?.chapters, t.value?.chapterOrder).filter(isReadable))
const c = computed<Chapter | undefined>(() => entries.value.find((x) => x.id === at.value?.entry))
// the series by label, each in the language (and group) being read now
const labels = computed(() => groupByNum(entries.value, true))
const here = computed(() => labels.value.findIndex((l) => l.rows.some((x) => x.id === c.value?.id)))
const rows = computed(() => labels.value.map((l, i) => ({ num: l.num, pick: translationLike(l.rows, c.value)!, i })))
const itemOf = (x: Chapter, order = 0): WatchItem => ({ entry: { ...x, titleId: t.value?.id ?? '', order } })
const translations = computed(() => labels.value[here.value]?.rows ?? [])
const one = computed(() => labels.value.length <= 1)
const name = computed(() => (c.value && t.value ? entryName(itemOf(c.value, here.value).entry, t.value) : ''))
watch([() => t.value?.title, () => c.value?.id], () => {
  if (t.value) tab.label = one.value || !c.value ? t.value.title : `${t.value.title} · ${c.value.num}`
}, { immediate: true })

const people = computed(() => t.value?.authors ?? [])
// where it was left, or when it was watched or begun — not when it came, said beside
const seenLine = computed(() => (c.value && (c.value.seen || c.value.read !== 'unread') ? entryWhen(itemOf(c.value).entry, t.value) : ''))
const values = computed(() => [...(t.value?.genres ?? []).map((v) => ['genres', v]),
                               ...(t.value?.tags ?? []).map((v) => ['tags', v])] as [string, string][])

function markDone() {
  if (t.value && c.value) void setRead(t.value, c.value.id, c.value.read === 'read' ? 'unread' : 'read')
}
// another entry of this work, played from here: the same list goes on with it
const step = (x: Chapter) => goWatch({ kind: 'watch', title: t.value!.id, entry: x.id, ...(at.value?.list ? { list: at.value.list } : {}) },
  false, tab)
// played through: the next of Later, or of the series in the same language.
// Later is read after a wait: what it goes on from is the one that ended, and
// a tab moved on meanwhile (another entry picked, Back) is left where it went.
async function ended() {
  if (!autoplay.value || !t.value || !c.value) return
  if (at.value?.list === 'later') {
    const place = tab.place
    const [titleId, entryId] = [t.value.id, c.value.id]
    try {
      const later = (await api.watchLater()).items
      if (tab.place !== place) return
      const i = later.findIndex((x) => x.entry.titleId === titleId && x.entry.id === entryId)
      const next = later[i + 1]
      if (i >= 0 && next) goWatch({ kind: 'watch', title: next.entry.titleId, entry: next.entry.id, list: 'later' }, false, tab)
    } catch { /* Later could not be read: the episode just ends */ }
    return
  }
  const next = rows.value[here.value + 1]
  if (next) step(next.pick)
}
const series = computed<WatchPlace>(() => ({ kind: 'series', title: t.value?.id ?? '' }))

// The player plays only while its tab is in front: put away, it goes — keeping
// where it was — and comes back paused, with no keys of a hidden one.
const { shown } = useShown()
const fresh = ref(true)
onDeactivated(() => { fresh.value = false })
// another entry of the work: the page stays as it was, its stage brought into
// sight if it was scrolled away
const stage = ref<HTMLElement | null>(null)
watch(() => c.value?.id, (id, was) => {
  if (!id || !was) return
  fresh.value = true
  const box = stage.value
  const top = box?.closest('.wscroll')?.getBoundingClientRect().top ?? 0
  if (box && box.getBoundingClientRect().bottom < top + 120) box.scrollIntoView({ block: 'start', behavior: 'smooth' })
})

// the series, as a playlist: the entry open marked, and kept in sight — the
// list moves only when it is out of it
const folded = ref(false)
const listEl = ref<HTMLElement | null>(null)
watch([() => c.value?.id, listEl], async () => {
  await nextTick()
  const box = listEl.value
  const on = box?.querySelector<HTMLElement>('.tile.on')
  if (!box || !on) return
  const b = box.getBoundingClientRect()
  const r = on.getBoundingClientRect()
  if (r.top < b.top || r.bottom > b.bottom) box.scrollTop += r.top - b.top - (b.height - r.height) / 2
}, { immediate: true })

// what comes next: by plain rules, narrowed by a chip and the library's filters —
// the tab's, so they hold from one entry to the next
const chip = computed({ get: () => tab.beside.chip, set: (v: string) => { tab.beside.chip = v } })
const valueChip = (field: string, value: string): Chip =>
  ({ v: `v:${field}:${value}`, label: field === 'authors' ? `From ${value}` : value })
const chips = computed<Chip[]>(() => {
  const own = [...people.value.slice(0, 1).map((p) => valueChip('authors', p)),
               ...(t.value?.tags ?? []).slice(0, 2).map((v) => valueChip('tags', v))]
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
const sameType = computed(() => tab.beside.sameType && !!t.value?.type && !typePicked.value)
const asked = computed(() => JSON.stringify([t.value?.id, c.value?.id, chip.value, sameType.value, filters.query.value]))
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
        <VideoSurface v-if="c.kind === 'video' && shown" :title="t" :chapter="c" :autoplay="fresh" @ended="ended" />
        <PageStage v-else-if="c.kind !== 'video'" :title="t" :chapter="c" @ended="ended" />
      </div>
    </div>

    <div class="infocol">
      <h1 class="h1 wtitle" :title="name">{{ name }}</h1>
      <div class="ownerrow">
        <div v-if="people[0]" class="who" title="Their page — middle-click for a new tab" @click="openValue('authors', people[0])"
             @mousedown.middle.prevent="openValue('authors', people[0], true)">
          <Avatar :name="people[0]" :size="40" />
          <span class="tx"><b :title="people.join(', ')">{{ people.join(', ') }}</b><span class="hint cap">{{ t.type }}</span></span>
        </div>
        <div class="acts">
          <Stars :value="t.rating" :size="14" interactive title="Your rating of the work" @set="(v) => setRating(t!, v)" />
          <button class="iconbtn" :title="t.fav ? 'Unfavourite' : 'Favourite this work'" @click="toggleFav(t)">
            <Icon name="star" :size="14" :fill="t.fav ? 'var(--fav)' : 'none'" />
          </button>
          <button class="btn" :class="{ done: c.read === 'read' }" @click="markDone">
            <Icon name="check" :size="14" />{{ c.read === 'read' ? (c.kind === 'video' ? 'Watched' : 'Read')
              : (c.kind === 'video' ? 'Mark watched' : 'Mark read') }}
          </button>
          <button class="btn" @click="putLater(t.id, c.id)"><Icon name="later" :size="14" />Later</button>
          <MenuButton :width="250">
            <template #default="{ close }">
              <button class="item" @click="close(); openTitle(t.id)"><Icon name="library" :size="14" /><span class="v">Open the title in the library</span></button>
              <button v-if="c.kind !== 'video'" class="item" @click="close(); openReader(t.id, c.id, c.position)">
                <Icon name="pages" :size="14" /><span class="v">Read in the reader</span>
              </button>
            </template>
          </MenuButton>
        </div>
      </div>
      <div class="card desc">
        <div class="dline">
          {{ one ? t.type : `${entryNumber(itemOf(c, here).entry, t)} of ${labels.length}` }}
          <span v-if="c.section">{{ c.section }}</span>
          <span v-if="c.dlAt">added {{ ago(c.dlAt) }}</span>
          <span>{{ entryLength(itemOf(c).entry, t) }}</span>
          <span v-if="seenLine">{{ seenLine }}</span>
          <span v-if="translations.length > 1" class="seg small" title="This one in another language">
            <button v-for="x in translations" :key="x.id" class="opt" :class="{ on: x.id === c.id }" @click="step(x)">
              {{ (x.lang || '—').toUpperCase() }}</button>
          </span>
        </div>
        <p v-if="t.desc" class="dtext">{{ t.desc }}</p>
        <div v-if="values.length" class="tags">
          <span v-for="[f, v] in values" :key="`${f}:${v}`" class="lk" title="Its page — middle-click for a new tab"
                @click="openValue(f, v)" @mousedown.middle.prevent="openValue(f, v, true)">#{{ v }}</span>
        </div>
      </div>
    </div>

    <div class="sidecol">
      <div v-if="!one" class="card plist">
        <div class="ph">
          <div class="tx">
            <b :title="`${t.title} — the whole series; middle-click for a new tab`" @click="goWatch(series, false, tab)"
               @mousedown.middle.prevent="goWatch(series, true)">{{ t.title }}</b>
            <span class="hint">{{ here + 1 }} / {{ labels.length }}<template v-if="c.section"> · {{ c.section }}</template></span>
          </div>
          <span class="hint">Autoplay</span>
          <button class="toggle" :class="{ on: autoplay }" role="switch" :aria-checked="autoplay"
                  title="The next one starts when this one ends" @click="autoplay = !autoplay"></button>
          <button class="iconbtn plain small" :title="folded ? 'Unfold' : 'Fold'" @click="folded = !folded">
            <Icon name="chevron" :size="14" :class="{ turned: !folded }" />
          </button>
        </div>
        <div v-if="!folded" ref="listEl" class="pl scroll">
          <ClipTile v-for="r in rows" :key="r.pick.id" :item="itemOf(r.pick, r.i)" :title="t" size="tiny" class="inlist"
                    :ord="r.num" :on="r.i === here" />
        </div>
      </div>
      <ChipBar v-model="chip" :chips="chips" lean>
        <template #end>
          <button v-if="t.type" class="btn" :class="{ on: sameType }" :aria-pressed="sameType" :disabled="typePicked"
                  :title="typePicked ? 'The filters ask for a type' : sameType ? `Only ${kindLabel(t.type)} — click to show every type`
                    : `Every type — click to show only ${kindLabel(t.type)}`"
                  @click="tab.beside.sameType = !tab.beside.sameType">{{ kindLabel(t.type) }}</button>
          <button class="iconbtn" :class="{ on: filters.open.value || !!filters.count.value }"
                  :title="filters.count.value ? `Filters: ${filters.count.value}` : 'Filters'" @click="filters.toggle">
            <Icon name="filter" :size="14" /></button>
        </template>
      </ChipBar>
      <WatchFeed :load="(cur) => api.watchRelated(t!.id, c!.id, chip, sameType, cur, filters.query.value)" :what="asked" layout="side"
                 :empty-title="narrowed ? 'Nothing matches' : 'Nothing else'">
        <template #empty>{{ narrowed ? 'Nothing else holds what the chip and the filters ask' : 'The vault holds nothing else'
          }}{{ sameType ? ` among ${kindLabel(t.type)}.` : '.' }}</template>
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
/* the stage never runs taller than the window: the name under it stays in sight */
.box { position: relative; display: flex; overflow: hidden; border-radius: var(--r-box); background: var(--letterbox); }
.box.video { aspect-ratio: 16 / 9; max-height: calc(100vh - 190px); margin: 0 auto; }
.box.pages { height: calc(100vh - 150px); }
.box > * { flex: 1; min-width: 0; }
.wtitle { margin-top: var(--sp-4); line-height: 1.3; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.ownerrow { display: flex; align-items: center; gap: var(--sp-5); margin-top: var(--sp-4); min-width: 0; flex-wrap: wrap; }
.who { display: flex; align-items: center; gap: var(--sp-3); min-width: 0; cursor: pointer; }
.who .tx { display: flex; flex-direction: column; min-width: 0; }
.who b { font: 600 var(--fs-body)/1.35 var(--sans); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.who:hover b { color: var(--accent); }
.cap { text-transform: capitalize; }
.acts { margin-left: auto; display: flex; align-items: center; gap: var(--sp-2); flex: none; }
.desc { margin-top: var(--sp-4); padding: var(--sp-4) var(--sp-5); }
.dline { display: flex; flex-wrap: wrap; align-items: center; gap: 2px var(--sp-4); font: 600 var(--fs-ui)/1.5 var(--sans); color: var(--tx); }
.dline > span:not(.seg) { color: var(--tx2); font-weight: 400; }
.dtext { margin: var(--sp-2) 0 0; max-width: 84ch; white-space: pre-line; display: -webkit-box; -webkit-line-clamp: 4;
  -webkit-box-orient: vertical; overflow: hidden; font: 400 var(--fs-ui)/1.55 var(--sans); color: var(--tx2); }
.tags { display: flex; flex-wrap: wrap; gap: var(--sp-1) var(--sp-4); margin-top: var(--sp-3); font: 500 var(--fs-ui)/1.5 var(--sans); }
.tags .lk { color: var(--accent); cursor: pointer; }
.tags .lk:hover { text-decoration: underline; }
.plist { overflow: hidden; }
.ph { display: flex; align-items: center; gap: var(--sp-2); padding: var(--sp-4) var(--sp-3) var(--sp-3) var(--sp-5); border-bottom: 1px solid var(--line); }
.ph .tx { flex: 1; min-width: 0; display: flex; flex-direction: column; }
.ph b { font: 600 var(--fs-body)/1.35 var(--sans); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; cursor: pointer; }
.ph b:hover { color: var(--accent); }
.turned { transform: rotate(180deg); }
.pl { max-height: 330px; overflow-y: auto; padding: var(--sp-1) var(--sp-2) var(--sp-2); }
</style>
