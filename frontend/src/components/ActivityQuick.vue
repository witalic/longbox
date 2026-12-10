<script setup lang="ts">
// The corner's quick look (design/activity.md): what is running, over the page
// in front — so a page in the browser need not be left to see how far a file is.
import { computed, onBeforeUnmount, onMounted } from 'vue'
import Icon from './Icon.vue'
import ProgressBar from './ProgressBar.vue'
import { liveRows, openActivity, percent, speedNow, type ActivitySection, type LiveRow } from '../activity'
import { rate, stretch } from '../data'
import { usePanel } from '../popover'
import { store, watchDownloads, watchVaultPass } from '../store'

const emit = defineEmits<{ close: [] }>()
const root = usePanel('.actbtn', () => emit('close'))
onMounted(() => { watchDownloads(true); watchVaultPass(true) })
onBeforeUnmount(() => { watchDownloads(false); watchVaultPass(false) })

const MOST = 6
const rows = computed(() => liveRows.value.filter((r) => r.state !== 'waiting').slice(0, MOST))
const others = computed(() => liveRows.value.length - rows.value.length)
const says = (r: LiveRow) => (r.state === 'paused' || r.state === 'failed' ? r.state
  : r.note || (r.left ? `${stretch(r.left, true)} left` : `${percent(r)}%`))
const label = (r: LiveRow) => [r.name, r.sub.split(' · ')[0]].filter(Boolean).join(' · ')
function go(at: ActivitySection) {
  openActivity(at)
  emit('close')
}
</script>

<template>
  <section ref="root" class="pop quick" aria-label="Activity">
    <div class="phead"><span class="eyebrow">ACTIVITY</span><span v-if="speedNow" class="meta hot">{{ rate(speedNow) }}</span>
      <button class="iconbtn small plain" title="Close" @click="emit('close')"><Icon name="x" :size="14" /></button></div>
    <div class="pbody">
      <div v-for="r in rows" :key="r.id" class="qr" :title="r.sub">
        <Icon :name="r.icon" :size="14" :class="r.state" />
        <span class="nm">{{ label(r) }}</span>
        <span class="meta">{{ says(r) }}</span>
        <ProgressBar v-if="r.total" :done="r.done" :total="r.total" wide class="qbar" :class="{ quiet: r.state === 'paused' }" />
      </div>
      <span v-if="others" class="hint">{{ rows.length ? `and ${others} more` : `${others} waiting` }}</span>
      <span v-else-if="!rows.length" class="hint">Nothing is running.</span>
      <button v-if="store.loose" class="lnk quiet" @click="go('loose')">{{ store.loose }} file{{ store.loose === 1 ? ' waits' : 's wait' }} in Unfiled</button>
      <button class="btn small" @click="go('now')">Open Activity</button>
    </div>
  </section>
</template>

<style scoped>
.quick { position: fixed; left: 10px; bottom: 52px; width: 340px; }
.qr { display: grid; grid-template-columns: 14px minmax(0, 1fr) auto; align-items: center; gap: 6px 10px; }
.qr > svg { color: var(--tx3); }
.qr > svg.running { color: var(--accent); }
.qr > svg.paused { color: var(--warn); }
.qr > svg.failed { color: var(--danger); }
.nm { font: 500 var(--fs-ui)/1.3 var(--sans); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.qbar { grid-column: 2 / -1; }
</style>
