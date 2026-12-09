<script setup lang="ts">
// The footer pager cluster (‹ [page] / N ›), shared by the Library and Authors
// footers. Owns the input parsing; the host owns where the page number lives
// and what to scroll.
import Icon from './Icon.vue'

defineProps<{ page: number; pages: number }>()
const emit = defineEmits<{ (e: 'go', page: number): void }>()
function onInput(e: Event) {
  emit('go', parseInt((e.target as HTMLInputElement).value, 10) || 1)
}
</script>

<template>
  <button class="iconbtn small" :disabled="page <= 1" title="Previous page" @click="emit('go', page - 1)"><Icon name="back" :size="12" /></button>
  <input class="in small mono pgin" :value="page" title="Go to page…" @change="onInput" @keydown.enter="onInput" />
  <span class="pgof mono">/ {{ pages }}</span>
  <button class="iconbtn small" :disabled="page >= pages" title="Next page" @click="emit('go', page + 1)"><Icon name="forward" :size="12" /></button>
</template>

<style scoped>
.pgin { width: 44px; text-align: center; }
</style>
