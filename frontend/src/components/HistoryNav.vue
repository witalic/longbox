<script setup lang="ts">
// ‹ › for the app tab in front (design/navigation.md §5) — the start of every
// head band, where the web view keeps its own. Alt+← / Alt+→ and the mouse's
// side buttons do the same (App.vue).
import { computed } from 'vue'
import HistoryArrows from './HistoryArrows.vue'
import { activeAppTab, goBack, goForward, placeLabel } from '../nav'

const tab = computed(() => activeAppTab())
const canBack = computed(() => !!tab.value?.back.length && !tab.value.hold)
const canForward = computed(() => !!tab.value?.forward.length && !tab.value.hold)
const steps = computed(() => [...(tab.value?.back ?? [])].reverse().map(placeLabel))
</script>

<template>
  <HistoryArrows :steps="steps" :can-back="canBack" :can-forward="canForward" @back="goBack" @forward="goForward()" />
</template>
