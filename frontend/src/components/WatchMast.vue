<script setup lang="ts">
// The top of every Watch screen (design/watch.md): the tab's Back and Forward,
// and the search in the middle. Focused it offers the last searches; as you type, the search itself,
// then the values (each to its page) and the works whose names hold what was
// typed. Enter opens the answer as a step in the tab.
import { computed, nextTick, ref, watch } from 'vue'
import HistoryArrows from './HistoryArrows.vue'
import Icon from './Icon.vue'
import { api } from '../api'
import { usePopover } from '../popover'
import { store } from '../store'
import { goWatch, scopeName, scopeOf, useWatchTab, watchBack, watchForward, watchPlaceLabel } from '../watch'
import { valueKind } from '../watchcards'
import type { WatchSuggest } from '../data'

const tab = useWatchTab()
const asked = computed(() => (tab.place.kind === 'search' ? tab.place.q : ''))
const q = ref(asked.value)
watch(asked, (v) => { q.value = v })

const { open, root, panel, pos, place, show, close } = usePopover(() => root.value?.offsetWidth ?? 480)
const offer = ref<WatchSuggest>({ values: [], series: [], recent: [] })
let due: number | undefined
let ask = 0
function suggest() {
  window.clearTimeout(due)
  due = window.setTimeout(async () => {
    const mine = ++ask
    try {
      const got = await api.watchSuggest(q.value)
      if (mine === ask) {
        offer.value = got
        void nextTick(place) // as tall as what it offers now
      }
    } catch { /* the field stays a field: nothing offered */ }
  }, 120)
}
// the suggestions open with the field, and again on a click or a key after a pick
function focus() {
  if (!open.value) void show()
  suggest()
}
watch(q, () => { if (open.value) suggest() })

// a search keeps to the page it is asked from (a tag's, an author's, Home under
// its filters), unless it is asked of everything
const within = computed(() => scopeName(scopeOf(tab.place).sel))
// each in this tab, or — middle-clicked — in a new one behind
function search(text = q.value, background = false, everywhere = false) {
  const v = text.trim()
  if (!v) return
  close()
  if (!background) q.value = v
  void api.watchSearched(v).catch(() => { /* a search not remembered is still run */ })
  goWatch({ kind: 'search', q: v, ...(everywhere ? { chip: '' } : scopeOf(tab.place)) }, background, tab)
}
function series(id: string, background = false) {
  close()
  goWatch({ kind: 'series', title: id }, background, tab)
}
// a person or a tag offered: its page — in this tab, or a new one behind
function value(field: string, v: string, background = false) {
  close()
  goWatch({ kind: 'value', field, value: v, chip: '' }, background, tab)
}
const kindOf = (id: string) => valueKind(id, store.fields.find((f) => f.id === id)?.label)
const typed = computed(() => q.value.trim())
const steps = computed(() => [...tab.back].reverse().map(watchPlaceLabel))
const shows = computed(() => open.value && (typed.value || offer.value.recent.length))
</script>

<template>
  <div class="mast">
    <HistoryArrows :steps="steps" :can-back="!!tab.back.length" :can-forward="!!tab.forward.length"
                   @back="watchBack" @forward="watchForward()" />
    <div ref="root" class="inbox big find">
      <Icon name="search" :size="16" />
      <input v-model="q" class="in" :placeholder="within ? `Search in ${within}…` : 'Search episodes, chapters, series, people, tags…'" autocomplete="off"
             spellcheck="false" @focus="focus" @click="focus" @input="!open && focus()" @keydown.enter.prevent="search()" @keydown.esc="close()" />
      <button v-if="q" class="iconbtn inline" title="Clear" @click="q = ''"><Icon name="x" :size="12" /></button>
      <button class="go" title="Search (Enter)" @click="search()"><Icon name="search" :size="18" /></button>
    </div>
    <Teleport to="body">
      <div v-if="shows" ref="panel" class="menu suggest"
           :style="{ width: `${root?.offsetWidth ?? 480}px`, left: `${pos.left}px`, top: `${pos.top}px` }">
        <template v-if="!typed">
          <div class="mlabel eyebrow">Recent</div>
          <button v-for="r in offer.recent" :key="r" class="item" @click="search(r)" @mousedown.middle.prevent="search(r, true)">
            <Icon name="clock" :size="14" /><span class="v">{{ r }}</span>
          </button>
        </template>
        <template v-else>
          <button class="item" @click="search()" @mousedown.middle.prevent="search(undefined, true)">
            <Icon name="search" :size="14" /><span class="v">{{ typed }}</span><span class="hint">{{ within ? `in ${within} · Enter` : 'Enter' }}</span>
          </button>
          <button v-if="within" class="item" @click="search(undefined, false, true)" @mousedown.middle.prevent="search(undefined, true, true)">
            <Icon name="search" :size="14" /><span class="v">{{ typed }}</span><span class="hint">everywhere</span>
          </button>
          <div v-if="offer.values.length" class="sep"></div>
          <button v-for="v in offer.values" :key="`${v.field}:${v.value}`" class="item" title="Its page — middle-click for a new tab"
                  @click="value(v.field, v.value)" @mousedown.middle.prevent="value(v.field, v.value, true)">
            <Icon :name="v.field === 'authors' ? 'authors' : 'tag'" :size="14" />
            <span class="v">{{ v.value }}</span><span class="hint">{{ kindOf(v.field) }} · {{ v.n }}</span>
          </button>
          <div v-if="offer.series.length" class="sep"></div>
          <button v-for="s in offer.series" :key="s.id" class="item" @click="series(s.id)" @mousedown.middle.prevent="series(s.id, true)">
            <Icon name="list" :size="14" /><span class="v">{{ s.title }}</span><span class="hint">{{ s.type }}</span>
          </button>
        </template>
      </div>
    </Teleport>
  </div>
</template>

<style scoped>
/* the search in the middle of the top, as a media site has it: the first thing in
   sight — Back and Forward at the page's edge, not moving it off the middle */
.mast { display: grid; grid-template-columns: 1fr minmax(0, 720px) 1fr; align-items: center; gap: var(--sp-4); flex: none;
  padding: var(--sp-4) var(--edge) var(--sp-3); }
.suggest { position: fixed; }
.suggest .item .hint { margin-left: auto; flex: none; }
</style>
