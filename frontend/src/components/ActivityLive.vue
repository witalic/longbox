<script setup lang="ts">
// What is running (design/activity.md): a download, an import and a library job
// in one table — how far it is, how much of it there is, how fast it goes and
// what is left, and its buttons. A group with a label gets a line of its own.
import Icon from './Icon.vue'
import ProgressBar from './ProgressBar.vue'
import { section, percent, type ActivitySection, type LiveRow } from '../activity'
import { rate, stretch } from '../data'

defineProps<{ groups: { key: ActivitySection; label: string; rows: LiveRow[] }[] }>()

const TONE = { running: 'hot', paused: 'warn', waiting: '', failed: 'bad' } as const
</script>

<template>
  <div class="table live">
    <div class="th">
      <span></span><span></span><span class="eyebrow">PROGRESS</span><span class="eyebrow num c-amount">AMOUNT</span>
      <span class="eyebrow num">SPEED</span><span class="eyebrow num c-left">LEFT</span><span></span>
    </div>
    <template v-for="g in groups" :key="g.key">
      <div v-if="g.label" class="grp">
        <span class="eyebrow">{{ g.label }}</span>
        <span v-if="g.rows.length > 1" class="meta">{{ g.rows.length }}</span>
        <button class="lnk quiet" @click="section = g.key">History</button>
      </div>
      <div v-for="r in g.rows" :key="r.id" class="tr two">
        <Icon :name="r.icon" :size="14" :class="TONE[r.state]" />
        <span class="main" :title="r.sub ? `${r.name} — ${r.sub}` : r.name"><b>{{ r.name }}</b><span class="hint">{{ r.sub }}</span></span>
        <span class="c-prog">
          <span v-if="r.note" class="fig" :class="r.state === 'failed' ? 'bad' : r.state === 'waiting' ? 'dim' : ''" :title="r.note">{{ r.note }}</span>
          <span v-else class="pcell">
            <ProgressBar :done="r.done" :total="r.total" wide :class="{ quiet: r.state === 'paused' }" />
            <span class="fig num">{{ r.total ? `${percent(r)}%` : '' }}</span>
          </span>
        </span>
        <span class="fig num c-amount">{{ r.amount }}</span>
        <span class="fig num" :class="{ warn: r.state === 'paused' }">{{ r.state === 'paused' ? 'paused' : r.speed ? rate(r.speed) : '' }}</span>
        <span class="fig num c-left">{{ r.left ? stretch(r.left, true) : '' }}</span>
        <div class="acts">
          <button v-for="a in r.acts" :key="a.icon" class="iconbtn small plain" :class="{ danger: a.danger }"
                  :title="a.title" :disabled="a.disabled" @click="a.run()"><Icon :name="a.icon" :size="14" /></button>
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.live { --cols: 16px minmax(0, 1fr) 210px 160px 92px 92px 66px; }
/* what runs keeps its buttons in sight */
.table .tr .acts { visibility: visible; }
.pcell { display: grid; grid-template-columns: minmax(0, 1fr) 34px; align-items: center; gap: 10px; }
.c-prog > .fig { display: block; overflow: hidden; text-overflow: ellipsis; }
@container view (max-width: 980px) {
  .live { --cols: 16px minmax(0, 1fr) 150px 92px 66px; }
  .c-amount, .c-left { display: none; }
}
</style>
