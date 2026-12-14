<script setup lang="ts">
// A list played in order (design/watch.md §6) — a series, Later: its head at
// the left, where you are and the way on, and its entries at the right.
import EntryPreview from './EntryPreview.vue'
import type { Chapter } from '../data'

defineProps<{ titleId?: string; picture?: Chapter; name: string; meta: string; desc?: string }>()
// the picture plays the list: here, or (middle-clicked) in a new tab behind
const emit = defineEmits<{ play: [background: boolean] }>()
</script>

<template>
  <div class="plpage">
    <aside class="plhead card">
      <div v-if="picture && titleId" class="pic" title="Play — middle-click for a new tab" @click="emit('play', false)"
           @mousedown.middle.prevent="emit('play', true)"><EntryPreview :title-id="titleId" :chapter="picture" marks /></div>
      <h2 class="h1" :title="name">{{ name }}</h2>
      <slot name="who" />
      <span class="pm">{{ meta }}</span>
      <div class="pacts"><slot name="acts" /></div>
      <p v-if="desc" class="pdesc">{{ desc }}</p>
    </aside>
    <div class="pllist"><slot /></div>
  </div>
</template>

<style scoped>
.plpage { display: grid; grid-template-columns: 340px minmax(0, 1fr); gap: var(--sp-6); padding: var(--sp-3) var(--edge) var(--sp-7); align-items: start; }
@container (max-width: 900px) { .plpage { grid-template-columns: 280px minmax(0, 1fr); } }
.plhead { position: sticky; top: var(--sp-3); display: flex; flex-direction: column; gap: var(--sp-4); padding: var(--sp-5); }
.pic { position: relative; aspect-ratio: 16 / 9; overflow: hidden; border-radius: var(--r-box); cursor: pointer; }
.pic > * { position: absolute; inset: 0; }
h2 { line-height: 1.25; overflow-wrap: anywhere; display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }
.pm { font: 400 var(--fs-ui)/1.6 var(--sans); color: var(--tx2); }
.pacts { display: flex; gap: var(--sp-3); }
.pacts :deep(.btn) { flex: 1; }
.pdesc { margin: 0; white-space: pre-line; display: -webkit-box; -webkit-line-clamp: 5; -webkit-box-orient: vertical; overflow: hidden;
  font: 400 var(--fs-ui)/1.55 var(--sans); color: var(--tx2); }
.pllist { min-width: 0; display: flex; flex-direction: column; gap: 2px; }
.pllist :deep(.ghead) { margin: var(--sp-5) 0 var(--sp-2); }
.pllist :deep(.ghead:first-child) { margin-top: 0; }
</style>
