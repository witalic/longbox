<script setup lang="ts">
// The window is closing while files are still downloading: which, and whether
// it should (design/activity.md). The shell waits for the answer.
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import Dialog from './Dialog.vue'
import { live, percent, type LiveRow } from '../activity'
import { stretch } from '../data'
import { pollDownloads, runningDownloads } from '../store'

const open = ref(false)
const closing = ref(false) // being put away: what has come may have to be copied
const running = computed(() => {
  const ids = new Set(runningDownloads().map((i) => i.id))
  return live.value.downloads.filter((r) => ids.has(r.id))
})
const title = computed(() => (running.value.length === 1 ? 'A download is still running' : `${running.value.length || 'Some'} downloads are still running`))
const label = (r: LiveRow) => [r.name, r.sub.split(' · ')[0]].filter(Boolean).join(' · ')
const far = (r: LiveRow) => [r.total ? `${percent(r)}%` : '', r.left ? `${stretch(r.left, true)} left` : ''].filter(Boolean).join(' · ')

let off: (() => void) | null = null
onMounted(() => {
  off = window.longbox?.onCloseBlocked(() => {
    open.value = true
    void pollDownloads(true)
  }) ?? null
})
onBeforeUnmount(() => off?.())
async function closeNow() {
  closing.value = true
  if (!(await window.longbox?.closeNow())) closing.value = false
}
</script>

<template>
  <Dialog :open="open" :title="title" @close="open = closing">
    <ul class="what">
      <li v-for="r in running" :key="r.id"><span class="nm" :title="r.sub">{{ label(r) }}</span><span class="meta">{{ far(r) }}</span></li>
    </ul>
    <p class="prose">Closing pauses {{ running.length === 1 ? 'it' : 'them' }}. What has come is kept, and can be carried on next time if the site allows it.</p>
    <template #actions>
      <button class="btn ghost" :disabled="closing" @click="open = false">Keep downloading</button>
      <button class="btn accent" :disabled="closing" @click="closeNow">{{ closing ? 'Closing…' : 'Close anyway' }}</button>
    </template>
  </Dialog>
</template>

<style scoped>
.what { display: flex; flex-direction: column; gap: var(--sp-1); max-height: 240px; margin: 10px 0 0; padding: 0; overflow-y: auto; list-style: none; }
.what li { display: flex; align-items: baseline; gap: 10px; font: 500 var(--fs-ui)/1.4 var(--sans); }
.nm { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.what .meta { margin-left: auto; }
</style>
