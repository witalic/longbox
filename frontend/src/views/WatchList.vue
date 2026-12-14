<script setup lang="ts">
// Following, History and Favourites (design/watch.md §6): a page's head, the
// kinds as chips, and the feed — History by the day each was opened, Following
// by when each came.
import { computed } from 'vue'
import ChipBar from '../components/ChipBar.vue'
import WatchFeed from '../components/WatchFeed.vue'
import { api } from '../api'
import { setWatchPlace, useWatchTab } from '../watch'
import { KIND_CHIPS, periodOf } from '../watchcards'
import type { WatchItem, WatchKind } from '../data'

const tab = useWatchTab()
type ListKind = 'following' | 'history' | 'favs'
const kind = computed(() => tab.place.kind as ListKind)
const HEAD: Record<ListKind, [string, string]> = {
  following: ['Following', 'What came from the authors you marked ♥ and your favourite works'],
  history: ['History', 'What you opened and where you left it, kept in the vault'],
  favs: ['Favourites', 'The works you marked ♥, here and in the library'],
}
const chip = computed({
  get: () => ('chip' in tab.place ? tab.place.chip : '') as WatchKind,
  set: (v: string) => setWatchPlace(tab, { kind: kind.value, chip: v }),
})
const load = (c: string) => (kind.value === 'history' ? api.watchHistory(chip.value, c)
  : kind.value === 'following' ? api.watchFollowing(chip.value, c) : api.watchFavourites(chip.value, c))
const group = computed(() => (kind.value === 'history' ? (i: WatchItem) => periodOf(i.entry.seen)
  : kind.value === 'following' ? (i: WatchItem) => periodOf(i.entry.dlAt) : undefined))
const EMPTY: Record<ListKind, string> = {
  following: 'Mark an author ♥ on their page, or a work, and what comes of them shows here.',
  history: 'What you watch and read is written down here as you open it.',
  favs: 'The works you mark ♥ show here.',
}
</script>

<template>
  <div class="wpage">
    <div class="pagehead"><h1 class="h1">{{ HEAD[kind][0] }}</h1><span class="sub" :title="HEAD[kind][1]">{{ HEAD[kind][1] }}</span></div>
    <ChipBar v-model="chip" :chips="KIND_CHIPS" sticky />
    <WatchFeed :load="load" :what="`${kind}/${chip}`" :layout="kind === 'history' ? 'rows' : 'grid'" :group="group"
               :snip="kind === 'history'" :class="{ narrow: kind === 'history' }">
      <template #empty>{{ EMPTY[kind] }}</template>
    </WatchFeed>
  </div>
</template>

<style scoped>
.pagehead { display: flex; align-items: center; gap: var(--sp-4); padding: var(--sp-3) 0 var(--sp-1); min-width: 0; }
.sub { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font: 400 var(--fs-ui)/1.4 var(--sans); color: var(--tx3); }
.narrow { max-width: 1100px; }
</style>
