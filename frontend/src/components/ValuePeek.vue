<script setup lang="ts">
// The card a value's chip shows when hovered for a beat (peek.ts). One instance,
// mounted by App, placed next to whichever chip asked.
import { coverStyle } from '../data'
import { peek, peekClose, peekHold, peekOff } from '../peek'
import { openValuePage, showInLibrary as filterLibrary } from '../nav'

function open() {
  const d = peek.data
  peekClose()
  if (d) openValuePage(d.field, d.value)
}
function showInLibrary() {
  const d = peek.data
  peekClose()
  if (d) filterLibrary(d.field, d.value)
}
</script>

<template>
  <div v-if="peek.open && peek.data" class="pop peek" :class="{ above: peek.above }"
       :style="{ left: `${peek.x}px`, top: `${peek.y}px` }" @mouseenter="peekHold" @mouseleave="peekOff">
    <div class="top">
      <span class="kind mono">{{ peek.data.kind }}</span>
      <span class="title nm">{{ peek.data.value }}</span>
      <span class="meta ct">{{ peek.data.titles }} title{{ peek.data.titles === 1 ? '' : 's' }}</span>
    </div>
    <div class="tx" :class="{ none: !peek.data.excerpt }">{{ peek.data.excerpt || 'Nothing written yet.' }}</div>
    <div v-if="peek.data.covers.length" class="mini">
      <span v-for="c in peek.data.covers" :key="c" class="cover" :style="coverStyle(c, 104)"></span>
    </div>
    <div class="acts">
      <button class="btn small accent" @click="open">Open page</button>
      <button class="btn small" @click="showInLibrary">Show in library</button>
    </div>
  </div>
</template>

<style scoped>
.peek { position: fixed; width: 320px; padding: 14px; }
.peek.above { transform: translateY(-100%); }
.top { display: flex; align-items: center; gap: 8px; min-width: 0; }
.kind { flex: none; height: 20px; display: inline-flex; align-items: center; padding: 0 7px; font-size: var(--fs-label); font-weight: 600; letter-spacing: .12em; color: var(--accent); border: 1px solid var(--accent); border-radius: var(--r-ctl); text-transform: uppercase; }
.nm { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; line-height: 1.3; }
.ct { margin-left: auto; flex: none; }
.tx { margin-top: 8px; font: 400 var(--fs-ui)/1.5 var(--sans); color: var(--tx2); }
.tx.none { color: var(--tx3); font-style: italic; }
.mini { display: flex; gap: 6px; margin-top: 10px; }
.mini .cover { width: 52px; }
.acts { display: flex; gap: 6px; margin-top: 12px; }
</style>
