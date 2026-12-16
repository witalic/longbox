<script setup lang="ts">
// One Watch tab's screen, kept alive while the tab is open (as TabHost keeps an
// app tab's): the search on top, the place's page under it — what was scrolled,
// and the feeds loaded, are there when the tab comes back.
import { computed, onActivated, onDeactivated, provide, ref, watch } from 'vue'
import { SHOWN } from '../nav'
import { WATCH_TAB, leftAt, screenKey, type WatchTab } from '../watch'
import WatchMast from './WatchMast.vue'
import WatchHome from '../views/WatchHome.vue'
import WatchList from '../views/WatchList.vue'
import WatchLater from '../views/WatchLater.vue'
import WatchPage from '../views/WatchPage.vue'
import WatchSeries from '../views/WatchSeries.vue'
import WatchSearch from '../views/WatchSearch.vue'
import WatchValue from '../views/WatchValue.vue'

const props = defineProps<{ tab: WatchTab }>()
provide(WATCH_TAB, props.tab)
const shown = ref(true)
provide(SHOWN, shown)
onActivated(() => { shown.value = true })
onDeactivated(() => { shown.value = false })

const key = computed(() => `${screenKey(props.tab.place)}\n${props.tab.turn}`)
// what each scroller was at, for the tab's return — a step's page is another
// page, and what the last one scrolled goes with it
const scrolled = new Map<Element, [number, number]>()
watch(key, () => scrolled.clear(), { flush: 'post' })
// A step away notes where the page was scrolled, and a step back finds it there
// (its feed is there too, WatchFeed). A page come to for the first time starts
// at its top; another entry of the same work leaves its page where it is.
const scroller = ref<HTMLElement | null>(null)
watch(() => props.tab.place, (_now, was) => {
  const el = scroller.value
  if (el) leftAt(was).scroll = el.isConnected ? el.scrollTop : scrolled.get(el)?.[0] ?? 0
})
watch([() => props.tab.place, key], ([now, k], [, was]) => {
  const to = leftAt(now).scroll
  if (scroller.value && (to !== undefined || k !== was || now.kind !== 'watch')) scroller.value.scrollTop = to ?? 0
}, { flush: 'post' })
function onScroll(e: Event) {
  const el = e.target
  if (el instanceof Element) scrolled.set(el, [el.scrollTop, el.scrollLeft])
}
onActivated(() => {
  for (const [el, [top, left]] of scrolled) {
    if (!el.isConnected) {
      scrolled.delete(el)
      continue
    }
    el.scrollTop = top
    el.scrollLeft = left
  }
})
</script>

<template>
  <div class="whost">
    <WatchMast />
    <!-- a step to another page makes it anew: keyed by the page -->
    <div ref="scroller" :key="key" class="wscroll scroll" @scroll.capture="onScroll">
      <WatchHome v-if="tab.place.kind === 'home'" />
      <WatchList v-else-if="tab.place.kind === 'following' || tab.place.kind === 'history' || tab.place.kind === 'favs'" />
      <WatchLater v-else-if="tab.place.kind === 'later'" />
      <WatchSearch v-else-if="tab.place.kind === 'search'" />
      <WatchSeries v-else-if="tab.place.kind === 'series'" />
      <WatchPage v-else-if="tab.place.kind === 'watch'" />
      <WatchValue v-else-if="tab.place.kind === 'value'" />
    </div>
  </div>
</template>

<style scoped>
/* positioned: a hanging panel (the Filters) lies over the page, not in its scroll */
.whost { position: relative; height: 100%; display: flex; flex-direction: column; container-type: inline-size; }
.wscroll { flex: 1; min-height: 0; overflow-y: auto; scrollbar-gutter: stable; }
</style>
