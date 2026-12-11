<script setup lang="ts">
// Library with linked faceted filters in a RIGHT sidebar. Every facet block has
// a FIXED height with its own scroll and an always-available type-to-filter box,
// so the layout never jumps: rows keep a stable (global) order, values with
// matches come first, zero-count ones sink to the end and dim. The results
// column scrolls independently and is paginated in the footer bar (page memory
// survives view switches). Middle-click opens a title's tab in the background.
import { computed, ref, watch } from 'vue'
import BulkEdit from '../components/BulkEdit.vue'
import EmptyState from '../components/EmptyState.vue'
import FilterBlock from '../components/FilterBlock.vue'
import HistoryNav from '../components/HistoryNav.vue'
import Icon from '../components/Icon.vue'
import Pager from '../components/Pager.vue'
import TitleControls from '../components/TitleControls.vue'
import TitleGrid from '../components/TitleGrid.vue'
import { startNewTitle } from '../browser'
import { usePages, usePicking } from '../listing'
import { readLocalOne, writeLocalOne } from '../local'
import { useTab, type LibraryPlace } from '../nav'
import { opening, resetFilters, store } from '../store'

// this tab's own selection — the one the library shows while the tab is in front
const place = useTab().place as LibraryPlace
const lib = place.sel

// the filter block can hide (a preference shared with the browse view)
const fsideOpen = ref(readLocalOne('lb.fside', ['0', '1'] as const, '1') === '1')
watch(fsideOpen, (v) => writeLocalOne('lb.fside', v ? '1' : '0'))
const results = computed(() => store.titles)
const pages = usePages(() => results.value, () => place)
const picking = usePicking(() => results.value)
const lmainEl = ref<HTMLElement | null>(null)
function goPage(v: number) {
  pages.go(v)
  lmainEl.value?.scrollTo({ top: 0 })
}
// a changed selection (or density) starts from page 1
watch(
  () => JSON.stringify([lib.search, lib.progress, lib.favOnly, lib.minRating, lib.sort,
                        lib.shelf, lib.include, lib.exclude, lib.density]),
  () => goPage(1),
)
</script>

<template>
  <div class="lib">
    <div class="lmaincol">
    <div class="band">
        <HistoryNav />
        <h1 class="h1">Library</h1>
        <span class="count">{{ results.length }} of {{ store.total }} titles</span>
        <TitleControls v-model:filters="fsideOpen" :sel="lib" :picking="picking" :found="results.length">
          <template #menu="{ close }">
            <button class="item" @click="close(); startNewTitle()"><Icon name="plus" :size="14" />Add title</button>
          </template>
        </TitleControls>
    </div>
    <div ref="lmainEl" class="lmain scroll">
      <!-- LOADING: a big vault takes a moment to compose — show its shape, not a blank page -->
      <div v-if="(store.loading || opening.active) && !results.length" class="skel"
           :class="lib.density === 'grid' ? 'tiles skelgrid' : 'skelrows'">
        <div v-if="opening.active" class="meta skelnote">
          reading the library{{ opening.total ? ` — ${opening.done} of ${opening.total} titles` : '…' }}
        </div>
        <div v-for="i in (lib.density === 'grid' ? 18 : 9)" :key="i" class="skelitem" />
      </div>

      <!-- EMPTY -->
      <EmptyState v-else-if="!results.length && store.total === 0" title="Your library is empty">
        Add your first title to get started.
        <template #actions><button class="btn accent" @click="startNewTitle()"><Icon name="plus" :size="14" />Add title</button></template>
      </EmptyState>
      <EmptyState v-else-if="!results.length" title="No titles match these filters">
        <template #actions><button class="btn ghost" @click="resetFilters()">Clear filters</button></template>
      </EmptyState>

      <TitleGrid v-else :titles="pages.titles" :density="lib.density" :picking="picking" />

    </div>
    <div class="lfoot">
      <span class="meta">{{ pages.range }}</span>
      <div style="flex:1"></div>
      <Pager :page="pages.page" :pages="pages.total" @go="goPage" />
    </div>
    </div>

    <BulkEdit v-if="picking.on && picking.editing" :ids="picking.ids" @close="picking.editing = false" @applied="picking.done" />
    <FilterBlock v-else-if="fsideOpen" @close="fsideOpen = false" />
  </div>
</template>

<style scoped>
.lib { display: flex; height: 100%; overflow: hidden; position: relative; }

.lmaincol { flex: 1; min-width: 0; display: flex; flex-direction: column; }

/* results column */
.lmain { flex: 1; min-width: 0; min-height: 0; overflow-y: auto; }
/* footer + pager styles are GLOBAL (styles.css — the chrome line grid) */

/* loading state: placeholders in the shape of the density that is coming */
.skel { padding: 20px 24px 24px; }
.skelnote { grid-column: 1 / -1; padding-bottom: 4px; }
.skelgrid { --tile: var(--tile-m); }
.skelgrid .skelitem { aspect-ratio: 2 / 3; border-radius: var(--r-ctl); }
.skelrows { display: flex; flex-direction: column; gap: 8px; }
.skelrows .skelitem { height: 64px; border-radius: var(--r-box); }
.skelitem {
  background: linear-gradient(90deg, var(--panel) 25%, var(--hover) 50%, var(--panel) 75%) 0 0 / 300% 100%;
  animation: skelsweep 1.4s ease-in-out infinite;
}
@keyframes skelsweep { to { background-position: -300% 0; } }
@media (prefers-reduced-motion: reduce) { .skelitem { animation: none; } }
</style>
