<script setup lang="ts">
// A series as a playlist (design/watch.md §6): its head at the left — where you
// are in it, the way on — and its entries in the work's order at the right,
// under their volumes or seasons: one row a label, in the language picked
// (the one last opened, at first).
import { computed, nextTick, ref, watch } from 'vue'
import Avatar from '../components/Avatar.vue'
import ClipTile from '../components/ClipTile.vue'
import Dropdown from '../components/Dropdown.vue'
import EmptyState from '../components/EmptyState.vue'
import Icon from '../components/Icon.vue'
import PlaylistPage from '../components/PlaylistPage.vue'
import {
  groupByNum, isReadable, opensSection, orderedChaptersOf, translationLike, type Chapter, type Title, type WatchItem,
} from '../data'
import { openTitle } from '../nav'
import { loadTitle, titleById, toggleFav } from '../store'
import { anyOf, goWatch, leftAt, openValue, useWatchTab } from '../watch'
import { entryNumber, ordOf, plural, unitOf } from '../watchcards'

const tab = useWatchTab()
const id = computed(() => (tab.place.kind === 'series' ? tab.place.title : ''))
const t = computed<Title | undefined>(() => titleById(id.value || null))
const gone = ref(false)
watch(id, async (v) => {
  if (v) gone.value = !(await loadTitle(v))
}, { immediate: true })
watch(() => t.value?.title, (name) => { if (name) tab.label = name }, { immediate: true })

const entries = computed(() => orderedChaptersOf(t.value?.chapters, t.value?.chapterOrder).filter(isReadable))
const langs = computed(() => [...new Set(entries.value.map((c) => c.lang).filter(Boolean))])
const lastOpened = computed(() => [...entries.value].filter((c) => c.seen).sort((a, b) => b.seen.localeCompare(a.seen))[0])
const picked = ref('')
const like = computed(() => (picked.value ? { lang: picked.value, group: '' } : lastOpened.value))
const nodes = computed(() => groupByNum(entries.value, true).map((l) => ({
  num: l.num, rows: l.rows, pick: translationLike(l.rows, like.value)!,
  done: l.rows.some((c) => c.read === 'read'), begun: l.rows.some((c) => c.seen || c.read !== 'unread'),
})))
const items = computed(() => new Map(nodes.value.map((r, i) => [r.pick.id, {
  entry: { ...r.pick, titleId: t.value?.id ?? '', order: i },
} as WatchItem])))
const done = computed(() => nodes.value.filter((r) => r.done).length)
const begun = computed(() => nodes.value.some((r) => r.begun))
const next = computed(() => (nodes.value.find((r) => !r.done) ?? nodes.value[0])?.pick)
const lang = computed(() => picked.value || lastOpened.value?.lang || langs.value[0] || '')
const unit = computed(() => unitOf(entries.value[0]?.kind ?? '', t.value?.type))
const meta = computed(() => [t.value?.type ? t.value.type[0].toUpperCase() + t.value.type.slice(1) : '',
  plural(nodes.value.length, unit.value), done.value ? `${done.value} ${entries.value[0]?.kind === 'video' ? 'watched' : 'read'}`
    : begun.value ? 'begun' : 'not started'].filter(Boolean).join(' · '))
const play = (c: Chapter | undefined, background = false) =>
  c && goWatch({ kind: 'watch', title: t.value!.id, entry: c.id }, background, tab)

// the way on is brought into sight — but not when Back returns to the list, which
// is then where it was left
let returned = leftAt(tab.place).scroll !== undefined
watch(() => next.value?.id, async (now) => {
  if (!now) return
  await nextTick()
  if (returned) { returned = false; return }
  document.querySelector(`[data-series="${id.value}"] .tile.on`)?.scrollIntoView({ block: 'center' })
}, { immediate: true })
</script>

<template>
  <EmptyState v-if="gone" title="This work is not in the vault any more" />
  <div v-else-if="!t" class="wpage hint opening">Opening…</div>
  <PlaylistPage v-else :data-series="t.id" :title-id="t.id" :picture="next" :name="t.title" :meta="meta"
                :desc="t.desc" @play="(bg) => play(next, bg)">
    <template #who>
      <div class="pline">
        <span v-if="t.authors[0]" class="pwho" title="Their page — middle-click for a new tab" @click="openValue('authors', t.authors[0])"
              @mousedown.middle.prevent="openValue('authors', t.authors[0], true)">
          <Avatar :name="t.authors[0]" :size="20" /><span class="names" :title="t.authors.join(', ')">{{ t.authors.join(', ') }}</span>
        </span>
        <span class="grow"></span>
        <button class="iconbtn" :title="t.fav ? 'Unfavourite' : 'Favourite this work'" @click="toggleFav(t)">
          <Icon name="star" :size="14" :fill="t.fav ? 'var(--fav)' : 'none'" />
        </button>
        <button class="iconbtn" title="Open the title in the library" @click="openTitle(t.id)"><Icon name="library" :size="14" /></button>
      </div>
      <Dropdown v-if="langs.length > 1" class="langs" choice title="The language the list shows" :model-value="lang"
                :options="langs.map((l) => ({ v: l, l: l.toUpperCase() }))" @update:model-value="picked = String($event)" />
    </template>
    <template #acts>
      <button v-if="next" class="btn accent" @click="play(next)" @mousedown.middle.prevent="play(next, true)">
        <Icon name="play" :size="12" fill="currentColor" />
        {{ begun ? `Continue · ${entryNumber(items.get(next.id)!.entry, t)}` : 'Start' }}</button>
      <button class="btn" @click="play(anyOf(nodes)?.pick)"><Icon name="shuffle" :size="14" />Shuffle</button>
    </template>
    <template v-for="(r, i) in nodes" :key="r.pick.id">
      <div v-if="opensSection(nodes, i)" class="ghead">{{ r.rows[0].section }}</div>
      <ClipTile :item="items.get(r.pick.id)!" :title="t" size="small" class="inlist" :ord="ordOf(r.num)"
                :on="begun && r.pick.id === next?.id" />
    </template>
  </PlaylistPage>
</template>

<style scoped>
.opening { padding-top: var(--sp-6); }
.pline { display: flex; align-items: center; gap: var(--sp-2); min-height: var(--h-ctl); min-width: 0; }
.pwho { display: flex; align-items: center; gap: var(--sp-2); min-width: 0; font: 600 var(--fs-ui)/1 var(--sans); cursor: pointer; }
.pwho .names { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.pwho:hover { color: var(--accent); }
.grow { flex: 1; }
.langs { align-self: flex-start; }
</style>
