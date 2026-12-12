<script setup lang="ts">
// What the browser's "pages at the window's height" button opens
// (design/fit-pages-mockup.html): on a site not set up, picking a page; on one
// that is, the pages it fits, its switches and forgetting it.
import { computed } from 'vue'
import Icon from './Icon.vue'
import type { FitSite } from '../fitpages'
import { bindingsFor, keyLabel } from '../keys'

// `note`: what Detect said when it found nothing
const props = defineProps<{ domain: string; site: FitSite | null; count: { fitted: number; matched: number } | null; note: string }>()
const emit = defineEmits<{
  (e: 'pick'): void; (e: 'set', change: Partial<FitSite>): void; (e: 'detect'): void; (e: 'first'): void; (e: 'forget'): void
}>()

const set = computed(() => !!props.site?.selector)
const keysSaid = computed(() => [...bindingsFor('reader.next'), ...bindingsFor('reader.prev')].map(keyLabel).join(' '))
const counted = computed(() => {
  const c = props.count
  if (!props.site?.on) return 'off on this site — its settings are kept'
  if (!c) return 'not on this page'
  const out = c.matched - c.fitted
  return `${c.fitted} page${c.fitted === 1 ? '' : 's'} fit${out ? ` · ${out} image${out === 1 ? '' : 's'} left out as too narrow` : ''}`
})
// a number typed: what it is — or, cleared or not a size, the field shows the setting again
function num(e: Event, key: 'minWidth' | 'offset') {
  const field = e.target as HTMLInputElement
  const typed = field.value.trim()
  const v = Math.round(Number(typed))
  if (typed && Number.isFinite(v) && v >= 0) emit('set', { [key]: v })
  else if (props.site) field.value = String(props.site[key])
}
</script>

<template>
  <div class="fp">
    <div class="band">
      <Icon name="fitheight" :size="16" class="si" :class="{ on: set && site?.on }" />
      <span class="t">Pages at the window's height<small class="hint">{{ set ? `on ${domain}` : "a reader's pages, one window high" }}</small></span>
      <button v-if="set" class="toggle" :class="{ on: site?.on }" role="switch" :aria-checked="site?.on"
              :title="site?.on ? 'Off on this site — its settings are kept' : 'On again on this site'"
              @click="emit('set', { on: !site?.on })"></button>
    </div>
    <div v-if="!set" class="sec">
      <div class="hint say">Show one page, then click it: every image like it on this site is drawn a window high,
        and the reader's keys ({{ keysSaid }}) go from page to page.</div>
      <div class="fpgo"><button class="btn accent" @click="emit('pick')"><Icon name="pick" :size="14" />Pick a page on the screen</button></div>
    </div>
    <template v-else-if="site">
      <div class="sec">
        <div class="eyebrow plbl">THE PAGES</div>
        <div class="fpsel">
          <input class="in small" :value="site.selector" spellcheck="false" title="The page images, as a CSS selector"
                 @change="emit('set', { selector: ($event.target as HTMLInputElement).value.trim() })" />
          <button class="btn small" title="Pick a page on the screen" @click="emit('pick')"><Icon name="pick" :size="12" />Pick again</button>
        </div>
        <div class="hint fpcount" :class="{ good: site.on && count && count.fitted }">{{ counted }}</div>
        <div class="fprow"><span class="fplbl">Leave out images narrower than</span>
          <input class="in small num" type="number" min="0" step="50" :value="site.minWidth" @change="num($event, 'minWidth')" /><span class="meta">px</span></div>
        <div class="fprow"><span class="fplbl">The site's own bar above them</span>
          <input class="in small num" type="number" min="0" step="2" :value="site.offset" @change="num($event, 'offset')" /><span class="meta">px</span>
          <button class="btn small ghost" title="Measure the bar fixed along the top of this page" @click="emit('detect')">Detect</button></div>
        <div v-if="note" class="hint fpcount">{{ note }}</div>
      </div>
      <div class="sec">
        <div class="eyebrow plbl">READING</div>
        <div class="fprow"><span class="fplbl">Stop at each page</span>
          <button class="toggle" :class="{ on: site.focus }" role="switch" :aria-checked="site.focus" @click="emit('set', { focus: !site.focus })"></button></div>
        <div v-if="site.focus" class="fprow sub" title="Settings → Keyboard sets them, for the reader and here">
          <span class="fplbl">The reader's keys go a page</span><span class="meta keys">{{ keysSaid }}</span>
          <button class="toggle" :class="{ on: site.keys }" role="switch" :aria-checked="site.keys" @click="emit('set', { keys: !site.keys })"></button></div>
        <div class="fprow"><span class="fplbl">Open at the first page</span>
          <button class="toggle" :class="{ on: site.autoFocus }" role="switch" :aria-checked="site.autoFocus" @click="emit('set', { autoFocus: !site.autoFocus })"></button></div>
        <div class="fprow"><span class="fplbl">Dim around the page</span>
          <input v-if="site.dim" class="range dimlevel" type="range" min="0" max="100" step="5" :value="site.dimLevel"
                 @change="emit('set', { dimLevel: Number(($event.target as HTMLInputElement).value) })" />
          <span v-if="site.dim" class="meta">{{ site.dimLevel }}%</span>
          <button class="toggle" :class="{ on: site.dim }" role="switch" :aria-checked="site.dim" @click="emit('set', { dim: !site.dim })"></button></div>
        <div v-if="site.dim" class="fprow sub"><span class="fplbl">Fade the pages beside it</span>
          <button class="toggle" :class="{ on: site.dimInactive }" role="switch" :aria-checked="site.dimInactive" @click="emit('set', { dimInactive: !site.dimInactive })"></button></div>
        <div class="fprow" title="Lets the boxes around the pages grow with them; off if the site's layout breaks">
          <span class="fplbl">Free the pages from the site's frames</span>
          <button class="toggle" :class="{ on: site.unclamp }" role="switch" :aria-checked="site.unclamp" @click="emit('set', { unclamp: !site.unclamp })"></button></div>
      </div>
      <div class="lfoot">
        <button class="btn small ghost danger" @click="emit('forget')">Forget this site</button>
        <span class="sp"></span>
        <button v-if="site.on && count?.fitted" class="btn small ghost" @click="emit('first')">To the first page</button>
      </div>
    </template>
  </div>
</template>

<style scoped>
.fp { width: 360px; --edge: var(--sp-5); }
.si { color: var(--tx3); }
.si.on { color: var(--accent); }
.t { flex: 1; min-width: 0; font: 600 var(--fs-body)/1.2 var(--sans); color: var(--tx); }
.t small { display: block; margin-top: 3px; }
.sec { padding: var(--sp-2); }
.sec + .sec { border-top: 1px solid var(--line); }
.plbl { margin: var(--sp-1) 10px var(--sp-2); }
.toggle { border: none; padding: 0; }
.sp { flex: 1; }
.say { padding: 0 10px var(--sp-2); }
.fpgo { padding: var(--sp-1) 10px var(--sp-2); }
.fpsel { display: flex; gap: var(--sp-2); padding: 0 10px; }
.fpsel .in { flex: 1; min-width: 0; font-family: var(--mono); }
.fpcount { padding: var(--sp-1) 10px 0; }
.fpcount.good { color: var(--good); }
.fprow { display: flex; align-items: center; gap: var(--sp-3); height: var(--h-row); padding: 0 10px; }
.fprow.sub { padding-left: var(--sp-7); }
.fplbl { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font: 500 var(--fs-ui)/1.3 var(--sans); color: var(--tx); }
.fprow .num { width: 72px; text-align: right; }
.dimlevel { width: 100px; }
.keys { font-family: var(--mono); }
</style>
