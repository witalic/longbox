<script setup lang="ts">
// Clear… on a history of Activity's: how much of it goes, and that only the
// list does (design/activity.md).
import { ref, watch } from 'vue'
import Dialog from './Dialog.vue'
import Icon from './Icon.vue'
import { clearPast } from '../activity'
import type { PastKind, PastWhat } from '../api'

const props = defineProps<{ kind: PastKind; disabled?: boolean }>()
const NAME: Record<PastKind, string> = { downloads: 'downloads', imports: 'imports', jobs: 'library jobs' }
const OPTIONS: { v: PastWhat; l: string }[] = [
  { v: 'all', l: 'All of it' }, { v: 'old', l: 'What is older than a month' }, { v: 'failed', l: 'Only what failed or was stopped' },
]
const open = ref(false)
const what = ref<PastWhat>('all')
watch(open, (on) => { if (on) what.value = 'all' })
function clear() {
  open.value = false
  void clearPast(props.kind, what.value)
}
</script>

<template>
  <button class="btn ghost small" :disabled="disabled" @click="open = true"><Icon name="trash" :size="12" />Clear…</button>
  <Teleport to="body">
    <Dialog :open="open" :title="`Clear the history of ${NAME[kind]}`" @close="open = false">
      <p class="prose">Only the list goes. The files stay in the library.</p>
      <div class="opts">
        <button v-for="o in OPTIONS" :key="o.v" class="check" @click="what = o.v"><span class="radio" :class="{ on: what === o.v }"></span>{{ o.l }}</button>
      </div>
      <template #actions>
        <button class="btn ghost" @click="open = false">Cancel</button>
        <button class="btn danger fill" @click="clear">Clear</button>
      </template>
    </Dialog>
  </Teleport>
</template>

<style scoped>
.opts { display: flex; flex-direction: column; align-items: flex-start; gap: 10px; margin-top: 14px; }
</style>
