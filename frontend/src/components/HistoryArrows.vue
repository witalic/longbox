<script setup lang="ts">
// ‹ › — a tab's Back and Forward, whichever strip the tab is of: a right-click
// on ‹ lists the steps, the nearest first. What they walk is the host's.
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import Icon from './Icon.vue'

const props = defineProps<{ steps: string[]; canBack: boolean; canForward: boolean }>()
const emit = defineEmits<{ back: [steps: number]; forward: [] }>()

const open = ref(false)
const root = ref<HTMLElement | null>(null)
watch(() => props.steps, () => { open.value = false }) // gone back some other way (a key, the mouse): another list
function onDocDown(e: MouseEvent) {
  if (root.value && !root.value.contains(e.target as Node)) open.value = false
}
onMounted(() => document.addEventListener('mousedown', onDocDown))
onBeforeUnmount(() => document.removeEventListener('mousedown', onDocDown))
function jump(n: number) {
  open.value = false
  emit('back', n)
}
</script>

<template>
  <span ref="root" class="hist">
    <button class="iconbtn plain" :disabled="!canBack" title="Back (Alt+←) — right-click for the steps"
            @click="jump(1)" @contextmenu.prevent="open = canBack"><Icon name="back" :size="14" /></button>
    <button class="iconbtn plain" :disabled="!canForward" title="Forward (Alt+→)"
            @click="emit('forward')"><Icon name="forward" :size="14" /></button>
    <div v-if="open" class="menu steps scroll">
      <div class="eyebrow mlabel">BACK</div>
      <div v-for="(s, i) in steps" :key="i" class="item" @click="jump(i + 1)"><span class="v" :title="s">{{ s }}</span></div>
    </div>
  </span>
</template>

<style scoped>
/* the host's own padding is the gutter; the arrows sit just inside it */
.hist { position: relative; display: inline-flex; gap: 2px; flex: none; margin-left: -10px; }
.steps { position: absolute; top: calc(100% + 6px); left: 0; width: 290px; max-height: 340px; overflow: auto; }
</style>
