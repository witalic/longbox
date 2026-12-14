<script setup lang="ts">
// A person, or anything named like one: their picture when there is one,
// otherwise their initials on the colour their name has everywhere. `square`:
// a value that is not a person (a tag's face).
import { computed } from 'vue'
import { initials, nameColor } from '../data'

const props = withDefaults(defineProps<{ name: string; size?: 20 | 28 | 40; src?: string; square?: boolean }>(),
  { size: 28, square: false })
const style = computed(() => (props.src
  ? { background: `var(--stand-in) url('${props.src}') center/cover no-repeat` }
  : { background: nameColor(props.name) }))
</script>

<template>
  <span class="av" :class="{ s20: size === 20, s40: size === 40, sq: square }" :style="style"><template v-if="!src">{{ initials(name) }}</template></span>
</template>
