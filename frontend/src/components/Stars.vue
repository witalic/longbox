<script setup lang="ts">
// A rating, in --warn; a favourite is another mark (the star toggle, in --fav).
import Icon from './Icon.vue'
const props = withDefaults(defineProps<{ value: number; size?: number; interactive?: boolean; boxed?: boolean }>(), {
  size: 12, interactive: false, boxed: false, // boxed: a track of its own, in a row of buttons
})
const emit = defineEmits<{ (e: 'set', v: number): void }>()
</script>

<template>
  <span class="stars" :class="{ set: props.interactive, 'seg rate': props.boxed }">
    <span v-for="i in 5" :key="i" :class="{ on: i <= props.value }" @click.stop="props.interactive && emit('set', i)">
      <Icon name="star" :size="props.size" :fill="i <= props.value ? 'currentColor' : 'none'" />
    </span>
  </span>
</template>

<style scoped>
.stars { display: inline-flex; gap: 1px; color: var(--tx3); }
.stars > span { display: flex; }
.stars .on { color: var(--warn); }
.stars.set > span { cursor: pointer; }
.stars.set > span:hover { transform: scale(1.12); }
</style>
