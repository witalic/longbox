<script setup lang="ts">
// A search's answer (design/watch.md §4): a step in the tab — the value whose
// name matches best leads (its page in Watch), then the works and the entries,
// beside their text. Asked on a tag's page, an author's, or Home under its filters,
// it keeps to them, says so over the answer, and lets go of each.
import { computed, ref, watch } from 'vue'
import Avatar from '../components/Avatar.vue'
import ChipBar from '../components/ChipBar.vue'
import FilterBlock from '../components/FilterBlock.vue'
import Icon from '../components/Icon.vue'
import WatchFeed from '../components/WatchFeed.vue'
import { api } from '../api'
import { blankLibrary, resetFilters, store } from '../store'
import { openValue, setWatchPlace, useFilters, useWatchTab } from '../watch'
import { KIND_CHIPS, isPersonField, plural, valueKind, valueName } from '../watchcards'
import type { WatchFeed as Feed, WatchKind } from '../data'

const tab = useWatchTab()
const q = computed(() => (tab.place.kind === 'search' ? tab.place.q : ''))
const CHIPS = [...KIND_CHIPS, '|' as const, { v: 'unseen', label: 'Not seen' }, { v: 'recent', label: 'Recently added' }]
const chip = computed({
  get: () => (tab.place.kind === 'search' ? tab.place.chip : ''),
  set: (v: string) => setWatchPlace(tab, { kind: 'search', q: q.value, chip: v, sel: sel.value }),
})
// what it keeps to, the library's own filters, kept with the place (as Home's are)
watch(() => tab.place, (p) => { if (p.kind === 'search' && !p.sel) p.sel = blankLibrary() }, { immediate: true })
const sel = computed(() => (tab.place.kind === 'search' && tab.place.sel) || blankLibrary())
const filters = useFilters(sel)
const kept = computed(() => ([['include', 'inc'], ['exclude', 'exc']] as const).flatMap(([bag, cls]) =>
  Object.entries(sel.value[bag]).flatMap(([field, vs]) => vs.map((v) => ({ bag, cls, field, v })))))
function letGo(x: { bag: 'include' | 'exclude'; field: string; v: string }) {
  sel.value[x.bag][x.field] = sel.value[x.bag][x.field].filter((v) => v !== x.v)
}
const asked = computed(() => JSON.stringify([q.value, chip.value, filters.query.value]))
const load = (c: string) => api.watchSearch(q.value, {
  kind: (['video', 'pages', 'set'].includes(chip.value) ? chip.value : '') as WatchKind,
  unseen: chip.value === 'unseen', recent: chip.value === 'recent',
}, c, filters.query.value)
const lead = ref<Feed['value']>(null)
const kindOf = (id: string) => valueKind(id, store.fields.find((f) => f.id === id)?.label)
</script>

<template>
  <div class="wpage">
    <ChipBar v-model="chip" :chips="CHIPS" sticky>
      <template #end>
        <button class="btn" :class="{ on: filters.open.value }" title="The library's filters, on what the search looks among" @click="filters.toggle">
          <Icon name="filter" :size="14" />Filters<span v-if="filters.count.value" class="numbadge">{{ filters.count.value }}</span>
        </button>
      </template>
    </ChipBar>
    <div v-if="filters.count.value" class="scope">
      <span class="hint">Only in</span>
      <span v-for="x in kept" :key="`${x.bag}:${x.field}:${x.v}`" class="chip rm" :class="x.cls" :title="x.v"><span class="v">{{ valueName(x.field, x.v) }}</span>
        <button class="iconbtn inline" title="Let go" @click="letGo(x)"><Icon name="x" :size="10" /></button></span>
      <span v-if="filters.count.value > kept.length" class="hint">{{ kept.length ? 'and ' : '' }}{{ plural(filters.count.value - kept.length, 'more filter') }}</span>
      <button class="lnk" @click="resetFilters(sel)">Search everywhere</button>
    </div>
    <div class="results">
      <div v-if="lead" class="lead" title="Its page — middle-click for a new tab" @click="openValue(lead.field, lead.value)"
           @mousedown.middle.prevent="openValue(lead.field, lead.value, true)">
        <Avatar :name="lead.value" :size="40" :square="!isPersonField(lead.field)" />
        <div class="tx"><b :title="lead.value">{{ valueName(lead.field, lead.value) }}</b>
          <span class="hint">{{ kindOf(lead.field) }} · {{ plural(lead.n, 'work') }}</span></div>
      </div>
      <WatchFeed :load="load" :what="asked" layout="rows" snip end="Nothing more matches."
                 empty-icon="search" :empty-title="`Nothing matches “${q}”`" @loaded="(f) => { lead = f.value ?? null }">
        <template #empty>The search looks in the names of works and entries, in who made them, and in their tags.</template>
        <template v-if="chip || filters.count.value" #actions>
          <button v-if="chip" class="btn ghost" @click="chip = ''">Show all</button>
          <button v-if="filters.count.value" class="btn ghost" @click="resetFilters(sel)">Search everywhere</button>
        </template>
      </WatchFeed>
    </div>
    <FilterBlock v-if="filters.open.value" :sel="sel" :facets="filters.facets.value" @close="filters.open.value = false" />
  </div>
</template>

<style scoped>
.scope { display: flex; flex-wrap: wrap; align-items: center; gap: var(--sp-2); padding-bottom: var(--sp-4); }
.scope .lnk { margin-left: var(--sp-2); }
.results { display: flex; flex-direction: column; gap: var(--sp-5); max-width: 1400px; }
.lead { display: flex; align-items: center; gap: var(--sp-4); padding-bottom: var(--sp-5); border-bottom: 1px solid var(--line); cursor: pointer; min-width: 0; }
.lead .tx { display: flex; flex-direction: column; gap: var(--sp-1); min-width: 0; }
.lead b { font: 600 var(--fs-title)/1.3 var(--sans); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.lead:hover b { color: var(--accent); }
</style>
