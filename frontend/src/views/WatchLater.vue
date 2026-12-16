<script setup lang="ts">
// Later (design/watch.md §6): what was put by, in its order — a playlist, its
// head at the left with the way through it. Played from here, it goes on
// through Later, not the series.
import { computed, ref, watch } from 'vue'
import ClipTile from '../components/ClipTile.vue'
import EmptyState from '../components/EmptyState.vue'
import Icon from '../components/Icon.vue'
import PlaylistPage from '../components/PlaylistPage.vue'
import { api } from '../api'
import { useShown } from '../nav'
import { cacheCards, store } from '../store'
import { anyOf, goWatch, leftAt, liveEntry, putLater, useWatchTab } from '../watch'
import { plural } from '../watchcards'
import type { WatchFeed, WatchItem } from '../data'

const tab = useWatchTab()
// what was last shown here stands while Later is read again, so Back finds the list where it was left
const feed = ref<WatchFeed | null>(leftAt(tab.place).page.feed?.first ?? null)
// the last answer asked for is the one shown: a slow read of Later must not
// bring back what was taken out meanwhile
let asked = 0
async function load() {
  const mine = ++asked
  try {
    const got = await api.watchLater()
    if (mine === asked) take(got)
  } catch (e) { store.error = e instanceof Error ? e.message : String(e) }
}
function take(f: WatchFeed | null) {
  if (!f) return
  cacheCards(f.titles)
  feed.value = f
  leftAt(tab.place).page.feed = { what: '', first: f, items: f.items, next: '', done: true }
}
async function takeOut(i: WatchItem) {
  const mine = ++asked
  const got = await putLater(i.entry.titleId, i.entry.id, false)
  if (mine === asked) take(got)
}
// first shown, and each time its tab comes back: what another tab put by shows
const { shown } = useShown()
watch(shown, (on) => { if (on) void load() }, { immediate: true })
const items = computed(() => (feed.value?.items ?? []).filter((i) => store.cards[i.entry.titleId]))
const play = (i: WatchItem | undefined, background = false) =>
  i && goWatch({ kind: 'watch', title: i.entry.titleId, entry: i.entry.id, list: 'later' }, background, tab)
const minutes = computed(() => Math.round(items.value.reduce((n, i) => n + (i.entry.duration || i.entry.pages * 20), 0) / 60))
const meta = computed(() => [plural(items.value.length, 'entry', 'entries'), minutes.value ? `about ${plural(minutes.value, 'minute')}` : '',
  'put by from a card or the watch page'].filter(Boolean).join(' · '))
</script>

<template>
  <div v-if="!items.length" class="wpage">
    <h1 class="h1 head">Later</h1>
    <EmptyState v-if="feed" icon="later" title="Nothing put by for later">
      <b>Later</b> in a card's ⋯ or on the watch page puts an entry here, to come back to.
      <template #actions><button class="btn accent" @click="goWatch({ kind: 'home', chip: '' }, false, tab)">Open Home</button></template>
    </EmptyState>
  </div>
  <PlaylistPage v-else :title-id="items[0].entry.titleId" :picture="liveEntry(items[0].entry)" name="Later" :meta="meta"
                @play="(bg) => play(items[0], bg)">
    <template #acts>
      <button class="btn accent" @click="play(items[0])"><Icon name="play" :size="12" fill="currentColor" />Play all</button>
      <button class="btn" @click="play(anyOf(items))"><Icon name="shuffle" :size="14" />Shuffle</button>
    </template>
    <div v-for="i in items" :key="`${i.entry.titleId}/${i.entry.id}`" class="lrow">
      <ClipTile :item="i" :title="store.cards[i.entry.titleId]" size="small" class="inlist" in-later />
      <button class="iconbtn plain small out" title="Take out of Later" @click="takeOut(i)"><Icon name="x" :size="14" /></button>
    </div>
  </PlaylistPage>
</template>

<style scoped>
.head { padding: var(--sp-3) 0 var(--sp-1); line-height: 1.3; }
.lrow { display: flex; align-items: center; gap: var(--sp-2); }
.lrow > :first-child { flex: 1; min-width: 0; }
.out { visibility: hidden; }
.lrow:hover .out { visibility: visible; }
</style>
