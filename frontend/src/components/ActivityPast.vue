<script setup lang="ts">
// Downloads that are over, newest first (design/activity.md): what came of each,
// where it went and where it came from. `days` heads each day with a line.
import { computed } from 'vue'
import Icon from './Icon.vue'
import { dropPast, entryName, section } from '../activity'
import { newTab } from '../browser'
import { bytes, rate, readableUrl, stretch, whenAt, type PastDownload } from '../data'
import { openTitle } from '../nav'
import { cardById } from '../store'

const props = defineProps<{ rows: PastDownload[]; days?: boolean }>()

const MARK = { done: ['check', 'good'], failed: ['warn', 'bad'], stopped: ['minus', ''] } as const

function dayOf(at: string): string {
  const d = new Date(at)
  const now = new Date()
  if (d.toDateString() === now.toDateString()) return 'Today'
  now.setDate(now.getDate() - 1)
  if (d.toDateString() === now.toDateString()) return 'Yesterday'
  return d.toLocaleDateString('en-GB', {
    weekday: 'long', day: 'numeric', month: 'long',
    ...(d.getFullYear() === new Date().getFullYear() ? {} : { year: 'numeric' }),
  })
}
const groups = computed(() => {
  if (!props.days) return [{ label: '', rows: props.rows }]
  const out: { label: string; rows: PastDownload[] }[] = []
  for (const r of props.rows) {
    const label = dayOf(r.at)
    if (out[out.length - 1]?.label !== label) out.push({ label, rows: [] })
    out[out.length - 1].rows.push(r)
  }
  return out
})

const card = (r: PastDownload) => (r.titleId ? cardById(r.titleId) : undefined)
const nameOf = (r: PastDownload) => (r.titleId ? card(r)?.title || r.title || 'a title that is gone' : r.file || 'a download')
const what = (r: PastDownload) => (r.titleId
  ? [entryName(r.num), r.lang, r.pages ? `${r.pages} page${r.pages === 1 ? '' : 's'} captured` : r.file].filter(Boolean).join(' · ')
  : r.state === 'done' ? 'no entry was armed — it went to Unfiled' : '')
const why = (r: PastDownload) => (r.state === 'failed' ? r.why || 'failed' : r.state === 'stopped' ? 'stopped' : '')
const took = (r: PastDownload) => (r.state !== 'done' || !r.seconds ? '—'
  : r.pages || r.seconds < 1 ? stretch(r.seconds) : `${stretch(r.seconds)} · ${rate(r.size / r.seconds)}`)
const opens = (r: PastDownload) => !!card(r) || (!r.titleId && r.state === 'done')
function open(r: PastDownload) {
  if (card(r)) openTitle(r.titleId)
  else if (opens(r)) section.value = 'loose'
}
// the time alone under a day's line, the day with it elsewhere
const at = (r: PastDownload) => (props.days
  ? new Date(r.at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : whenAt(r.at))
</script>

<template>
  <div class="table past" :class="{ dated: !days }">
    <div class="th">
      <span></span><span></span><span class="eyebrow">FROM</span><span class="eyebrow num">SIZE</span>
      <span class="eyebrow num c-took">TOOK</span><span class="eyebrow num">AT</span><span></span>
    </div>
    <template v-for="g in groups" :key="g.label">
      <div v-if="g.label" class="grp"><span class="eyebrow">{{ g.label }}</span><span class="meta">{{ g.rows.length }}</span></div>
      <div v-for="r in g.rows" :key="r.id" class="tr two" :class="{ link: opens(r) }" @click="open(r)">
        <Icon :name="MARK[r.state][0]" :size="14" :class="MARK[r.state][1]" />
        <span class="main" :title="[nameOf(r), why(r), what(r)].filter(Boolean).join(' — ')"><b>{{ nameOf(r) }}</b>
          <span class="hint"><span v-if="why(r)" :class="{ bad: r.state === 'failed' }">{{ why(r) }}</span>{{ why(r) && what(r) ? ' · ' : '' }}{{ what(r) }}</span></span>
        <span><button v-if="r.pageUrl" class="lnk plain" :title="`Open the page it came from — ${readableUrl(r.pageUrl)}`" @click.stop="newTab(r.pageUrl)">{{ r.site || 'the page' }}</button>
          <template v-else>{{ r.site }}</template></span>
        <span class="fig num">{{ r.size ? bytes(r.size) : '—' }}</span>
        <span class="fig num dim c-took">{{ took(r) }}</span>
        <span class="fig num dim">{{ at(r) }}</span>
        <div class="acts" @click.stop>
          <button v-if="card(r)" class="iconbtn small plain" title="Open the title" @click="openTitle(r.titleId)"><Icon name="tiles" :size="14" /></button>
          <button v-if="r.pageUrl" class="iconbtn small plain" title="Open the page it came from" @click="newTab(r.pageUrl)"><Icon name="browser" :size="14" /></button>
          <button class="iconbtn small plain danger" title="Take it off the list" @click="dropPast(r.id)"><Icon name="x" :size="14" /></button>
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.past { --cols: 16px minmax(0, 1fr) 150px 84px 164px 64px 82px; }
.past.dated { --cols: 16px minmax(0, 1fr) 150px 84px 164px 104px 82px; }
.main .bad { color: var(--danger); }
@container view (max-width: 980px) {
  .past { --cols: 16px minmax(0, 1fr) 120px 84px 64px 82px; }
  .past.dated { --cols: 16px minmax(0, 1fr) 120px 84px 104px 82px; }
  .c-took { display: none; }
}
</style>
