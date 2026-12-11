<script setup lang="ts">
// Sources → Manage sites (design/sources.md): the sites themselves, in a window
// over the links — the groups they are in and their order, which the browser's
// rail follows; which of them the rail shows; what longbox learned of each; and
// clearing or removing several at once. One site's settings are a window of
// their own (SiteSettings.vue).
import { computed, onMounted, reactive, ref, watch } from 'vue'
import Dialog from './Dialog.vue'
import Dropdown from './Dropdown.vue'
import Icon from './Icon.vue'
import MenuButton from './MenuButton.vue'
import PlaceMenu from './PlaceMenu.vue'
import SearchBox from './SearchBox.vue'
import { api } from '../api'
import { askConfirm } from '../confirm'
import { movedBefore, type Source } from '../data'
import { vFocus } from '../focus'
import { changeSources, clearCookies, clearSiteData, many, removeSites, withGroup } from '../sources'
import { sourceGroupNames, store } from '../store'

defineProps<{ site: string }>() // the site to open on
const emit = defineEmits<{ (e: 'close'): void; (e: 'settings', domain: string): void; (e: 'links', domain: string): void; (e: 'open', site: Source): void }>()

// what is dragged, and where it would land: by a site, by a group's line, or in the group
const drag = ref<{ sites?: Source[]; group?: string } | null>(null)
const landing = ref<{ by: string; how: 'before' | 'after' | 'into' } | null>(null)
const naming = ref<string | null>(null) // a group's name while it is typed over; '' for a new one

const q = ref('')
const needle = computed(() => q.value.trim().toLowerCase())
const show = ref('all')
const passes = (s: Source) => (show.value === 'recipe' ? s.hasRecipe : show.value === 'norecipe' ? !s.hasRecipe
  : show.value === 'hidden' ? s.frozen : true) && s.domain.toLowerCase().includes(needle.value)
const SHOW = [['all', 'All sites'], ['recipe', 'With a recipe'], ['norecipe', 'Without a recipe'], ['hidden', 'Hidden in the browser']]
const shows = computed(() => SHOW.map(([v, l]) => ({ v, l })))
const narrowed = computed(() => !!needle.value || show.value !== 'all')

const shut = reactive(new Set<string>()) // groups folded here
const isShut = (name: string) => !needle.value && shut.has(name)
function fold(name: string) {
  if (needle.value || naming.value !== null) return
  if (shut.has(name)) shut.delete(name)
  else shut.add(name)
}
// in the owner's order; an empty group still shows while nothing narrows the
// list — it is where a site is dragged into
const groups = computed(() => [...sourceGroupNames(), ''].map((name) => ({
  name, sites: store.sources.filter((s) => (s.group || '') === name && passes(s)),
})).filter((g) => g.sites.length || (g.name ? !narrowed.value : !!drag.value?.sites)))
const listed = computed(() => groups.value.flatMap((g) => g.sites))
const seen = computed(() => groups.value.flatMap((g) => (isShut(g.name) ? [] : g.sites)))

// ---- picking several ----
const ticks = reactive(new Set<string>())
const picked = computed(() => listed.value.filter((s) => ticks.has(s.domain)))
watch(listed, (l) => { for (const d of ticks) if (!l.some((s) => s.domain === d)) ticks.delete(d) })
let anchor = ''
function tick(s: Source, e: MouseEvent) {
  const order = seen.value.map((x) => x.domain)
  if (e.shiftKey && order.includes(anchor)) {
    const [a, b] = [order.indexOf(anchor), order.indexOf(s.domain)].sort((x, y) => x - y)
    for (const d of order.slice(a, b + 1)) ticks.add(d)
  } else if (!ticks.delete(s.domain)) ticks.add(s.domain)
  anchor = s.domain
}
const held = (sites: Source[]) => sites.filter((s) => ticks.has(s.domain)).length
function tickAll(sites: Source[]) {
  const on = held(sites) < sites.length
  for (const s of sites) if (on) ticks.add(s.domain); else ticks.delete(s.domain)
}
const domains = computed(() => picked.value.map((s) => s.domain))
const nowIn = computed(() => {
  const at = new Set(picked.value.map((s) => s.group || ''))
  return at.size === 1 ? [...at][0] : null
})
const places = computed(() => sourceGroupNames().map((name) =>
  ({ name, count: store.sources.filter((s) => s.group === name).length })))

const untick = (sites: Source[]) => sites.forEach((s) => ticks.delete(s.domain))
const are = (n: number) => (n === 1 ? 'is' : 'are')
const called = (l: Source[]) => (l.length === 1 ? l[0].domain : many(l.length, 'site'))
async function moveTo(sites: Source[], group: string) {
  const sitesIn = Object.fromEntries(sites.map((s) => [s.domain, { group }]))
  const said = `${called(sites)} ${are(sites.length)} in ${group ? `"${group}"` : 'no group'} now`
  if (await changeSources(said, { sites: sitesIn, ...withGroup(group) })) untick(sites)
}
async function showThem(sites: Source[], on: boolean) {
  const said = `${called(sites)} ${are(sites.length)} ${on ? 'shown' : 'hidden'} in the browser's side panel`
  if (await changeSources(said, { sites: Object.fromEntries(sites.map((s) => [s.domain, { frozen: !on }])) })) untick(sites)
}
async function remove() {
  if (await removeSites(domains.value)) ticks.clear()
}

// ---- groups: a new one, its name, its order ----
const nameTo = ref('')
function startName(group: string) {
  naming.value = group
  nameTo.value = group
  if (!group) { q.value = ''; show.value = 'all' }
}
async function named() {
  const from = naming.value, to = nameTo.value.trim()
  naming.value = null
  if (from === null || !to || to === from) return
  if (sourceGroupNames().some((g) => g !== from && g.toLowerCase() === to.toLowerCase())) {
    store.error = `A group called "${to}" is there already.`
  } else if (!from) await changeSources('', withGroup(to))
  else {
    await changeSources('', {
      groups: sourceGroupNames().map((g) => (g === from ? to : g)),
      sites: Object.fromEntries(store.sources.filter((s) => s.group === from).map((s) => [s.domain, { group: to }])),
    }, () => api.renameSourceGroup(from, to))
  }
}
async function dropGroup(group: string) {
  const sites = store.sources.filter((s) => s.group === group)
  const ok = await askConfirm({
    title: 'Delete group', okLabel: 'Delete',
    message: `Delete "${group}"?${sites.length ? ` Its ${many(sites.length, 'site')} stay, in no group.` : ''}`,
  })
  if (ok) {
    await changeSources('', {
      groups: sourceGroupNames().filter((g) => g !== group),
      sites: Object.fromEntries(sites.map((s) => [s.domain, { group: '' }])),
    }, () => api.deleteSourceGroup(group))
  }
}

// ---- dragging: sites into an order or another group, a group among the others ----
const half = (e: DragEvent) => {
  const box = (e.currentTarget as HTMLElement).getBoundingClientRect()
  return e.clientY > box.top + box.height / 2 ? 'after' as const : 'before' as const
}
const markOf = (by: string) => (landing.value?.by === by ? landing.value.how : '')
function lift(s: Source) {
  drag.value = { sites: ticks.has(s.domain) ? picked.value : [s] }
}
function overSite(s: Source, e: DragEvent) {
  if (!drag.value?.sites || narrowed.value) return
  e.preventDefault()
  landing.value = { by: `s ${s.domain}`, how: half(e) }
}
function overGroup(group: string, e: DragEvent) {
  if (!drag.value || (drag.value.group !== undefined && !group)) return
  e.preventDefault()
  landing.value = { by: `g ${group}`, how: drag.value.sites ? 'into' : half(e) }
}
function end() {
  drag.value = landing.value = null
}
async function land(group: string, target?: Source) {
  const what = drag.value, at = landing.value
  end()
  if (!what || !at) return
  if (what.group !== undefined) {
    const names = sourceGroupNames()
    const to = names.indexOf(group) + (at.how === 'after' ? 1 : 0)
    if (what.group !== group) await changeSources('The order is changed', { groups: movedBefore(names, names.indexOf(what.group), to) })
    return
  }
  const sites = what.sites!
  if (target && sites.some((s) => s.domain === target.domain)) return
  const moving = new Set(sites.map((s) => s.domain))
  const rest = store.sources.filter((s) => !moving.has(s.domain))
  let i = target ? rest.indexOf(target) + (at.how === 'after' ? 1 : 0) : rest.map((s) => s.group || '').lastIndexOf(group) + 1
  if (!target && !i) i = rest.length
  const order = [...rest.slice(0, i), ...sites, ...rest.slice(i)].map((s) => s.domain)
  const moved = sites.filter((s) => (s.group || '') !== group)
  await changeSources(moved.length ? `${called(moved)} ${are(moved.length)} in ${group ? `"${group}"` : 'no group'} now` : 'The order is changed',
    { order, sites: Object.fromEntries(moved.map((s) => [s.domain, { group }])) })
}

// ---- the keyboard, and the site it was opened on ----
function onClose() {
  if (ticks.size) ticks.clear()
  else emit('close')
}
const list = ref<HTMLElement | null>(null)
onMounted(() => list.value?.querySelector('.tr.fresh')?.scrollIntoView({ block: 'center' }))
</script>

<template>
  <Dialog open title="Manage sites" size="large" @close="onClose">
    <div class="band">
      <span class="title">Manage sites</span>
      <span class="count">{{ many(listed.length, 'site') }}</span>
      <div class="right">
        <template v-if="picked.length">
          <span class="meta hot">{{ picked.length }} selected</span>
          <button v-if="picked.length < listed.length" class="btn ghost" title="Select every site listed" @click="tickAll(listed)">All {{ listed.length }}</button>
          <MenuButton v-slot="{ close }" label="Move to group" icon="grid" tone="accent" title="Put them in a group" :width="264">
            <PlaceMenu kind="group" :label="`Move ${many(picked.length, 'site')} to`" :places="places" :now="nowIn"
                       @pick="close(); moveTo(picked, $event)" />
          </MenuButton>
          <MenuButton v-slot="{ close }" label="Show or hide" icon="eye" title="Whether the browser's side panel shows them">
            <div class="eyebrow mlabel">In the browser's side panel</div>
            <button class="item" @click="close(); showThem(picked, true)"><Icon name="eye" :size="14" /><span class="v">Show {{ many(picked.length, 'site') }}</span></button>
            <button class="item" @click="close(); showThem(picked, false)"><Icon name="eyeoff" :size="14" /><span class="v">Hide {{ many(picked.length, 'site') }}</span></button>
          </MenuButton>
          <MenuButton v-slot="{ close }" label="Clear or remove" icon="trash" tone="danger" title="What they left in the browser, or the sites themselves" :width="264">
            <button class="item" @click="close(); clearCookies(domains)"><span class="v">Clear cookies…</span></button>
            <button class="item" @click="close(); clearSiteData(domains)"><span class="v">Clear browser data…</span></button>
            <div class="sep"></div>
            <button class="item danger" @click="close(); remove()"><Icon name="trash" :size="14" /><span class="v">Remove {{ many(picked.length, 'site') }}…</span></button>
          </MenuButton>
          <button class="btn ghost" @click="ticks.clear()">Cancel</button>
        </template>
        <template v-else>
          <SearchBox v-model="q" :width="220" placeholder="Find a site…" />
          <div class="showpick"><Dropdown :model-value="show" block label="Show" :options="shows" @update:model-value="show = String($event)" /></div>
          <button class="btn" @click="startName('')"><Icon name="plus" :size="14" />New group</button>
        </template>
      </div>
    </div>

    <div ref="list" class="sites scroll">
      <div class="table flush tree">
        <div class="th"><span></span><span class="eyebrow">Site</span><span class="eyebrow">Recipe</span><span class="eyebrow">In browser</span><span></span></div>
        <div v-if="naming === ''" class="grp head new">
          <Icon name="grid" :size="14" />
          <input v-model="nameTo" v-focus class="in small" placeholder="Name the group, then Enter" spellcheck="false"
                 @keydown.enter="named" @keydown.esc.stop="naming = null" @blur="named" />
        </div>
        <template v-for="g in groups" :key="g.name">
          <div class="grp head link" :class="[{ shut: isShut(g.name) }, markOf(`g ${g.name}`)]"
               :draggable="!!g.name && naming === null" @click="fold(g.name)"
               @dragstart="drag = { group: g.name }" @dragend="end" @dragover="overGroup(g.name, $event)" @drop.prevent="land(g.name)">
            <span v-if="g.name" class="grip"><Icon name="more" :size="14" /></span>
            <button class="check" :title="g.sites.length ? `Select all ${g.sites.length}` : ''" @click.stop="tickAll(g.sites)">
              <span class="fbox" :class="{ on: held(g.sites) }"><Icon v-if="held(g.sites)" :name="held(g.sites) === g.sites.length ? 'check' : 'minus'" :size="10" /></span>
            </button>
            <Icon name="chevron" :size="12" class="chev" /><Icon name="grid" :size="14" />
            <input v-if="g.name && naming === g.name" v-model="nameTo" v-focus class="in small" spellcheck="false" @click.stop
                   @keydown.enter="named" @keydown.esc.stop="naming = null" @blur="named" />
            <template v-else><span class="name" :title="g.name">{{ g.name || 'No group' }}</span><span class="meta">{{ g.sites.length }}</span></template>
            <span v-if="g.name" class="right"><span class="acts">
              <button class="iconbtn small plain" title="Rename" @click.stop="startName(g.name)"><Icon name="edit" :size="14" /></button>
              <button class="iconbtn small plain danger" title="Delete the group, keep its sites" @click.stop="dropGroup(g.name)"><Icon name="trash" :size="14" /></button>
            </span></span>
          </div>
          <template v-if="!isShut(g.name)">
            <div v-for="s in g.sites" :key="s.domain" class="tr two link"
                 :class="[{ on: ticks.has(s.domain), fresh: s.domain === site }, markOf(`s ${s.domain}`)]"
                 draggable="true" @click="tick(s, $event)" @dblclick="emit('settings', s.domain)"
                 @dragstart="lift(s)" @dragend="end" @dragover="overSite(s, $event)" @drop.prevent="land(g.name, s)">
              <span class="grip"><Icon name="more" :size="14" /></span>
              <button class="check" title="Shift-click selects everything in between" @click.stop="tick(s, $event)" @dblclick.stop>
                <span class="fbox" :class="{ on: ticks.has(s.domain) }"><Icon v-if="ticks.has(s.domain)" name="check" :size="10" /></span>
              </button>
              <div class="main">
                <b :title="s.domain">{{ s.domain }}</b>
                <span class="hint">{{ many(s.titles, 'title') }} · <button v-if="s.bookmarks.length" class="lnk quiet" title="Show them"
                  @click.stop="emit('links', s.domain)">{{ many(s.bookmarks.length, 'link') }}</button><template v-else>no links</template></span>
              </div>
              <span class="fig" :class="{ dim: !s.hasRecipe }" :title="s.hasRecipe ? `Reads ${s.fields.join(', ')}` : 'longbox has not been taught to read this site'">{{
                s.hasRecipe ? `v${s.recipeVer} · ${many(s.fields.length, 'field')}` : 'none' }}</span>
              <div class="sw"><button class="toggle" :class="{ on: !s.frozen }" role="switch" :aria-checked="!s.frozen"
                :title="s.frozen ? 'Hidden in the side panel of the browser' : 'Shown in the side panel of the browser'"
                @click.stop="showThem([s], s.frozen)" @dblclick.stop></button></div>
              <div class="rowacts">
                <button class="iconbtn small plain" title="Open its homepage in the browser" @click.stop="emit('open', s)" @dblclick.stop><Icon name="browser" :size="14" /></button>
                <button class="btn small" @click.stop="emit('settings', s.domain)" @dblclick.stop>Settings</button>
              </div>
            </div>
          </template>
        </template>
      </div>
      <div v-if="!groups.length" class="hint none">{{ needle ? 'No site matches.' : 'No site here.' }}</div>
    </div>
    <div class="lfoot"><span class="right"><button class="btn" @click="emit('close')">Done</button></span></div>
  </Dialog>
</template>

<style scoped>
.right > * { flex: none; }
.right > .sbox { flex: 0 1 220px; }
.showpick { width: 190px; }
.sites { flex: 1; min-height: 0; scrollbar-gutter: stable; scroll-padding-top: calc(var(--h-row) + var(--h-ctl)); }
.table { --cols: 14px minmax(0, 1fr) 150px 92px 118px; }
.th { position: sticky; top: 0; z-index: var(--z-sticky); background: var(--panel); }
.th > :nth-child(2) { padding-left: 22px; }
.grp, .grp.head { background: var(--bg2); }
.grp.head { top: var(--h-ctl); }
/* its icon where the others' are */
.grp.new { padding-left: calc(var(--edge) + 46px); }
.sw { display: flex; }
.toggle { border: none; padding: 0; }
.rowacts { display: flex; align-items: center; justify-content: flex-end; gap: var(--sp-1); }
.hint .lnk { font: inherit; }
.none { padding: var(--sp-4) var(--edge); }
</style>
