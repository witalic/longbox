<script setup lang="ts">
// Following, History and Favourites (design/watch.md §6): a page's head, the
// kinds as chips, and the feed — History by the day each was opened, Following
// by when each came.
import { computed, ref } from 'vue'
import ChipBar from '../components/ChipBar.vue'
import WatchFeed from '../components/WatchFeed.vue'
import { api } from '../api'
import { goLibrary, openAxis } from '../nav'
import { WATCH_ICONS, goWatch, setWatchPlace, useWatchTab } from '../watch'
import { KIND_CHIPS, periodOf } from '../watchcards'
import type { WatchItem, WatchKind } from '../data'

const tab = useWatchTab()
type ListKind = 'following' | 'history' | 'favs'
const kind = computed(() => tab.place.kind as ListKind)
const HEAD: Record<ListKind, [string, string]> = {
  following: ['Following', 'What came from your favourite authors and works'],
  history: ['History', 'What you opened and where you left it, kept in the vault'],
  favs: ['Favourites', 'The works you made favourites, here and in the library'],
}
const chip = computed({
  get: () => ('chip' in tab.place ? tab.place.chip : '') as WatchKind,
  set: (v: string) => setWatchPlace(tab, { kind: kind.value, chip: v }),
})
const load = (c: string) => (kind.value === 'history' ? api.watchHistory(chip.value, c)
  : kind.value === 'following' ? api.watchFollowing(chip.value, c) : api.watchFavourites(chip.value, c))
const group = computed(() => (kind.value === 'history' ? (i: WatchItem) => periodOf(i.entry.seen)
  : kind.value === 'following' ? (i: WatchItem) => periodOf(i.entry.dlAt) : undefined))
// nothing in the list at all: the page says so, what fills it and the way there
const EMPTY: Record<ListKind, { title: string; why: string; go: string; to: () => void }> = {
  following: { title: 'Nothing from your favourites yet', why: 'Make an author or a work a favourite, and what is downloaded of them shows here.',
               go: 'Open the authors', to: () => openAxis('authors') },
  history: { title: 'Nothing opened yet', why: 'What you watch and read is kept here, with where you stopped.',
             go: 'Open Home', to: () => goWatch({ kind: 'home', chip: '' }, false, tab) },
  favs: { title: 'No favourite to watch yet', why: 'A work you make a favourite, here or in the library, shows here once something of it is downloaded.',
          go: 'Open the library', to: goLibrary },
}
const bare = ref(false)
</script>

<template>
  <div class="wpage">
    <div class="pagehead"><h1 class="h1">{{ HEAD[kind][0] }}</h1><span v-if="!bare" class="sub" :title="HEAD[kind][1]">{{ HEAD[kind][1] }}</span></div>
    <ChipBar v-if="!bare" v-model="chip" :chips="KIND_CHIPS" sticky />
    <WatchFeed :load="load" :what="`${kind}/${chip}`" :layout="kind === 'history' ? 'rows' : 'grid'" :group="group"
               :snip="kind === 'history'" :class="{ narrow: kind === 'history' && !bare }" :empty-icon="WATCH_ICONS[kind]"
               :empty-title="chip ? 'Nothing of this kind' : EMPTY[kind].title" @loaded="(f) => { bare = !chip && !f.items.length }">
      <template v-if="!chip" #empty>{{ EMPTY[kind].why }}</template>
      <template #actions>
        <button v-if="chip" class="btn ghost" @click="chip = ''">Show all</button>
        <button v-else class="btn accent" @click="EMPTY[kind].to">{{ EMPTY[kind].go }}</button>
      </template>
    </WatchFeed>
  </div>
</template>

<style scoped>
.pagehead { display: flex; align-items: center; gap: var(--sp-4); padding: var(--sp-3) 0 var(--sp-1); min-width: 0; }
.sub { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font: 400 var(--fs-ui)/1.4 var(--sans); color: var(--tx3); }
.narrow { max-width: 1100px; }
</style>
