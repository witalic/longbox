<script setup lang="ts">
// The titlebar's strip of tabs, the app's or the web's (striptabs.ts;
// design/tab-strip-many-mockup.html, A). The library tab, the draft and the
// pinned tabs stay docked at its left; the rest share its width down to
// TAB_MIN, and past that they scroll. Toward an edge with more behind it they
// dissolve, and the edge says how many. Everything a tab can do is also in its
// right-click menu, so no width takes it away.
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import Icon from './Icon.vue'
import TabCard from './TabCard.vue'
import TabIcon from './TabIcon.vue'
import { browser, newTab, reopenClosedTab, toggleTabMute } from '../browser'
import { confirmDiscard, discardDraft } from '../draft'
import { newLibraryTab, showDraft } from '../nav'
import { PAGE_PRESS } from '../popover'
import {
  closeStripTab, closeStripTabs, draftTab, duplicatePage, moveStripTab, onDraft, pinStripTab,
  showStripTab, stripMode, stripTabs, type Tab,
} from '../striptabs'
import { newWatchTab } from '../watch'
import { putToSleep } from '../tabsleep'
import { TAB_GAP, TAB_MAX, tabWidth } from '../tabstrip'

const tabs = computed(() => stripTabs.value)
const docked = computed(() => tabs.value.filter((t) => t.home || t.pinned))
const flowing = computed(() => tabs.value.filter((t) => !t.home && !t.pinned))
const playing = (t: Tab) => !!t.web?.audible && !t.web.muted

// The "+" opens a new tab OF THE WORLD the strip belongs to: a page on the
// homepage in the web's, Home in Watch's, a fresh library tab in the app's.
function newStripTab() {
  if (stripMode.value === 'web') newTab()
  else if (stripMode.value === 'watch') newWatchTab()
  else newLibraryTab()
}
async function closeDraft() {
  if (await confirmDiscard()) discardDraft()
}

// ---- how wide the tabs are (tabstrip.ts) ----
const stripEl = ref<HTMLElement | null>(null)
const dockEl = ref<HTMLElement | null>(null)
const flowEl = ref<HTMLElement | null>(null) // what scrolls
const plusEl = ref<HTMLElement | null>(null)
const width = ref(TAB_MAX)
// Closing tabs one after another with the pointer: while it stays on the strip
// the strip HOLDS — the tabs keep their width, nothing slides, the strip does not
// go after the tab now in front — and the tab after the closed one comes to where
// it stood, so the next × is right under the pointer. The last one closed, the
// rest stay where they are and the room is at the end, as Chrome leaves it: the
// strip never moves its tabs off its start. Leaving the strip, a new tab or
// another window width lets it go.
const held = ref<number | null>(null)
const pad = ref(0) // room past the end the strip has not, to hold the tabs in place
function release() {
  if (held.value === null) return
  held.value = null
  pad.value = 0
  void nextTick(reveal)
}
function layout() {
  if (!stripEl.value || !dockEl.value || !plusEl.value) return
  const room = stripEl.value.clientWidth - dockEl.value.offsetWidth - plusEl.value.offsetWidth - TAB_GAP
  width.value = tabWidth(room, flowing.value.length, held.value)
  void nextTick(measure)
}
const cardOf = (id: string) => flowEl.value?.querySelector<HTMLElement>(`[data-tab-id="${id}"]`)
async function closeFromStrip(t: Tab) {
  if (t.home) return
  held.value = width.value
  const i = flowing.value.findIndex((x) => x.id === t.id)
  const beside = flowing.value[i + 1] ?? flowing.value[i - 1]
  const stood = cardOf(t.id)?.getBoundingClientRect().right
  await closeStripTab(t)
  await nextTick()
  const el = flowEl.value
  const card = beside && cardOf(beside.id)
  if (held.value === null || stood === undefined || !el || !card || flowing.value.some((x) => x.id === t.id)) return
  // how far the strip has to go for its × to stand there
  const to = el.scrollLeft + card.getBoundingClientRect().right - stood
  pad.value += Math.max(0, to - (el.scrollWidth - el.clientWidth))
  await nextTick()
  el.scrollLeft = Math.max(0, to)
}
watch(() => tabs.value.length, (n, was) => { if (n > was) release() })
watch(() => [tabs.value.length, docked.value.map((t) => t.label).join(), stripMode.value, draftTab.value, held.value],
      () => void nextTick(layout))

// ---- where the strip goes on, and by how many ----
const EDGE = 30 // under an edge's dissolve, what is left of a tab cannot be read
const past = reactive({
  left: { more: false, n: 0, playing: false },
  right: { more: false, n: 0, playing: false },
})
function measure() {
  const el = flowEl.value
  if (!el) return
  const from = el.scrollLeft
  const to = from + el.clientWidth
  const out: Record<'left' | 'right', string[]> = { left: [], right: [] }
  for (const card of el.querySelectorAll<HTMLElement>('.tab:not(.tabslide-leave-active)')) {
    const mid = card.offsetLeft + card.offsetWidth / 2
    if (mid < from + EDGE) out.left.push(card.dataset.tabId ?? '')
    else if (mid > to - EDGE) out.right.push(card.dataset.tabId ?? '')
  }
  const loud = new Set(flowing.value.filter(playing).map((t) => t.id))
  for (const side of ['left', 'right'] as const) {
    const more = side === 'left' ? from > 2 : to < el.scrollWidth - 2
    past[side] = { more, n: more ? out[side].length : 0, playing: more && out[side].some((id) => loud.has(id)) }
  }
}
watch(() => flowing.value.map((t) => `${t.id}${playing(t) ? '!' : ''}`).join(), () => void nextTick(measure))
function pageThrough(dir: -1 | 1) {
  const el = flowEl.value
  el?.scrollBy({ left: dir * Math.max(120, el.clientWidth - 160), behavior: 'smooth' })
}
function onWheel(e: WheelEvent) {
  ;(e.currentTarget as HTMLElement).scrollBy({ left: e.deltaY + e.deltaX })
}

// The tab that comes to the front comes into sight — and again once it has its
// width: a tab opens from nothing, and nothing is in sight anywhere.
function reveal() {
  stripEl.value?.querySelector('.tab.on')?.scrollIntoView({ inline: 'nearest', block: 'nearest' })
}
function onSettled(e: TransitionEvent) {
  if (held.value === null && e.propertyName === 'width' && (e.target as HTMLElement).matches('.tab.on')) reveal()
  measure()
}
watch(() => [stripMode.value, tabs.value.find((t) => t.on)?.id], () => { if (held.value === null) void nextTick(reveal) })
watch(stripMode, release)

let sizes: ResizeObserver | null = null
onMounted(() => {
  sizes = new ResizeObserver(layout)
  // the dock too: a tab pinned takes its room only as it grows into it
  for (const el of [stripEl.value, dockEl.value]) if (el) sizes.observe(el)
  window.addEventListener('resize', release)
  reveal()
})
onBeforeUnmount(() => {
  sizes?.disconnect()
  window.removeEventListener('resize', release)
})

// ---- a tab's own menu ----
const menu = ref<{ tab: Tab; left: number; top: number } | null>(null)
const menuEl = ref<HTMLElement | null>(null)
async function openMenu(t: Tab, e: MouseEvent) {
  menu.value = { tab: t, left: e.clientX, top: e.clientY }
  await nextTick()
  const el = menuEl.value
  if (!el || !menu.value) return
  menu.value.left = Math.max(8, Math.min(e.clientX, window.innerWidth - el.offsetWidth - 8))
  menu.value.top = Math.max(8, Math.min(e.clientY, window.innerHeight - el.offsetHeight - 8))
}
function shut() { menu.value = null }
function onPress(e: MouseEvent) {
  if (!menuEl.value?.contains(e.target as Node)) shut()
}
function onKey(e: KeyboardEvent) {
  if (e.key === 'Escape') shut()
}
onMounted(() => {
  document.addEventListener('mousedown', onPress)
  document.addEventListener('keydown', onKey)
  for (const ev of [PAGE_PRESS, 'resize', 'blur']) window.addEventListener(ev, shut)
})
onBeforeUnmount(() => {
  document.removeEventListener('mousedown', onPress)
  document.removeEventListener('keydown', onKey)
  for (const ev of [PAGE_PRESS, 'resize', 'blur']) window.removeEventListener(ev, shut)
})
// what closes with "the others" and "to the right": never the library tab, never a pinned one
const others = (t: Tab) => flowing.value.filter((x) => x.id !== t.id)
const toTheRight = (t: Tab) => flowing.value.slice(flowing.value.findIndex((x) => x.id === t.id) + 1)
function run(what: (t: Tab) => unknown) {
  const t = menu.value?.tab
  shut()
  if (t) void what(t)
}
function keepOnly(t: Tab) {
  showStripTab(t)
  return closeStripTabs(others(t))
}

// ---- reordering, Chrome's way: pointer-based ----
// The tab itself slides HORIZONTALLY along its own part of the strip (the dock,
// or what scrolls); crossing a neighbour's midpoint reorders at once and the
// rest slide aside through the TransitionGroup's FLIP `move` transition. A real
// drag consumes the click that follows, so releasing never re-activates by
// accident.
const dragged = ref<Tab | null>(null)
let dragEl: HTMLElement | null = null
let dragPtr = 0
let dragStartX = 0
let dragStartLeft = 0
let dragStartScroll = 0
let dragLive = false
let swallowClick = false

function parseTx(t: string): number {
  const m = /translateX\((-?[\d.]+)px\)/.exec(t)
  return m ? parseFloat(m[1]) : 0
}
function onDown(t: Tab, e: PointerEvent) {
  if (e.button !== 0) return
  if ((e.target as HTMLElement).closest('.tact')) return // the buttons are clicks, never drags
  if (t.home) return // the library tab stays first
  if (dragged.value) return // a second pointer must not orphan the live drag
  swallowClick = false // a cancelled drag never gets its click — start clean
  dragEl = e.currentTarget as HTMLElement
  dragPtr = e.pointerId
  dragStartX = e.clientX
  dragStartLeft = dragEl.getBoundingClientRect().left
  dragStartScroll = dragEl.parentElement?.scrollLeft ?? 0
  dragLive = false
  dragged.value = t
  dragEl.setPointerCapture(e.pointerId)
}
function onMove(e: PointerEvent) {
  const d = dragged.value
  const part = dragEl?.parentElement
  if (!d || !dragEl || !part || e.pointerId !== dragPtr) return
  const dx = e.clientX - dragStartX
  if (!dragLive && Math.abs(dx) < 5) return // click-sized wobble is not a drag
  if (!dragLive) {
    dragLive = true
    showStripTab(d) // Chrome selects the tab the moment its drag starts
  }
  // glue the tab to the pointer on the X axis only, clamped to its part of the
  // strip. That can auto-scroll under us, so the grab point moves with it.
  const cur = dragEl.getBoundingClientRect()
  const slotLeft = cur.left - parseTx(dragEl.style.transform) // layout position without our offset
  const s = part.getBoundingClientRect()
  const want = dragStartLeft + dx - (part.scrollLeft - dragStartScroll)
  dragEl.style.transform = `translateX(${Math.max(s.left, Math.min(want, s.right - cur.width)) - slotLeft}px)`
  if (e.clientX > s.right - 28) part.scrollBy({ left: 14 })
  else if (e.clientX < s.left + 28) part.scrollBy({ left: -14 })
  // live reorder on midpoint crossing (past the last tab's right half → the end)
  const shown = (d.pinned ? docked.value.filter((x) => !x.home) : flowing.value).map((x) => x.id)
  const from = shown.indexOf(d.id)
  if (from < 0) return
  for (const el of part.querySelectorAll<HTMLElement>('.tab')) {
    const to = shown.indexOf(el.dataset.tabId ?? '')
    if (to < 0 || to === from) continue
    const r = el.getBoundingClientRect()
    if (e.clientX < r.left || e.clientX > r.right) continue
    const insert = e.clientX < r.left + r.width / 2 ? to : to + 1
    if (insert === from || insert === from + 1) break // already there — keeps the live swap stable
    // land before the next tab that still exists AFTER this one moves out
    const rest = shown.filter((x) => x !== d.id)
    moveStripTab(d, rest[insert > from ? insert - 1 : insert] ?? '#end')
    break
  }
}
function onUp(e: PointerEvent) {
  if (!dragged.value || e.pointerId !== dragPtr) return
  const el = dragEl
  // a real drag consumes the click that follows — but a CANCELLED pointer never
  // produces one, so the flag must not outlive it
  swallowClick = dragLive && e.type === 'pointerup'
  dragged.value = null
  dragEl = null
  if (el) {
    if (dragLive) {
      // settle into the slot with a short slide instead of an instant snap
      el.classList.add('tabsettle')
      window.setTimeout(() => el.classList.remove('tabsettle'), 200)
    }
    el.style.transform = ''
  }
  dragLive = false
}

// what every tab carries, docked or not; a pinned one has no buttons, so it
// says where unpinning and closing are
function card(t: Tab) {
  return {
    label: t.label, tip: t.pinned ? `${t.tip}\nPinned — right-click to unpin or close it` : t.tip,
    on: t.on && !onDraft.value, slim: t.pinned, fit: t.home,
    class: { dragging: dragged.value?.id === t.id },
    'data-tab-id': t.id,
    onPointerdown: (e: PointerEvent) => onDown(t, e),
    onPointermove: onMove,
    onPointerup: onUp,
    onPointercancel: onUp,
    onClick: () => {
      if (swallowClick) swallowClick = false
      else showStripTab(t)
    },
    // on the press: in a strip that scrolls it starts the browser's autoscroll, and no click comes
    onMousedown: (e: MouseEvent) => {
      if (e.button === 1) { e.preventDefault(); void closeFromStrip(t) }
    },
    onContextmenu: (e: MouseEvent) => { e.preventDefault(); void openMenu(t, e) },
  }
}
</script>

<template>
  <div ref="stripEl" class="strip" :class="{ over: past.left.more || past.right.more, held: held !== null }"
       :style="{ '--tab-w': `${width}px`, '--pad-r': `${pad}px` }" @pointerleave="release">
    <div ref="dockEl" class="dock" @wheel.prevent="onWheel">
      <TabCard v-if="stripMode === 'app' && draftTab" draft fit :label="draftTab" :tip="`${draftTab} — unsaved`"
               :on="onDraft" @click="showDraft">
        <Icon name="edit" :size="12" />
        <template #buttons>
          <button class="tact iconbtn inline" title="Discard this draft" @click.stop="closeDraft"><Icon name="x" :size="10" /></button>
        </template>
      </TabCard>
      <!-- keyed by the world: going to the other strip replaces the tabs, it does not slide them -->
      <TransitionGroup :key="stripMode" name="tabslide" :css="held === null">
        <TabCard v-for="t in docked" :key="t.id" v-bind="card(t)">
          <!-- what is making the noise, and the switch that stops it -->
          <button v-if="t.web && (t.web.audible || t.web.muted)" class="tact snd iconbtn inline" :class="{ on: !t.web.muted }"
                  :title="t.web.muted ? 'Unmute this tab' : 'Playing — click to mute'" @click.stop="toggleTabMute(t.id)">
            <Icon :name="t.web.muted ? 'muted' : 'sound'" :size="12" />
          </button>
          <span v-else-if="t.web?.loading" class="spin" title="Loading…"></span>
          <TabIcon v-else :tab="t" />
        </TabCard>
      </TransitionGroup>
    </div>
    <div class="flow">
      <div ref="flowEl" class="tabscroll" :class="{ moreL: past.left.more, moreR: past.right.more }"
           @wheel.prevent="onWheel" @scroll.passive="measure" @transitionend="onSettled">
        <TransitionGroup :key="stripMode" name="tabslide" :css="held === null">
          <TabCard v-for="t in flowing" :key="t.id" v-bind="card(t)">
            <button v-if="t.web && (t.web.audible || t.web.muted)" class="tact snd iconbtn inline" :class="{ on: !t.web.muted }"
                    :title="t.web.muted ? 'Unmute this tab' : 'Playing — click to mute'" @click.stop="toggleTabMute(t.id)">
              <Icon :name="t.web.muted ? 'muted' : 'sound'" :size="12" />
            </button>
            <span v-else-if="t.web?.loading" class="spin" title="Loading…"></span>
            <TabIcon v-else :tab="t" />
            <template #buttons>
              <button class="tact iconbtn inline pin" title="Pin tab" @click.stop="pinStripTab(t)"><Icon name="pin" :size="10" /></button>
              <button class="tact iconbtn inline" title="Close" @click.stop="closeFromStrip(t)"><Icon name="x" :size="10" /></button>
            </template>
          </TabCard>
        </TransitionGroup>
      </div>
      <button v-for="side in (['left', 'right'] as const)" :key="side" class="stripend" :class="[side, { gone: !past[side].more }]"
              :title="past[side].n ? `${past[side].n} more ${past[side].n === 1 ? 'tab' : 'tabs'} this way` : 'More this way'"
              :tabindex="past[side].more ? 0 : -1" @click="pageThrough(side === 'left' ? -1 : 1)">
        <Icon :name="side === 'left' ? 'back' : 'forward'" :size="12" />
        <span v-if="past[side].n" class="meta">{{ past[side].n }}</span>
        <Icon v-if="past[side].playing" class="loud" name="sound" :size="12" />
      </button>
    </div>
    <button ref="plusEl" class="tabnew" :title="stripMode === 'web' ? 'New browser tab' : stripMode === 'watch' ? 'New Watch tab: Home' : 'New library tab'" @click="newStripTab">
      <Icon name="plus" :size="14" />
    </button>

    <Teleport to="body">
      <div v-if="menu" ref="menuEl" class="menu tabmenu" :style="{ left: `${menu.left}px`, top: `${menu.top}px` }">
        <button v-if="!menu.tab.home" class="item" @click="run(pinStripTab)">
          <Icon name="pin" :size="14" /><span class="v">{{ menu.tab.pinned ? 'Unpin tab' : 'Pin tab' }}</span>
        </button>
        <template v-if="menu.tab.web">
          <button class="item" @click="run((t) => toggleTabMute(t.id))">
            <Icon :name="menu.tab.web.muted ? 'sound' : 'muted'" :size="14" /><span class="v">{{ menu.tab.web.muted ? 'Unmute tab' : 'Mute tab' }}</span>
          </button>
          <button class="item" :disabled="menu.tab.web.asleep || menu.tab.id === browser.activeId"
                  title="Its page leaves the memory until you open the tab" @click="run((t) => t.web && putToSleep(t.web, true))">
            <Icon name="moon" :size="14" /><span class="v">Put to sleep</span>
          </button>
          <button class="item" @click="run((t) => t.web && duplicatePage(t.web))">
            <Icon name="copy" :size="14" /><span class="v">Duplicate tab</span>
          </button>
        </template>
        <div v-if="!menu.tab.home" class="sep"></div>
        <button v-if="!menu.tab.home" class="item" @click="run(closeStripTab)">
          <Icon name="x" :size="14" /><span class="v">Close tab</span>
        </button>
        <button class="item" :disabled="!others(menu.tab).length" @click="run(keepOnly)">
          <span class="noicon"></span><span class="v">Close the others</span>
        </button>
        <button v-if="!menu.tab.home && !menu.tab.pinned" class="item" :disabled="!toTheRight(menu.tab).length"
                @click="run((t) => closeStripTabs(toTheRight(t)))">
          <span class="noicon"></span><span class="v">Close those to the right</span>
        </button>
        <template v-if="menu.tab.web">
          <div class="sep"></div>
          <button class="item" @click="run(reopenClosedTab)">
            <Icon name="undo" :size="14" /><span class="v">Reopen closed tab</span><span class="meta">Ctrl+Shift+T</span>
          </button>
        </template>
      </div>
    </Teleport>
  </div>
</template>

<style scoped>
/* the tabs and the + right after them; the rest of the strip is the window's to drag */
.strip { flex: 1; min-width: 0; height: 100%; display: flex; }
.dock, .tabscroll { height: 100%; display: flex; align-items: flex-end; gap: 3px; padding-top: 5px; overflow-x: auto; overflow-y: hidden; scrollbar-width: none; }
/* many pinned tabs scroll within their half */
.dock { flex: none; max-width: 50%; }
.dock:has(.tab) { padding-right: 6px; border-right: 1px solid transparent; }
/* what scrolls goes under this edge, and the line says where it is */
.strip.over .dock:has(.tab) { border-right-color: var(--line); }
.flow { position: relative; flex: 0 1 auto; min-width: 0; height: 100%; display: flex; }
/* Toward an edge that goes on, the tabs dissolve over a long ramp with a soft
   knee; under the edge's own button (44px) nothing of them is left. With both
   flags off the mask is fully opaque and costs nothing. */
.tabscroll { flex: 0 1 auto; min-width: 0; scroll-padding-inline: 88px;
  --cutL: 0px; --fadeL: 0px; --cutR: 0px; --fadeR: 0px;
  -webkit-mask-image: var(--strip-mask); mask-image: var(--strip-mask);
  --strip-mask: linear-gradient(to right,
    transparent var(--cutL), rgba(0,0,0,.55) calc((var(--cutL) + var(--fadeL)) / 2), #000 var(--fadeL),
    #000 calc(100% - var(--fadeR)), rgba(0,0,0,.55) calc(100% - (var(--cutR) + var(--fadeR)) / 2), transparent calc(100% - var(--cutR))); }
.tabscroll.moreL { --cutL: 44px; --fadeL: 88px; }
.tabscroll.moreR { --cutR: 44px; --fadeR: 88px; }
.dock::-webkit-scrollbar, .tabscroll::-webkit-scrollbar { display: none; }
/* The + is cut like a tab — the slot the next one opens into — and the strip's
   ends like the +: bare, and lit like an inactive tab under the pointer. An end
   lies over the strip, so its coming and going moves no tab. */
.tabnew, .stripend { height: 35px; padding: 0; border: 1px solid transparent; border-bottom: none; border-radius: var(--r-box) var(--r-box) 0 0; background: transparent; color: var(--tx2); cursor: pointer; display: inline-flex; align-items: center; justify-content: center; }
.tabnew { flex: none; align-self: flex-end; width: 34px; margin-left: 3px; }
.stripend { position: absolute; bottom: 0; min-width: 44px; gap: var(--sp-1); padding: 0 var(--sp-3); transition: opacity .15s ease; }
.stripend.left { left: 0; }
.stripend.right { right: 0; flex-direction: row-reverse; }
.stripend.gone { opacity: 0; pointer-events: none; }
.stripend .meta { color: inherit; }
.stripend .loud { color: var(--accent); }
.tabnew:hover, .stripend:hover { background: var(--panel); border-color: color-mix(in srgb, var(--line) 55%, transparent); color: var(--tx); }
/* it stands in the icon's 16px */
.snd { margin: 0 -2px; }
.spin { color: var(--accent); }

/* a tab opens from nothing and closes into nothing, as Chrome's do */
.tab.tabslide-enter-active, .tab.tabslide-leave-active { transition: width .18s ease, padding .18s ease; }
.tab.tabslide-enter-from, .tab.tabslide-leave-to { width: 0; padding-left: 0; padding-right: 0; border-width: 0; }
/* a tab a few pixels wide would wear its bar as a blot over the strip */
.tab.on:is(.tabslide-enter-active, .tabslide-leave-active)::after { content: none; }
/* the tab being dragged is raised above its neighbours, which move aside via the
   FLIP transition; its own transform is driven from JS, so any -move transition
   must not fight it */
.tab.dragging { transition: none !important; position: relative; z-index: var(--z-sticky); box-shadow: var(--sh-1); }
.tab.tabsettle { transition: transform .16s ease; }
.tabslide-move { transition: transform .16s ease; }
/* tabs being closed one after another (held): each takes its place at once, and
   an × that missed by a little does not pin the next one */
.strip.held :is(.tab, .tabslide-move) { transition: none !important; }
.strip.held .pin { display: none; }
.strip.held .tabscroll { padding-right: var(--pad-r); }

.tabmenu { position: fixed; width: 232px; }
.noicon { width: 14px; flex: none; }
</style>
