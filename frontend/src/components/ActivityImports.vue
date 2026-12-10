<script setup lang="ts">
// Activity › Imports: the one that runs or waits to be carried on, and each
// one's report (design/activity.md). A row opens into what it stored, what it
// could not, and why.
import { ref } from 'vue'
import ActivityLive from './ActivityLive.vue'
import ClearHistory from './ClearHistory.vue'
import EmptyState from './EmptyState.vue'
import Icon from './Icon.vue'
import { folderName, importFolder, live, past } from '../activity'
import { bytes, stretch, whenAt, type ImportReport } from '../data'
import { openTitle } from '../nav'
import { cardById } from '../store'

const open = ref('')
const keyOf = (r: ImportReport) => `${r.at} ${r.root}`
const mark = (r: ImportReport) => (r.failed.length ? ['warn', 'bad'] : r.stopped ? ['minus', ''] : ['check', 'good'])
const entries = (n: number) => `${n} ${n === 1 ? 'entry' : 'entries'}`
const about = (r: ImportReport) => [r.paused ? 'paused' : r.stopped ? 'stopped' : '', r.root, r.profile].filter(Boolean).join(' · ')
</script>

<template>
  <section v-if="live.imports.length" class="part">
    <div class="sechead"><span class="eyebrow">RUNNING</span></div>
    <ActivityLive :groups="[{ key: 'imports', label: '', rows: live.imports }]" />
  </section>
  <section class="part">
    <div class="sechead"><span class="eyebrow">HISTORY</span><span v-if="past.imports.length" class="meta">{{ past.imports.length }}</span>
      <span class="right"><ClearHistory kind="imports" :disabled="!past.imports.length" /></span></div>
    <div v-if="past.imports.length" class="table imports">
      <div class="th">
        <span></span><span></span><span class="eyebrow num">STORED</span><span class="eyebrow num c-skipped">SKIPPED</span>
        <span class="eyebrow num">FAILED</span><span class="eyebrow num">SIZE</span><span class="eyebrow num c-took">TOOK</span>
        <span class="eyebrow num">WHEN</span><span></span>
      </div>
      <template v-for="r in past.imports" :key="keyOf(r)">
        <div class="tr two link" :class="{ open: open === keyOf(r) }" @click="open = open === keyOf(r) ? '' : keyOf(r)">
          <Icon :name="mark(r)[0]" :size="14" :class="mark(r)[1]" />
          <span class="main" :title="r.root"><b>{{ folderName(r.root) }}</b><span class="hint">{{ about(r) }}</span></span>
          <span class="fig num">{{ r.imported + r.replaced }}</span>
          <span class="fig num dim c-skipped">{{ r.skipped || '—' }}</span>
          <span class="fig num" :class="r.failed.length ? 'bad' : 'dim'">{{ r.failed.length || '—' }}</span>
          <span class="fig num">{{ r.bytes ? bytes(r.bytes) : '—' }}</span>
          <span class="fig num dim c-took">{{ r.seconds ? stretch(r.seconds) : '—' }}</span>
          <span class="fig num dim">{{ whenAt(r.at) }}</span>
          <Icon name="chevron" :size="12" class="chev" />
        </div>
        <div v-if="open === keyOf(r)" class="rep">
          <div v-for="f in r.failed" :key="f.path" class="l bad">{{ f.path }} — {{ f.reason }}</div>
          <div v-for="w in r.works" :key="w.titleId" class="l">
            <button class="lnk plain" :disabled="!cardById(w.titleId)" @click="openTitle(w.titleId)">{{ w.title }}</button>
            <span v-if="w.created" class="badge accent">new</span><span>{{ entries(w.added) }}</span></div>
          <div v-if="r.kept" class="l">{{ r.kept }} original{{ r.kept === 1 ? '' : 's' }} could not be deleted after the move — the copies are stored.</div>
          <div v-if="r.copied" class="l">{{ entries(r.copied) }} copied after all — {{ r.copiedWhy }}.</div>
          <div class="l"><button class="lnk quiet" @click="importFolder(r.root)">Open this folder in Import</button></div>
        </div>
      </template>
    </div>
    <EmptyState v-else inset title="No imports yet">A folder brought in through Import is remembered here, with what it stored and what it could not.</EmptyState>
  </section>
</template>

<style scoped>
.imports { --cols: 16px minmax(0, 1fr) 70px 70px 70px 84px 92px 104px 12px; }
.chev { transition: transform .12s ease; transform: rotate(-90deg); }
.open .chev { transform: none; }
/* a report under its row, as wide as the table; the next row keeps its line */
.rep { display: flex; flex-direction: column; gap: var(--sp-2); padding: 10px var(--sp-5) 14px 42px; border-top: 1px solid var(--line); }
.rep + .tr { border-top: 1px solid var(--line); }
.l { display: flex; align-items: center; min-height: var(--h-inline); gap: var(--sp-3); font: 400 var(--fs-ui)/1.5 var(--sans); color: var(--tx2); overflow-wrap: anywhere; }
.l.bad { color: var(--danger); }
@container view (max-width: 980px) {
  .imports { --cols: 16px minmax(0, 1fr) 64px 64px 84px 104px 12px; }
  .c-skipped, .c-took { display: none; }
}
</style>
