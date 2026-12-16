<script setup lang="ts">
// A chapter, a strip or a set on the watch page's stage (design/watch.md §5):
// read where it is, a page at a time or as one strip down the box, and gone
// through by its bar, its page number, or to either end. It counts
// as the reader does — begun when opened, read at its last page (or past it) —
// and keeps where it was left, seldom while the pages turn and at once on
// leaving. Opened behind another tab, it counts nothing until it is shown.
import { computed, nextTick, onBeforeUnmount, onDeactivated, onMounted, reactive, ref, watch } from 'vue'
import Icon from './Icon.vue'
import ProgressBar from './ProgressBar.vue'
import { api } from '../api'
import { readerPrefsOf, type Chapter, type Title } from '../data'
import { matches } from '../keys'
import { useShown } from '../nav'
import { markForward, markSeen, setPosition, store } from '../store'

const props = defineProps<{ title: Title; chapter: Chapter }>()
// read past its last page: the next one, if there is
const emit = defineEmits<{ ended: [] }>()

const { shown, whenShown } = useShown()
const prefs = readerPrefsOf(props.title.reader)
const mode = ref<'pages' | 'strip'>(prefs.mode)
const count = computed(() => props.chapter.pages)
const startOf = (c: Chapter) => (c.position > 0 && c.position < c.pages ? Math.floor(c.position) : 0)
const page = ref(startOf(props.chapter))
const src = (i: number) => api.chapterPageSrc(props.title.id, props.chapter.id, i, props.chapter.v)

// opened: begun, and in the history — once it is in front
function opened(t: Title, c: Chapter) {
  whenShown(() => {
    void markForward(t, c.id, 'reading')
    void markSeen(t, c.id)
  })
}
const readThrough = () => whenShown(() => void markForward(props.title, props.chapter.id, 'read'))
watch([page, () => props.chapter.id], ([p]) => {
  if (count.value && p >= count.value - 1) readThrough()
  for (const d of [1, 2]) if (p + d < count.value) new Image().src = src(p + d)
}, { immediate: true })

// where it was left: every half minute at most while reading, and on leaving
const SAVE_MS = 30_000
let saved = { id: props.chapter.id, page: page.value }
let since = Date.now()
function save(t: Title, id: string, at: number) {
  if (saved.id === id && saved.page === at) return
  saved = { id, page: at }
  void setPosition(t, id, at)
}
watch(page, (p) => {
  if (Date.now() - since < SAVE_MS) return
  since = Date.now()
  save(props.title, props.chapter.id, p)
})
watch(() => props.chapter.id, (_id, was) => {
  if (was) save(props.title, was, page.value)
  page.value = startOf(props.chapter)
  saved = { id: props.chapter.id, page: page.value }
  since = Date.now()
  opened(props.title, props.chapter)
  has.clear()
  stripTo(page.value)
})
onMounted(() => {
  opened(props.title, props.chapter)
  stripTo(page.value)
})
onBeforeUnmount(() => save(props.title, props.chapter.id, page.value))
onDeactivated(() => save(props.title, props.chapter.id, page.value))

function next() {
  if (page.value < count.value - 1) goTo(page.value + 1)
  else finish()
}
function prev() {
  if (page.value > 0) goTo(page.value - 1)
}
function finish() {
  readThrough()
  emit('ended')
}
// a press on the stage turns the page: its left third back, the rest on
function onPress(e: MouseEvent) {
  const box = (e.currentTarget as HTMLElement).getBoundingClientRect()
  if (e.clientX - box.left < box.width / 3) prev()
  else next()
}

// the strip: the page is the one at the top of the box — the last, at its end
const strip = ref<HTMLElement | null>(null)
function onStripScroll() {
  const el = strip.value
  if (!el || target >= 0) return
  if (el.scrollTop >= el.scrollHeight - el.clientHeight - 40) {
    page.value = count.value - 1
    return
  }
  const imgs = [...el.querySelectorAll<HTMLElement>('img')]
  const top = el.getBoundingClientRect().top + 8
  const at = imgs.findIndex((img) => img.getBoundingClientRect().bottom > top)
  if (at >= 0) page.value = at
}
// To a page of the strip: the strip alone scrolls, never the page around it. A
// page not read yet holds a place of a page's height, so only those near the one
// asked for are read — and each that comes in above it moves it, so it is found
// again until it is there, or the hand takes over.
const has = reactive(new Set<number>())
let target = -1
function stripTo(i: number) {
  if (mode.value !== 'strip') return
  target = i
  void nextTick(anchor)
}
function anchor() {
  const el = strip.value
  const img = el?.querySelectorAll<HTMLElement>('img')[target]
  if (!el || !img) return
  el.scrollTop += img.getBoundingClientRect().top - el.getBoundingClientRect().top
  if (has.has(target)) target = -1
}
function onStripLoad(i: number) {
  has.add(i)
  if (target >= 0 && i <= target) void nextTick(anchor)
}
const letGo = () => { target = -1 }
watch(mode, () => {
  has.clear() // the strip is drawn anew
  stripTo(page.value)
})

// ---- through the pages ----
function goTo(i: number) {
  page.value = Math.max(0, Math.min(count.value - 1, i))
  stripTo(page.value)
}
// the number typed: gone to on Enter, or on leaving the field
function typed(e: Event) {
  const field = e.target as HTMLInputElement
  const n = parseInt(field.value, 10)
  if (n && n !== page.value + 1) goTo(n - 1)
  field.value = String(page.value + 1)
}
// the bar: pointed at, it says the page; pressed, or dragged and let go of, it goes there
const over = ref(-1)
let dragging = false
function pageAt(e: PointerEvent): number {
  const r = (e.currentTarget as HTMLElement).getBoundingClientRect()
  return Math.max(0, Math.min(count.value - 1, Math.floor(((e.clientX - r.left) / r.width) * count.value)))
}
function onBar(e: PointerEvent) {
  over.value = pageAt(e)
  if (e.type === 'pointerdown') {
    dragging = true
    ;(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId)
  } else if (e.type === 'pointerup' && dragging) {
    dragging = false
    goTo(over.value)
  }
}
function offBar() {
  over.value = -1
  dragging = false
}

// the reader's own keys, while this stage is the one in front
function onKey(e: KeyboardEvent) {
  if (!shown.value || store.view !== 'watch') return
  const tag = (e.target as HTMLElement | null)?.tagName
  if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return
  if (e.key === 'Home' || e.key === 'End') {
    e.preventDefault()
    goTo(e.key === 'Home' ? 0 : count.value - 1)
  } else if (mode.value === 'pages' && matches('reader.next', e)) { e.preventDefault(); next() }
  else if (mode.value === 'pages' && matches('reader.prev', e)) { e.preventDefault(); prev() }
}
onMounted(() => window.addEventListener('keydown', onKey))
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))

const box = ref<HTMLElement | null>(null)
const full = () => void (document.fullscreenElement ? document.exitFullscreen() : box.value?.requestFullscreen())
</script>

<template>
  <div ref="box" class="pstage">
    <div v-if="mode === 'pages'" class="leaf" @click="onPress">
      <img v-if="count" :key="`${chapter.id}-${page}`" :src="src(page)" alt="" />
    </div>
    <div v-else ref="strip" class="striped scroll" @scroll.passive="onStripScroll" @wheel.passive="letGo"
         @pointerdown="letGo">
      <img v-for="i in count" :key="`${chapter.id}-${i}`" :src="src(i - 1)" :loading="Math.abs(i - 1 - page) <= 2 ? 'eager' : 'lazy'"
           :class="{ held: !has.has(i - 1) }" :style="{ width: `min(100%, ${prefs.width}px)` }" alt="" @load="onStripLoad(i - 1)"
           @error="onStripLoad(i - 1)" />
      <button class="btn accent past" @click="finish">Next</button>
    </div>
    <div class="ctl">
      <div class="seek" role="slider" aria-label="Page" :aria-valuenow="page + 1" aria-valuemin="1" :aria-valuemax="count"
           @pointerdown="onBar" @pointermove="onBar" @pointerup="onBar" @pointercancel="offBar" @pointerleave="offBar">
        <ProgressBar class="media" :done="page + 1" :total="count" wide />
        <span v-if="over >= 0" class="badge media tip" :style="{ left: `${((over + 0.5) / count) * 100}%` }">{{ over + 1 }}</span>
      </div>
      <div class="crow">
        <button class="iconbtn media small" title="First page (Home)" :disabled="page <= 0" @click="goTo(0)"><Icon name="first" :size="14" /></button>
        <button class="iconbtn media small" title="Previous page" :disabled="page <= 0" @click="prev"><Icon name="back" :size="14" /></button>
        <button class="iconbtn media small" title="Next page" @click="next"><Icon name="forward" :size="14" /></button>
        <button class="iconbtn media small" title="Last page (End)" :disabled="page >= count - 1" @click="goTo(count - 1)"><Icon name="last" :size="14" /></button>
        <input class="in small mono pageno" :value="page + 1" inputmode="numeric" title="Go to a page: its number, and Enter" aria-label="Page"
               @focus="($event.target as HTMLInputElement).select()" @keydown.enter="typed($event); ($event.target as HTMLInputElement).blur()" @change="typed" />
        <span class="meta at">/ {{ count }}</span>
        <span class="grow"></span>
        <div class="seg small">
          <button class="opt" :class="{ on: mode === 'pages' }" title="A page at a time" @click="mode = 'pages'">Pages</button>
          <button class="opt" :class="{ on: mode === 'strip' }" title="One strip down the stage" @click="mode = 'strip'">Strip</button>
        </div>
        <button class="iconbtn media small" title="Full screen" @click="full"><Icon name="expand" :size="14" /></button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.pstage { position: relative; display: flex; flex-direction: column; height: 100%; background: var(--letterbox); }
.leaf { flex: 1; min-height: 0; display: flex; align-items: center; justify-content: center; padding-bottom: var(--h-band); cursor: pointer; }
.leaf img { max-width: 100%; max-height: 100%; object-fit: contain; display: block; }
.striped { flex: 1; min-height: 0; overflow-y: auto; display: flex; flex-direction: column; align-items: center; padding-bottom: var(--h-band); }
.striped img { display: block; flex: none; }
.striped img.held { min-height: 100%; }
.past { margin: var(--sp-6) 0; }
.ctl { position: absolute; left: 0; right: 0; bottom: 0; display: flex; flex-direction: column; gap: var(--sp-2);
  padding: var(--sp-3) var(--sp-4) var(--sp-2); background: linear-gradient(transparent, var(--shade)); color: var(--on-media); }
.crow { display: flex; align-items: center; gap: var(--sp-1); }
.at { color: var(--on-media); }
.pageno { width: 52px; margin-left: var(--sp-2); text-align: center; }
/* the bar is thin, what is pressed is not */
.seek { position: relative; padding: var(--sp-2) 0; margin: calc(-1 * var(--sp-2)) 0; cursor: pointer; touch-action: none; }
.tip { position: absolute; bottom: 100%; transform: translateX(-50%); pointer-events: none; }
.grow { flex: 1; }
</style>
