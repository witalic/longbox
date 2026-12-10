<script setup lang="ts">
// Activity › Library jobs: what works on the library itself — checks,
// conversions, metadata runs, playable copies, media added by hand — and what
// each came to (design/activity.md).
import ActivityLive from './ActivityLive.vue'
import ClearHistory from './ClearHistory.vue'
import EmptyState from './EmptyState.vue'
import Icon from './Icon.vue'
import { capital, live, past } from '../activity'
import { stretch, whenAt, type PastJob } from '../data'
import { passIcon, vaultPass } from '../store'

// a metadata run is named by what it did, which is as long as it likes
const named = (j: PastJob) => j.key === 'metadata'
const said = (j: PastJob) => [j.state === 'stopped' ? 'stopped' : '', named(j) ? j.op : '', j.outcome].filter(Boolean).join(' — ')
</script>

<template>
  <div v-if="vaultPass.running && vaultPass.key === 'import'" class="callout info"><Icon name="info" :size="14" />
    <span>An import is running. Checks, conversions and metadata runs can start when it is done.</span></div>
  <section v-if="live.jobs.length" class="part">
    <div class="sechead"><span class="eyebrow">RUNNING</span><span class="meta">{{ live.jobs.length }}</span></div>
    <ActivityLive :groups="[{ key: 'jobs', label: '', rows: live.jobs }]" />
  </section>
  <section class="part">
    <div class="sechead"><span class="eyebrow">HISTORY</span><span v-if="past.jobs.length" class="meta">{{ past.jobs.length }}</span>
      <span class="right"><ClearHistory kind="jobs" :disabled="!past.jobs.length" /></span></div>
    <div v-if="past.jobs.length" class="table jobs">
      <div class="th"><span></span><span></span><span class="eyebrow">RESULT</span><span class="eyebrow num">TOOK</span><span class="eyebrow num">WHEN</span></div>
      <div v-for="j in past.jobs" :key="j.id" class="tr">
        <Icon :name="passIcon(j.key)" :size="14" :class="{ bad: j.state === 'failed' }" />
        <span :title="capital(j.op)">{{ named(j) ? 'Metadata' : capital(j.op) }}</span>
        <span class="hint" :class="{ bad: j.state === 'failed' }" :title="said(j)">{{ said(j) }}</span>
        <span class="fig num dim">{{ j.seconds ? stretch(j.seconds) : '—' }}</span>
        <span class="fig num dim">{{ whenAt(j.at) }}</span>
      </div>
    </div>
    <EmptyState v-else inset title="Nothing has run yet">Checks, conversions, metadata runs and playable copies are remembered here.</EmptyState>
  </section>
</template>

<style scoped>
.jobs { --cols: 16px minmax(0, 2fr) minmax(0, 3fr) 92px 104px; }
.hint.bad { color: var(--danger); }
</style>
