<script setup lang="ts">
// A search's answer (design/watch.md §4): a step in the tab — the value whose
// name matches best leads (its page in Watch), then the works and the entries,
// beside their text.
import { computed, ref } from 'vue'
import Avatar from '../components/Avatar.vue'
import ChipBar from '../components/ChipBar.vue'
import WatchFeed from '../components/WatchFeed.vue'
import { api } from '../api'
import { store } from '../store'
import { openValue, setWatchPlace, useWatchTab } from '../watch'
import { KIND_CHIPS, isPersonField, plural, valueKind } from '../watchcards'
import type { WatchFeed as Feed, WatchKind } from '../data'

const tab = useWatchTab()
const q = computed(() => (tab.place.kind === 'search' ? tab.place.q : ''))
const CHIPS = [...KIND_CHIPS, '|' as const, { v: 'unseen', label: 'Not seen' }, { v: 'recent', label: 'Recently added' }]
const chip = computed({
  get: () => (tab.place.kind === 'search' ? tab.place.chip : ''),
  set: (v: string) => setWatchPlace(tab, { kind: 'search', q: q.value, chip: v }),
})
const load = (c: string) => api.watchSearch(q.value, {
  kind: (['video', 'pages', 'set'].includes(chip.value) ? chip.value : '') as WatchKind,
  unseen: chip.value === 'unseen', recent: chip.value === 'recent',
}, c)
const lead = ref<Feed['value']>(null)
const kindOf = (id: string) => valueKind(id, store.fields.find((f) => f.id === id)?.label)
</script>

<template>
  <div class="wpage">
    <ChipBar v-model="chip" :chips="CHIPS" sticky />
    <div class="results">
      <div v-if="lead" class="lead" title="Its page — middle-click for a new tab" @click="openValue(lead.field, lead.value)"
           @mousedown.middle.prevent="openValue(lead.field, lead.value, true)">
        <Avatar :name="lead.value" :size="40" :square="!isPersonField(lead.field)" />
        <div class="tx"><b :title="lead.value">{{ isPersonField(lead.field) ? '' : '#' }}{{ lead.value }}</b>
          <span class="hint">{{ kindOf(lead.field) }} · {{ plural(lead.n, 'work') }}</span></div>
      </div>
      <WatchFeed :load="load" :what="`${q}/${chip}`" layout="rows" snip end="Nothing more matches."
                 empty-icon="search" :empty-title="`Nothing matches “${q}”`" @loaded="(f) => { lead = f.value ?? null }">
        <template #empty>The search looks in the names of works and entries, in who made them, and in their tags.</template>
        <template v-if="chip" #actions><button class="btn ghost" @click="chip = ''">Show all</button></template>
      </WatchFeed>
    </div>
  </div>
</template>

<style scoped>
.results { display: flex; flex-direction: column; gap: var(--sp-5); max-width: 1400px; }
.lead { display: flex; align-items: center; gap: var(--sp-4); padding-bottom: var(--sp-5); border-bottom: 1px solid var(--line); cursor: pointer; min-width: 0; }
.lead .tx { display: flex; flex-direction: column; gap: var(--sp-1); min-width: 0; }
.lead b { font: 600 var(--fs-title)/1.3 var(--sans); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.lead:hover b { color: var(--accent); }
</style>
