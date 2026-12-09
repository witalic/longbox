<script setup lang="ts">
// The search box every view band ends up wanting. It was written out three
// times with three slightly different widths and paddings; one widget keeps
// them the same shape, and `wide` is the only dial anyone needed.
import Icon from './Icon.vue'

// `width` caps it in a band; without one it takes the whole of its row
withDefaults(defineProps<{ placeholder?: string; width?: number }>(), { placeholder: 'Search…' })
const text = defineModel<string>({ required: true })
</script>

<template>
  <div class="inbox sbox" :style="width ? { maxWidth: `${width}px` } : {}">
    <Icon name="search" :size="14" />
    <input v-model="text" class="in" :placeholder="placeholder" />
  </div>
</template>

<style scoped>
.sbox { flex: 1 1 140px; min-width: 96px; }
</style>
