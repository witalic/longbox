<script setup lang="ts">
// One tab of the strip (TabStrip.vue): what it is (the default slot, 16px wide),
// its name, its buttons. The buttons lie OVER the end of the name, so pointing
// at a tab moves nothing in it. `slim` is a pinned tab — what it is and nothing
// more; `fit` is as wide as its name.
defineProps<{ label: string; tip: string; on: boolean; slim?: boolean; fit?: boolean; draft?: boolean }>()
</script>

<template>
  <div class="tab" :class="{ on, slim, fit, draft }" :title="tip">
    <span class="lead"><slot /></span>
    <template v-if="!slim">
      <span class="lbl">{{ label }}</span>
      <span v-if="$slots.buttons" class="over"><slot name="buttons" /></span>
    </template>
  </div>
</template>

<style scoped>
/* every tab reads as a tab: a visible card even when inactive; the active one
   shares the content background so it visually connects to the page below.
   --face is the card's own colour, which the buttons dissolve the name into. */
.tab { position: relative; flex: none; display: inline-flex; align-items: center; gap: 7px; width: var(--tab-w); height: 35px; padding: 0 9px; min-width: 0; overflow: hidden; transition: width .18s ease; --face: color-mix(in srgb, var(--panel) 55%, var(--bg2)); border: 1px solid color-mix(in srgb, var(--line) 55%, transparent); border-bottom: none; border-radius: var(--r-box) var(--r-box) 0 0; background: var(--face); color: var(--tx3); font: 500 var(--fs-ui)/1 var(--sans); cursor: pointer; user-select: none; }
.tab:hover { --face: var(--panel); color: var(--tx); }
/* the ACTIVE tab carries an accent top bar — background alone is too subtle
   in the light theme. It lies over everything in the tab: the buttons' layer
   would cut its curve into the right corner. */
.tab.on { --face: var(--bg); --bar: var(--accent); color: var(--tx); border-color: var(--line); }
.tab.on::after { content: ''; position: absolute; inset: 0; border-radius: inherit; box-shadow: inset 0 2.5px 0 var(--bar); pointer-events: none; }
.tab.slim { width: 40px; padding: 0; justify-content: center; }
.tab.fit { width: auto; max-width: 190px; }
/* the draft is not a saved record yet, and says so */
.tab.draft { border-style: dashed; color: var(--warn); }
.tab.draft.on { --bar: var(--warn); }
.lead { flex: none; width: 16px; height: 20px; display: inline-flex; align-items: center; justify-content: center; }
.lbl { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; line-height: 1.3; }
/* there even when it is not seen: a tab that slides under a still pointer is
   pressed before it knows it is pointed at */
.over { position: absolute; top: 3px; right: 0; bottom: 0; display: flex; align-items: center; gap: 1px; padding: 0 5px 0 20px; background: linear-gradient(to right, transparent, var(--face) 18px); opacity: 0; pointer-events: none; }
.over > :slotted(*) { pointer-events: auto; }
.tab.on .over, .tab:hover .over { opacity: 1; }
/* in front and not pointed at, a tab shows only its × */
.tab.on:not(:hover) .over :slotted(.pin) { display: none; }
</style>
