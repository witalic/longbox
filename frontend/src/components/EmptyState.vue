<script setup lang="ts">
// Nothing here, and what to do about it (design/design-system.md): the words in
// the default slot, the buttons in `actions`. `inset` is the dashed box inside
// a panel, with no icon.
import Icon from './Icon.vue'

defineProps<{ icon?: string; title?: string; inset?: boolean }>()
</script>

<template>
  <div class="empty" :class="{ inset }">
    <div v-if="icon" class="ico"><Icon :name="icon" :size="20" /></div>
    <div v-if="title" class="title">{{ title }}</div>
    <p v-if="$slots.default" class="prose"><slot /></p>
    <div v-if="$slots.actions" class="acts"><slot name="actions" /></div>
  </div>
</template>
