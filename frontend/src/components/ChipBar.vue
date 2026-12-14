<script setup lang="ts">
// The line of chips over a Watch feed (design/watch.md): what it shows, picked
// as on a media site — one line however many there are, the arrows over its
// ends scrolling it, so the first chip stands where the feed starts.
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import Icon from './Icon.vue'

export interface Chip { v: string; label: string }
// `sticky`: it stays over the feed as it scrolls; `lean`: chips as tall as the
// part's own, for a column beside the stage
const props = withDefaults(defineProps<{ chips: (Chip | '|')[]; modelValue: string; sticky?: boolean; lean?: boolean }>(),
  { sticky: false, lean: false })
const emit = defineEmits<{ 'update:modelValue': [v: string] }>()

const row = ref<HTMLElement | null>(null)
const ends = ref({ prev: false, next: false })
function measure() {
  const el = row.value
  if (!el) return
  ends.value = { prev: el.scrollLeft > 4, next: el.scrollLeft + el.clientWidth < el.scrollWidth - 4 }
}
function page(dir: number) {
  row.value?.scrollBy({ left: dir * (row.value.clientWidth * 0.6), behavior: 'smooth' })
}
// the arrows follow the row's room: the chips changing, or the window
let sized: ResizeObserver | null = null
onMounted(() => {
  measure()
  sized = new ResizeObserver(measure)
  if (row.value) sized.observe(row.value)
})
onBeforeUnmount(() => sized?.disconnect())
watch(() => props.chips, () => void nextTick(measure))
</script>

<template>
  <div class="chipbar" :class="{ stuck: sticky, lean }">
    <!-- the row and its arrows, in a box of their own: the arrows lie over the row's ends, never over Filters -->
    <div class="rowbox">
    <div ref="row" class="chiprow" @scroll.passive="measure">
      <template v-for="(c, i) in chips" :key="c === '|' ? `sep${i}` : c.v">
        <span v-if="c === '|'" class="vsep"></span>
        <button v-else class="chip" :class="{ big: !lean, on: c.v === modelValue }" :title="c.label"
                @click="emit('update:modelValue', c.v)"><span class="v">{{ c.label }}</span></button>
      </template>
    </div>
    <span v-if="ends.prev" class="scr prev"><button class="iconbtn plain small" title="The chips before" @click="page(-1)"><Icon name="back" :size="14" /></button></span>
    <span v-if="ends.next" class="scr next"><button class="iconbtn plain small" title="More chips" @click="page(1)"><Icon name="forward" :size="14" /></button></span>
    </div>
    <!-- what acts on the same feed and is not a chip: the Filters -->
    <span v-if="$slots.end" class="end"><slot name="end" /></span>
  </div>
</template>

<style scoped>
.chipbar { display: flex; align-items: center; min-width: 0; height: var(--h-band); }
.rowbox { position: relative; flex: 1; min-width: 0; display: flex; align-items: center; height: 100%; }
.chipbar.stuck { position: sticky; top: 0; z-index: var(--z-sticky); margin-bottom: var(--sp-2); background: var(--bg); }
.chipbar.lean { height: var(--h-ctl); }
.chiprow { flex: 1; min-width: 0; display: flex; align-items: center; gap: var(--sp-3); overflow: hidden; }
.lean .chiprow { gap: var(--sp-2); }
.chiprow > * { flex: none; }
.vsep { width: 1px; height: var(--h-badge); background: var(--line); }
/* the arrows lie over the row's ends, each with the page fading in under it */
.scr { position: absolute; top: 50%; transform: translateY(-50%); display: flex; background: var(--bg); }
.scr::before { content: ''; position: absolute; top: 0; bottom: 0; width: var(--sp-7); pointer-events: none; }
.scr.prev { left: 0; }
.scr.prev::before { left: 100%; background: linear-gradient(90deg, var(--bg), transparent); }
.scr.next { right: 0; }
.end { flex: none; display: flex; margin-left: var(--sp-3); }
.scr.next::before { right: 100%; background: linear-gradient(270deg, var(--bg), transparent); }
</style>
