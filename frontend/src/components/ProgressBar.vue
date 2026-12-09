<script setup lang="ts">
// The one progress bar in the app: the .bar part (styles.css).
//
// Downloads had it first — a transfer's share of its total. The vault passes
// need exactly the same thing at control scale, and a second copy would have
// drifted from this one the moment either was restyled. `wide` is the only
// difference that survived: a panel row spans its card, a control-band bar is
// as long as a word. A tone (.done, .bad) is the caller's class.
const props = withDefaults(
  defineProps<{ done: number; total: number; wide?: boolean }>(), { wide: false })

// An unknown total (a download whose length the server never sent) draws an
// empty track rather than a lie about being finished.
const pct = () => (props.total > 0 ? Math.min(100, (props.done / props.total) * 100) : 0)
</script>

<template>
  <span class="bar" :class="{ wide: props.wide }"><span :style="{ width: `${pct()}%` }" /></span>
</template>

<style scoped>
.bar { width: 84px; flex: none; }
.bar.wide { width: auto; }
.bar > span { transition: width .3s ease; }
</style>
