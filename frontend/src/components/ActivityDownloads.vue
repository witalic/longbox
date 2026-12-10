<script setup lang="ts">
// Activity › Downloads: the transfers, and the history of them — by day, found
// by a word of it, cleared when asked (design/activity.md).
import { computed, ref, watch } from 'vue'
import ActivityLive from './ActivityLive.vue'
import ActivityPast from './ActivityPast.vue'
import ClearHistory from './ClearHistory.vue'
import EmptyState from './EmptyState.vue'
import Icon from './Icon.vue'
import { live, past } from '../activity'
import type { PastState } from '../data'
import { cardById, pauseDownload, resumeDownload, runningDownloads, unfinishedDownloads } from '../store'

const FILTERS: { v: 'all' | PastState; l: string }[] = [
  { v: 'all', l: 'All' }, { v: 'done', l: 'Stored' }, { v: 'failed', l: 'Failed' }, { v: 'stopped', l: 'Stopped' },
]
const STEP = 200 // rows drawn at a time
const search = ref('')
const filter = ref<'all' | PastState>('all')
const drawn = ref(STEP)
watch([search, filter], () => { drawn.value = STEP })

const found = computed(() => {
  const q = search.value.trim().toLowerCase()
  return past.downloads.filter((r) => (filter.value === 'all' || r.state === filter.value)
    && (!q || [cardById(r.titleId)?.title ?? '', r.title, r.num, r.file, r.site, r.why].some((s) => s.toLowerCase().includes(q))))
})

// every transfer at once: put down, or — with none going — picked up
const transfers = computed(() => unfinishedDownloads())
const anyRuns = computed(() => runningDownloads().length > 0)
async function all() {
  const stop = anyRuns.value
  for (const i of transfers.value.filter((x) => x.state === (stop ? 'downloading' : 'interrupted'))) {
    await (stop ? pauseDownload(i.id) : resumeDownload(i.id))
  }
}
</script>

<template>
  <section v-if="live.downloads.length" class="part">
    <div class="sechead"><span class="eyebrow">RUNNING</span><span class="meta">{{ live.downloads.length }}</span>
      <span v-if="transfers.length > 1" class="right"><button class="btn ghost small" @click="all">{{ anyRuns ? 'Pause all' : 'Resume all' }}</button></span></div>
    <ActivityLive :groups="[{ key: 'downloads', label: '', rows: live.downloads }]" />
  </section>
  <section class="part">
    <div class="sechead"><span class="eyebrow">HISTORY</span><span v-if="past.downloads.length" class="meta">{{ past.downloads.length.toLocaleString('en') }}</span>
      <span class="right">
        <span class="inbox find"><Icon name="search" :size="14" /><input v-model="search" class="in small" placeholder="Title, file or site" spellcheck="false" /></span>
        <span class="seg small"><button v-for="f in FILTERS" :key="f.v" class="opt" :class="{ on: filter === f.v }" @click="filter = f.v">{{ f.l }}</button></span>
        <ClearHistory kind="downloads" :disabled="!past.downloads.length" />
      </span></div>
    <ActivityPast v-if="found.length" :rows="found.slice(0, drawn)" days />
    <EmptyState v-else-if="past.downloads.length" inset title="Nothing like that">No download in the history matches.</EmptyState>
    <EmptyState v-else inset title="No downloads yet">Everything you download is remembered here, until you clear it.</EmptyState>
    <button v-if="found.length > drawn" class="btn ghost more" @click="drawn += STEP">Show older — {{ (found.length - drawn).toLocaleString('en') }} more</button>
  </section>
</template>

<style scoped>
.find { width: 230px; }
.more { align-self: center; }
</style>
