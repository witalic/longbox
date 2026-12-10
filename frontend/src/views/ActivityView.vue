<script setup lang="ts">
// Activity (design/activity.md): what the app is doing, and what it has done —
// downloads, imports, jobs over the library — and the files with no title yet.
// The rail picks the section; each keeps what runs at its top.
import { computed, onActivated, onDeactivated, watch, type Component } from 'vue'
import ActivityDownloads from '../components/ActivityDownloads.vue'
import ActivityImports from '../components/ActivityImports.vue'
import ActivityJobs from '../components/ActivityJobs.vue'
import ActivityLoose from '../components/ActivityLoose.vue'
import ActivityNow from '../components/ActivityNow.vue'
import HistoryNav from '../components/HistoryNav.vue'
import Icon from '../components/Icon.vue'
import RailSection from '../components/RailSection.vue'
import {
  live, liveRows, loadLoose, loadPast, loose, moving, past, percent, section, speedNow, type ActivitySection,
} from '../activity'
import { bytes, rate, type PastDownload } from '../data'
import { useShown } from '../nav'
import { copies, downloads, mediaJobs, pollDownloads, store, vaultPass, watchDownloads, watchVaultPass } from '../store'

const { shown } = useShown()

const VIEWS: Record<ActivitySection, { name: string; view: Component }> = {
  now: { name: 'Activity', view: ActivityNow },
  downloads: { name: 'Downloads', view: ActivityDownloads },
  imports: { name: 'Imports', view: ActivityImports },
  jobs: { name: 'Library jobs', view: ActivityJobs },
  loose: { name: 'Unfiled', view: ActivityLoose },
}

// the polls are only worth running while something is looking at them
onActivated(() => {
  watchDownloads(true)
  watchVaultPass(true)
  void pollDownloads(true)
  for (const kind of ['downloads', 'imports', 'jobs'] as const) void loadPast(kind)
  void loadLoose()
})
onDeactivated(() => {
  watchDownloads(false)
  watchVaultPass(false)
})
// what ends while it is in front moves to its history there and then
watch(() => downloads.items.map((i) => `${i.id}:${i.state}`).join(), () => {
  if (!shown.value) return
  void loadPast('downloads')
  void loadLoose()
})
watch(() => [vaultPass.running, mediaJobs.length, copies.jobs.map((j) => `${j.id}:${j.state}`)].join(), () => {
  if (!shown.value) return
  void loadPast('jobs')
  void loadPast('imports')
})

interface RailRow { key: ActivitySection; icon: string; label: string; n: string | number; hot?: boolean }
const rail = computed<{ label: string; rows: RailRow[] }[]>(() => {
  const l = live.value
  const importing = l.imports.find((r) => r.state === 'running')
  return [
    { label: 'ACTIVITY', rows: [
      { key: 'now', icon: 'activity', label: 'Now', n: moving(liveRows.value), hot: true },
      { key: 'downloads', icon: 'download', label: 'Downloads', n: moving(l.downloads), hot: true },
      { key: 'imports', icon: 'import', label: 'Imports', n: importing ? `${percent(importing)}%` : l.imports.length, hot: !!importing },
      { key: 'jobs', icon: 'refresh', label: 'Library jobs', n: l.jobs.length, hot: moving(l.jobs) > 0 },
    ] },
    { label: 'FILES', rows: [{ key: 'loose', icon: 'folder', label: 'Unfiled', n: store.loose }] },
  ]
})

const plural = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString('en')} ${n === 1 ? one : many}`
const count = computed(() => {
  if (section.value === 'loose') return loose.value.length ? plural(loose.value.length, 'file') : ''
  const n = moving(section.value === 'now' ? liveRows.value : live.value[section.value])
  return n ? `${n} running` : ''
})

const WEEK = 7 * 86400000
const stored = (label: string, rows: PastDownload[]) => (rows.length
  ? `${label} ${bytes(rows.reduce((n, r) => n + r.size, 0))} in ${plural(rows.length, 'download')}` : '')
const foot = computed(() => {
  if (section.value === 'downloads') {
    const done = past.downloads.filter((r) => r.state === 'done')
    const today = new Date().toDateString()
    return [stored('Today', done.filter((r) => new Date(r.at).toDateString() === today)),
      stored('last 7 days', done.filter((r) => Date.now() - Date.parse(r.at) < WEEK))].filter(Boolean).join(' · ')
  }
  if (section.value === 'imports') {
    const n = past.imports.reduce((sum, r) => sum + r.imported + r.replaced, 0)
    const size = past.imports.reduce((sum, r) => sum + r.bytes, 0)
    return n ? `${plural(n, 'entry', 'entries')} stored by ${plural(past.imports.length, 'import')}${size ? ` · ${bytes(size)}` : ''}` : ''
  }
  if (section.value === 'loose' && loose.value.length) {
    return `${bytes(loose.value.reduce((n, f) => n + f.size, 0))} in the library's downloads folder`
  }
  return ''
})
</script>

<template>
  <div class="viewcol activity">
    <Teleport v-if="shown" to="#siderail">
      <RailSection v-for="g in rail" :key="g.label" :label="g.label">
        <button v-for="r in g.rows" :key="r.key" class="row dense" :class="{ on: section === r.key }" @click="section = r.key">
          <Icon :name="r.icon" :size="12" /><span class="main">{{ r.label }}</span>
          <span v-if="r.n" class="meta" :class="{ hot: r.hot }">{{ r.n }}</span>
        </button>
      </RailSection>
    </Teleport>

    <div class="band">
      <HistoryNav />
      <h1 class="h1">{{ VIEWS[section].name }}</h1>
      <span v-if="count" class="count">{{ count }}</span>
      <span v-if="speedNow && (section === 'now' || section === 'downloads')" class="right count speed">
        <Icon name="download" :size="14" />{{ rate(speedNow) }}</span>
    </div>
    <div class="viewscroll scroll"><div class="wrap"><component :is="VIEWS[section].view" /></div></div>
    <div class="lfoot"><span class="hint">{{ foot }}</span></div>
  </div>
</template>

<style scoped>
/* the sections' tables lose their lesser columns as the view narrows */
.activity { container: view / inline-size; }
.wrap { display: flex; flex-direction: column; gap: 22px; padding: 18px var(--edge) 40px; }
/* a heading and its table */
.wrap :deep(.part) { display: flex; flex-direction: column; gap: var(--sp-3); }
/* alone in a column that would shrink it to its words */
.wrap :deep(.empty.inset) { width: 100%; }
.speed { color: var(--accent); }
</style>
