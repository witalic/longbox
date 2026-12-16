<script setup lang="ts">
// A Watch feed (design/watch.md): cards that keep coming. The first page comes
// with the feed, the next whenever its end is within a screen of being seen —
// stand-in cards hold the place meanwhile — and a change of what it lists
// (`what`) starts it over. Come back to by a step (Back, Forward), it is the feed
// that was left, as far as it had come.
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import ClipTile from './ClipTile.vue'
import EmptyState from './EmptyState.vue'
import { cacheCards, store } from '../store'
import { useShown } from '../nav'
import { leftAt, useWatchTab } from '../watch'
import type { WatchFeed, WatchItem } from '../data'

const props = withDefaults(defineProps<{
  load: (cursor: string) => Promise<WatchFeed>
  what: string // what the feed lists: when it changes, the feed starts over
  layout?: 'grid' | 'rows' | 'side'
  group?: (item: WatchItem) => string
  snip?: boolean
  end?: string
  emptyTitle?: string // what an empty feed says, its `empty` slot why, its `actions` what to do
  emptyIcon?: string
}>(), { layout: 'grid', group: undefined, snip: false, end: '', emptyTitle: 'Nothing here yet', emptyIcon: undefined })
const emit = defineEmits<{ loaded: [feed: WatchFeed] }>()

const items = ref<WatchItem[]>([])
const next = ref('')
const busy = ref(false)
const done = ref(false)
let run = 0 // a later start makes an earlier answer stale
const tab = useWatchTab()
let first: WatchFeed | null = null

const keyOf = (i: WatchItem) => `${i.entry.titleId}/${i.entry.id}`
async function more(fresh = false) {
  if ((busy.value || done.value) && !fresh) return
  const mine = fresh ? ++run : run
  const [place, what] = [tab.place, props.what]
  busy.value = true
  try {
    const feed = await props.load(fresh ? '' : next.value)
    if (mine !== run) return
    cacheCards(feed.titles)
    const held = new Set(fresh ? [] : items.value.map(keyOf))
    const came = feed.items.filter((i) => !held.has(keyOf(i)))
    items.value = fresh ? came : [...items.value, ...came]
    next.value = feed.next
    done.value = !feed.next
    if (fresh) emit('loaded', first = feed)
    leftAt(place).page.feed = { what, first: first ?? feed, items: items.value, next: next.value, done: done.value }
  } catch (e) {
    if (mine !== run) return
    store.error = e instanceof Error ? e.message : String(e)
    done.value = true
  } finally {
    if (mine === run) {
      busy.value = false
      void nextTick(checkEnd)
    }
  }
}
// what was shown stays until what replaces it comes: a feed emptied first
// shortens the page under the reader, and the scroll falls with it
watch(() => props.what, (what) => {
  const was = leftAt(tab.place).page.feed
  if (was?.what !== what) {
    done.value = false
    void more(true)
    return
  }
  run++
  busy.value = false
  first = was.first
  items.value = was.items
  next.value = was.next
  done.value = was.done
  emit('loaded', was.first)
}, { immediate: true })

// The end within a screen of being seen: the next page. Asked when the end
// comes into the scrolling box's sight, and again after every page — a page
// that does not fill the box leaves its end in sight, and nothing else would.
const sentinel = ref<HTMLElement | null>(null)
let seen: IntersectionObserver | null = null
function checkEnd() {
  const end = sentinel.value
  const box = end?.closest('.wscroll')
  if (!end || !box || done.value || busy.value || !end.isConnected) return
  if (end.getBoundingClientRect().top < box.getBoundingClientRect().bottom + box.clientHeight) void more()
}
onMounted(() => {
  const box = sentinel.value?.closest('.wscroll') ?? null
  seen = new IntersectionObserver((hits) => { if (hits.some((h) => h.isIntersecting)) checkEnd() },
    { root: box, rootMargin: `0px 0px ${box?.clientHeight ?? 800}px 0px` })
  if (sentinel.value) seen.observe(sentinel.value)
})
onBeforeUnmount(() => seen?.disconnect())
const { whenShown } = useShown()
watch(() => props.what, () => whenShown(() => void nextTick(checkEnd)))

// History by day, Following by when it came: a heading where the group changes.
// A title gone from the window (deleted) takes its cards with it.
const rows = computed(() => {
  const out: ({ head: string; key: string } | { item: WatchItem; key: string })[] = []
  let last = ''
  for (const item of items.value) {
    if (!store.cards[item.entry.titleId]) continue
    const g = props.group?.(item) ?? ''
    if (g && g !== last) out.push({ head: g, key: `h:${g}:${out.length}` })
    last = g
    out.push({ item, key: keyOf(item) })
  }
  return out
})
const size = computed(() => (props.layout === 'rows' ? 'beside' : props.layout === 'side' ? 'small' : ''))
const stand = computed(() => (props.layout === 'grid' ? 4 : 2))
const descOf = (item: WatchItem) => (props.snip ? (store.cards[item.entry.titleId]?.tags ?? []).join(' · ') : '')
</script>

<template>
  <div class="wfeed">
    <div class="feed" :class="layout">
      <template v-for="r in rows" :key="r.key">
        <div v-if="'head' in r" class="ghead">{{ r.head }}</div>
        <ClipTile v-else :item="r.item" :title="store.cards[r.item.entry.titleId]" :size="size" :snip="descOf(r.item)" />
      </template>
      <template v-if="!done">
        <div v-for="n in stand" :key="`s${n}`" class="tile clip stand" :class="[size && 'beside', size]">
          <div class="cover"></div>
          <div class="sk"><span></span><span></span><span></span></div>
        </div>
      </template>
      <div ref="sentinel" class="sentinel"></div>
    </div>
    <EmptyState v-if="done && !rows.length && !busy" :inset="layout === 'side'" :icon="emptyIcon" :title="emptyTitle">
      <slot name="empty" />
      <template v-if="$slots.actions" #actions><slot name="actions" /></template>
    </EmptyState>
    <div v-else-if="done && end" class="feedend hint">{{ end }}</div>
  </div>
</template>

<style scoped>
.feed.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 420px), 1fr)); gap: var(--sp-7) var(--sp-5); }
.feed.rows { display: flex; flex-direction: column; gap: var(--sp-5); }
.feed.side { display: flex; flex-direction: column; gap: var(--sp-4); }
.ghead { grid-column: 1 / -1; margin: var(--sp-4) 0 calc(-1 * var(--sp-3)); }
.feed.rows .ghead { margin: var(--sp-5) 0 0; }
.ghead:first-child { margin-top: 0; }
.sentinel { grid-column: 1 / -1; height: 1px; }
/* the stand-ins hold the place of the next page */
.stand .cover { background: var(--stand-in); animation: pulse 1.4s ease-in-out infinite; }
.sk { display: flex; flex-direction: column; gap: var(--sp-2); flex: 1; padding-top: var(--sp-1); }
.sk span { display: block; height: 10px; border-radius: var(--r-in); background: var(--stand-in); animation: pulse 1.4s ease-in-out infinite; }
.sk span:nth-child(1) { width: 90%; }
.sk span:nth-child(2) { width: 60%; }
.sk span:nth-child(3) { width: 40%; }
@keyframes pulse { 50% { opacity: .5; } }
.feedend { padding: var(--sp-6) 0 0; text-align: center; }
</style>
