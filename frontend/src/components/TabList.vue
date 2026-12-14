<script setup lang="ts">
// Every open tab, at the end of the strip: found as you type, the pages grouped
// by site, each with its sound, pin and × — and the sessions to reopen. The
// strip in front comes first.
import { computed, nextTick, ref, watch } from 'vue'
import Icon from './Icon.vue'
import TabIcon from './TabIcon.vue'
import { canReopen, newTab, reopenClosedTab, toggleTabMute } from '../browser'
import { usePopover } from '../popover'
import { restoreSession, sessionHistory, sessionLabel } from '../sessions'
import {
  appTabs, closeStripTab, closeStripTabs, pinStripTab, repeatedPages, showStripTab, stripMode, stripTabs, watchTabs, webTabs,
  type Tab,
} from '../striptabs'

const { open, root, panel, pos, toggle, close } = usePopover(() => 400)

const find = ref('')
const findEl = ref<HTMLInputElement | null>(null)
const at = ref(-1) // the row the arrow keys are on
watch(open, async (now) => {
  if (!now) return
  find.value = ''
  at.value = -1
  await nextTick()
  findEl.value?.focus()
  panel.value?.querySelector('.item.on')?.scrollIntoView({ block: 'nearest' })
})
watch(find, (q) => { at.value = q.trim() ? 0 : -1 })

interface Group { label: string; tabs: Tab[]; site: boolean }
const groups = computed<Group[]>(() => {
  const q = find.value.trim().toLowerCase()
  const hit = (t: Tab) => !q || t.label.toLowerCase().includes(q) || !!t.web?.url.toLowerCase().includes(q)
  const app: Group = { label: 'App', tabs: appTabs.value.filter(hit), site: false }
  const pages = webTabs.value.filter(hit)
  const bySite = new Map<string, Tab[]>()
  for (const t of pages.filter((x) => !x.pinned)) bySite.set(t.web!.label, [...(bySite.get(t.web!.label) ?? []), t])
  const sites = [...bySite].filter(([, l]) => l.length > 1).map(([label, tabs]) => ({ label, tabs, site: true }))
  // a site with a single page needs no group of its own
  const lone = [...bySite.values()].filter((l) => l.length === 1).flat()
  const web: Group[] = [
    { label: 'Pinned pages', tabs: pages.filter((t) => t.pinned), site: false },
    ...sites,
    { label: sites.length ? 'Other pages' : 'Pages', tabs: lone, site: false },
  ]
  const watching: Group = { label: 'Watch', tabs: watchTabs.value.filter(hit), site: false }
  const order = stripMode.value === 'web' ? [...web, app, watching]
    : stripMode.value === 'watch' ? [watching, app, ...web] : [app, watching, ...web]
  return order.filter((g) => g.tabs.length)
})
const rows = computed(() => groups.value.flatMap((g) => g.tabs))

function go(t: Tab | undefined) {
  if (!t) return
  close()
  showStripTab(t)
}
function onKey(e: KeyboardEvent) {
  if (e.key === 'Escape') close()
  else if (e.key === 'Enter') go(rows.value[at.value])
  else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault()
    const n = rows.value.length
    if (!n) return
    at.value = e.key === 'ArrowDown' ? (at.value + 1) % n : (at.value > 0 ? at.value : n) - 1
    void nextTick(() => panel.value?.querySelector('.item.hov')?.scrollIntoView({ block: 'nearest' }))
  }
}
const count = computed(() => stripTabs.value.length)
</script>

<template>
  <div ref="root" class="alltabs">
    <button class="stripbtn" :class="{ on: open }" title="All tabs" @click="toggle">
      <span class="meta">{{ count }}</span><Icon name="chevron" :size="12" />
    </button>
    <Teleport to="body">
      <div v-if="open" ref="panel" class="menu tablist" :style="{ left: `${pos.left}px`, top: `${pos.top}px` }">
        <div class="inbox find">
          <Icon name="search" :size="14" />
          <input ref="findEl" v-model="find" class="in" placeholder="Find a tab…" @keydown="onKey" />
        </div>
        <div class="rows">
          <template v-for="g in groups" :key="g.label">
            <div class="mlabel">
              <!-- a site's name is an address: it keeps its case -->
              <span class="v" :class="g.site ? 'meta' : 'eyebrow'">{{ g.label }} · {{ g.tabs.length }}</span>
              <button v-if="g.site" class="lnk quiet" @click="closeStripTabs(g.tabs)">Close all {{ g.tabs.length }}</button>
            </div>
            <div v-for="t in g.tabs" :key="t.id" class="item" :class="{ on: t.on, hov: rows[at]?.id === t.id }"
                 :title="t.tip" @click="go(t)" @mousedown.middle.prevent="closeStripTab(t)">
              <TabIcon :tab="t" />
              <span class="v">{{ t.label }}</span>
              <span class="acts">
                <button v-if="t.web && (t.web.audible || t.web.muted)" class="iconbtn inline" :class="{ lit: !t.web.muted }"
                        :title="t.web.muted ? 'Unmute' : 'Mute'" @click.stop="toggleTabMute(t.id)">
                  <Icon :name="t.web.muted ? 'muted' : 'sound'" :size="12" />
                </button>
                <button v-if="!t.home" class="iconbtn inline" :class="t.pinned ? 'lit' : 'when-pointed'"
                        :title="t.pinned ? 'Unpin' : 'Pin'" @click.stop="pinStripTab(t)"><Icon name="pin" :size="10" /></button>
                <button v-if="!t.home" class="iconbtn inline when-pointed" title="Close" @click.stop="closeStripTab(t)"><Icon name="x" :size="10" /></button>
              </span>
            </div>
          </template>
          <div v-if="!rows.length" class="mlabel hint">No open tab is called that.</div>
        </div>
        <div class="sep"></div>
        <button class="item" @click="close(); newTab()"><Icon name="browser" :size="14" /><span class="v">New browser tab</span></button>
        <button v-if="repeatedPages.length" class="item" @click="closeStripTabs(repeatedPages)">
          <Icon name="copy" :size="14" /><span class="v">Close repeated pages</span><span class="meta">{{ repeatedPages.length }}</span>
        </button>
        <button v-if="canReopen" class="item" @click="close(); reopenClosedTab()">
          <Icon name="undo" :size="14" /><span class="v">Reopen the page closed last</span><span class="meta">Ctrl+Shift+T</span>
        </button>
        <template v-if="sessionHistory.length">
          <div class="mlabel eyebrow">Restore session</div>
          <button v-for="(sn, i) in sessionHistory" :key="sn.at + i" class="item" title="Reopen these tabs in the background"
                  @click="close(); restoreSession(i)">
            <Icon name="refresh" :size="14" /><span class="v">{{ sessionLabel(sn) }}</span>
          </button>
        </template>
      </div>
    </Teleport>
  </div>
</template>

<style scoped>
.alltabs { align-self: stretch; display: flex; flex: none; }
.stripbtn { min-width: 40px; height: 100%; padding: 0 var(--sp-4); gap: var(--sp-2); border: none; background: transparent; color: var(--tx2); cursor: pointer; display: inline-flex; align-items: center; justify-content: center; }
/* as wide for 9 tabs as for 99: the strip beside it keeps its width while tabs are closed */
.stripbtn .meta { min-width: 2ch; text-align: right; color: inherit; }
.stripbtn:hover { background: var(--hover); color: var(--tx); }
.stripbtn.on { background: var(--accentSoft); color: var(--accent); }
.tablist { position: fixed; width: 400px; max-height: min(680px, calc(100vh - 56px)); }
.find { flex: none; margin: var(--sp-1) var(--sp-1) var(--sp-2); }
.rows { flex: 0 1 auto; min-height: 90px; overflow-y: auto; display: flex; flex-direction: column; gap: 1px; }
.rows .mlabel { display: flex; align-items: center; gap: var(--sp-3); }
.rows .mlabel .v { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; line-height: 1.3; }
.acts { margin-left: auto; display: flex; flex: none; align-items: center; gap: 1px; }
.acts .lit { color: var(--accent); }
.acts .when-pointed { visibility: hidden; }
.item:hover .when-pointed { visibility: visible; }
</style>
