<script setup lang="ts">
// Watch's Home (design/watch.md §4): recommendations, a feed that keeps coming,
// and the chips over it — what you are in, what is new to you, the kinds the
// vault holds and the values you like most — with the library's own Filters,
// kept with the tab.
import { computed, onMounted, ref, watch } from 'vue'
import ChipBar, { type Chip } from '../components/ChipBar.vue'
import FilterBlock from '../components/FilterBlock.vue'
import Icon from '../components/Icon.vue'
import WatchFeed from '../components/WatchFeed.vue'
import { api } from '../api'
import { goLibrary } from '../nav'
import { blankLibrary, resetFilters } from '../store'
import { setWatchPlace, useFilters, useWatchTab } from '../watch'
import { kindLabel } from '../watchcards'
import type { WatchChips } from '../data'

const tab = useWatchTab()
const offered = ref<WatchChips>({ types: [], values: [] })
onMounted(async () => {
  try { offered.value = await api.watchChips() } catch { /* All, Continue and New are there without it */ }
})
const chips = computed<(Chip | '|')[]>(() => [
  { v: '', label: 'All' }, { v: 'continue', label: 'Continue' }, { v: 'new', label: 'New to you' },
  ...(offered.value.types.length > 1 ? ['|' as const, ...offered.value.types.map((t) => ({ v: `t:${t.v}`, label: kindLabel(t.v) }))] : []),
  ...(offered.value.values.length ? ['|' as const, ...offered.value.values.map((v) => ({ v: `v:${v.field}:${v.value}`, label: v.value }))] : []),
])
// the filters belong to this tab's Home: made with it, kept in its place —
// whichever Home step the tab is on (Back to one, or a Home asked for anew)
watch(() => tab.place, (p) => { if (p.kind === 'home' && !p.sel) p.sel = blankLibrary() }, { immediate: true })
const sel = computed(() => (tab.place.kind === 'home' && tab.place.sel) || blankLibrary())
const chip = computed({
  get: () => (tab.place.kind === 'home' ? tab.place.chip : ''),
  set: (v: string) => setWatchPlace(tab, { kind: 'home', chip: v, sel: sel.value }),
})
const filters = useFilters(sel)
const asked = computed(() => JSON.stringify([chip.value, filters.query.value]))
// why nothing is offered, and what to do about it: the filters let go, then the
// chip, then — with nothing narrowed — what the library holds
const none = computed(() => {
  if (filters.count.value) return { title: 'Nothing matches', why: 'Nothing you have not seen holds what the filters ask.',
                                    go: 'Clear filters', to: () => resetFilters(sel.value) }
  if (chip.value) return { title: chip.value === 'continue' ? 'Nothing begun' : chip.value === 'new' ? 'Nothing new' : 'Nothing left to offer',
                           why: chip.value === 'continue' ? 'What you start watching or reading waits here.'
                             : chip.value === 'new' ? 'What came in the last two weeks and is not seen shows here.'
                               : 'You have seen everything of this kind.',
                           go: 'Show all', to: () => { chip.value = '' } }
  return { title: 'Nothing to offer', why: 'Episodes and chapters that are downloaded and not seen show here.',
           go: 'Open the library', to: goLibrary }
})
const end = computed(() => (chip.value || filters.count.value ? '' : 'That is all of it for now: what comes into the vault, and what you finish, brings more.'))
</script>

<template>
  <div class="wpage">
    <ChipBar v-model="chip" :chips="chips" sticky>
      <template #end>
        <button class="btn" :class="{ on: filters.open.value }" title="The library's filters, on what Home offers" @click="filters.toggle">
          <Icon name="filter" :size="14" />Filters<span v-if="filters.count.value" class="numbadge">{{ filters.count.value }}</span>
        </button>
      </template>
    </ChipBar>
    <WatchFeed :load="(c) => api.watchHome(chip, c, filters.query.value)" :what="asked" :end="end"
               empty-icon="house" :empty-title="none.title">
      <template #empty>{{ none.why }}</template>
      <template #actions><button class="btn" :class="chip || filters.count.value ? 'ghost' : 'accent'" @click="none.to">{{ none.go }}</button></template>
    </WatchFeed>
    <FilterBlock v-if="filters.open.value" :sel="sel" :facets="filters.facets.value" @close="filters.open.value = false" />
  </div>
</template>
