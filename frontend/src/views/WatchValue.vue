<script setup lang="ts">
// A value's page in Watch (design/watch.md §6): an author, a studio, a tag —
// its name and what holds it, then the episodes and chapters of its works,
// the newest first. Its full page, picture and description, is the library's.
import { computed, ref } from 'vue'
import Avatar from '../components/Avatar.vue'
import ChipBar from '../components/ChipBar.vue'
import Icon from '../components/Icon.vue'
import WatchFeed from '../components/WatchFeed.vue'
import { api } from '../api'
import { openValuePage } from '../nav'
import { store } from '../store'
import { setWatchPlace, useWatchTab } from '../watch'
import { KIND_CHIPS, isPersonField, plural, valueKind, valueName } from '../watchcards'
import type { WatchFeed as Feed, WatchKind } from '../data'

const tab = useWatchTab()
const at = computed(() => (tab.place.kind === 'value' ? tab.place : { field: '', value: '', chip: '' }))
const chip = computed({
  get: () => at.value.chip,
  set: (v: string) => setWatchPlace(tab, { kind: 'value', field: at.value.field, value: at.value.value, chip: v }),
})
const kind = computed(() => valueKind(at.value.field, store.fields.find((f) => f.id === at.value.field)?.label))
const person = computed(() => isPersonField(at.value.field))
const held = ref<{ works: number; entries: number } | null>(null)
const took = (f: Feed) => { if (!chip.value) held.value = { works: f.works ?? 0, entries: f.entries ?? 0 } }
const name = computed(() => valueName(at.value.field, at.value.value))
</script>

<template>
  <div class="wpage">
    <div class="vhead">
      <Avatar :name="at.value" :size="40" :square="!person" />
      <div class="tx">
        <h1 class="h1" :title="name">{{ name }}</h1>
        <span class="sub">{{ kind }}<template v-if="held"> · {{ plural(held.works, 'work') }}
          · {{ plural(held.entries, 'entry', 'entries') }}</template></span>
      </div>
      <button class="btn" title="Its page in the library: picture, description, links — middle-click for a new tab"
              @click="openValuePage(at.field, at.value)" @mousedown.middle.prevent="openValuePage(at.field, at.value, true)">
        <Icon name="library" :size="14" />Its page in the library</button>
    </div>
    <ChipBar v-model="chip" :chips="KIND_CHIPS" sticky />
    <WatchFeed :load="(c) => api.watchValue(at.field, at.value, chip as WatchKind, c)" :what="`${at.field}/${at.value}/${chip}`"
               empty-icon="tag" :empty-title="chip ? 'Nothing of this kind' : 'Nothing holds it now'" @loaded="took">
      <template v-if="chip" #actions><button class="btn ghost" @click="chip = ''">Show all</button></template>
    </WatchFeed>
  </div>
</template>

<style scoped>
.vhead { display: flex; align-items: center; gap: var(--sp-4); padding: var(--sp-4) 0 var(--sp-2); min-width: 0; }
.vhead .tx { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: var(--sp-1); }
.vhead .h1 { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; line-height: 1.3; }
.sub { font: 400 var(--fs-ui)/1.4 var(--sans); color: var(--tx3); text-transform: capitalize; }
</style>
