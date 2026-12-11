<script setup lang="ts">
// What a value wears in a list of values, at 20px: a person their face, any
// other value its colour, as their tabs wear them (TabFace.vue).
import Avatar from './Avatar.vue'
import { hueFor } from '../data'

defineProps<{ field: string; value: string }>()
</script>

<template>
  <Avatar v-if="field === 'authors'" :name="value" :size="20" />
  <span v-else class="vmark"><span class="dot" :style="{ background: hueFor(value) }"></span></span>
</template>

<style scoped>
.vmark { width: 20px; height: 20px; flex: none; display: inline-flex; align-items: center; justify-content: center; }
.dot { width: 9px; height: 9px; border-radius: 50%; }
</style>
