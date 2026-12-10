<script setup lang="ts">
// Activity › Now: whatever is running, of every kind, and the last downloads
// that ended (design/activity.md).
import { computed } from 'vue'
import ActivityLive from './ActivityLive.vue'
import ActivityPast from './ActivityPast.vue'
import EmptyState from './EmptyState.vue'
import { live, past, section } from '../activity'

const groups = computed(() => [
  { key: 'downloads' as const, label: 'DOWNLOADS', rows: live.value.downloads },
  { key: 'imports' as const, label: 'IMPORT', rows: live.value.imports },
  { key: 'jobs' as const, label: 'LIBRARY JOBS', rows: live.value.jobs },
].filter((g) => g.rows.length))
const last = computed(() => past.downloads.slice(0, 4))
</script>

<template>
  <ActivityLive v-if="groups.length" :groups="groups" />
  <EmptyState v-else inset title="Nothing is running">Downloads, imports and library jobs show here while they go.</EmptyState>
  <section v-if="last.length" class="part">
    <div class="sechead"><span class="eyebrow">JUST FINISHED</span>
      <span class="right"><button class="lnk quiet" @click="section = 'downloads'">All downloads</button></span></div>
    <ActivityPast :rows="last" />
  </section>
</template>
