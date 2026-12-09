<script setup lang="ts">
// A passing answer (design/design-system.md), in App.vue's stack: its tone
// gives its icon unless it names its own; an action may follow the words.
import { computed } from 'vue'
import Icon from './Icon.vue'

const props = defineProps<{ tone?: 'good' | 'danger'; icon?: string }>()
const emit = defineEmits<{ (e: 'close'): void }>()
const mark = computed(() => props.icon ?? (props.tone === 'danger' ? 'warn' : props.tone === 'good' ? 'check' : ''))
</script>

<template>
  <div class="toast" :class="tone">
    <Icon v-if="mark" :name="mark" :size="14" />
    <span class="v"><slot /></span>
    <slot name="action" />
    <button class="iconbtn inline" title="Dismiss" @click="emit('close')"><Icon name="x" :size="10" /></button>
  </div>
</template>
