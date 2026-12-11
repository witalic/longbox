<script setup lang="ts">
// What the star in the browser's toolbar opens (design/sources.md). Pressing it
// SAVES the page at once — under its own domain, into the folder a page of that
// site was last saved into — and this panel is where the name and the folder
// are changed, the page is put on the pages of values (design/value-pages.md),
// or it is taken back out. It stays with the page the star was pressed on,
// wherever its tab goes meanwhile.
import { computed, onBeforeUnmount, ref } from 'vue'
import Icon from './Icon.vue'
import ValueMark from './ValueMark.vue'
import { api } from '../api'
import type { Bookmark, SitePrefs } from '../data'
import { vFocus } from '../focus'
import { showSources } from '../nav'
import { findValues, follow, namedIn, onPage, pagesOf, refreshPageLinks, tie, untie, type ValueHit } from '../pagelinks'
import { siteOf, sourcesPage, writeSources } from '../sources'
import { store } from '../store'

const props = defineProps<{ domain: string; url: string; title: string }>()
const emit = defineEmits<{ (e: 'close'): void }>()

const { domain, url } = props
const site = computed(() => siteOf(domain))
const link = computed(() => site.value?.bookmarks.find((b) => b.url === url))
const folders = computed(() => [...(site.value?.folders ?? []), ''])
const countIn = (folder: string) => site.value?.bookmarks.filter((b) => (b.folder || '') === folder).length ?? 0

// built when its turn comes, on the list as it is then; null: nothing to write
function write(build: () => SitePrefs | null): Promise<boolean> {
  return writeSources(() => {
    const prefs = build()
    return prefs && api.putSourcePrefs(domain, prefs)
  })
}
const changed = (change: Partial<Bookmark>) =>
  (site.value?.bookmarks ?? []).map((b) => (b === link.value ? { ...b, ...change } : b))

const name = ref(link.value?.name ?? (props.title || url).slice(0, 80))
if (domain && url && !link.value) {
  void write(() => (link.value ? null : {
    bookmarks: [...(site.value?.bookmarks ?? []), { name: name.value, url, folder: site.value?.saveTo ?? '' }],
  })).then((ok) => { if (!ok) emit('close') }) // why is told by the error
}

function rename() {
  const to = name.value.trim()
  if (!to) return
  let renamed = false
  void write(() => {
    renamed = !!link.value && link.value.name !== to
    return renamed ? { bookmarks: changed({ name: to }) } : null
  }).then((ok) => { if (ok && renamed && link.value) void follow(url, link.value) }) // its pages call it so too
}
onBeforeUnmount(rename) // a click outside closes the panel before the field hears it is left

// the site remembers the folder: its next page is saved there
function file(folder: string) {
  void write(() => (link.value ? { bookmarks: changed({ folder }), saveTo: folder } : null))
}
const adding = ref(false)
const fresh = ref('')
function addFolder() {
  const typed = fresh.value.trim()
  adding.value = false
  fresh.value = ''
  if (!typed) return
  void write(() => {
    if (!link.value) return null
    const had = site.value?.folders ?? []
    const folder = had.find((f) => f.toLowerCase() === typed.toLowerCase()) ?? typed
    return { bookmarks: changed({ folder }), saveTo: folder, folders: had.includes(folder) ? had : [...had, folder] }
  })
}
function dropFolder() {
  fresh.value = '' // the blur that follows then has nothing to add
  adding.value = false
}

// the pages it is on, and the values to put it on: named in it, or found
void refreshPageLinks()
const what = (field: string) => store.fields.find((f) => f.id === field)?.label ?? field
const on = computed(() => (link.value ? pagesOf(url) : []))
const tq = ref('')
const hits = computed(() => {
  const b = link.value
  if (!b) return []
  return (tq.value.trim() ? findValues(tq.value, 8) : namedIn(b)).filter((h) => !onPage(url, h.field, h.value))
})
async function tieTo(h: ValueHit) {
  if (link.value && await tie([link.value], h.field, h.value)) tq.value = ''
}

async function remove() {
  await write(() => (link.value ? { bookmarks: site.value!.bookmarks.filter((b) => b !== link.value) } : null))
  emit('close')
}
function inSources() {
  sourcesPage.site = site.value?.domain ?? ''
  showSources()
  emit('close')
}
</script>

<template>
  <div class="sp">
    <div class="band">
      <Icon name="star" :size="16" :fill="link ? 'currentColor' : 'none'" class="si" />
      <span class="t">{{ !domain ? 'Save a page' : link ? 'Page saved' : 'Saving the page…' }}<small class="meta">{{
        domain || 'no site' }}</small></span>
    </div>
    <div v-if="!domain" class="hint say">A page is saved under its site — this one is of none.</div>
    <template v-else-if="link">
      <div class="sec">
        <div class="eyebrow plbl">NAME</div>
        <div class="name"><input v-model="name" class="in" spellcheck="false" @change="rename" @keydown.enter="emit('close')" /></div>
      </div>
      <div class="sec">
        <div class="eyebrow plbl">FOLDER ON THIS SITE</div>
        <div class="list picks scroll">
          <button v-for="f in folders" :key="f" class="row dense" role="radio" :aria-checked="(link.folder || '') === f"
                  :title="f || 'No folder'" @click="file(f)">
            <span class="radio" :class="{ on: (link.folder || '') === f }"></span>
            <Icon v-if="f" name="folder" :size="14" />
            <span class="main">{{ f || 'No folder' }}</span>
            <span class="meta">{{ countIn(f) }}</span>
          </button>
          <div v-if="adding" class="newf">
            <input v-model="fresh" v-focus class="in small" placeholder="Name the folder, then Enter" spellcheck="false"
                   @keydown.enter="addFolder" @keydown.esc.stop="dropFolder" @blur="addFolder" />
          </div>
          <button v-else class="row dense add" @click="adding = true">
            <Icon name="plus" :size="14" /><span class="main">New folder</span></button>
        </div>
      </div>
      <div class="sec">
        <div class="eyebrow plbl">ON THE PAGES OF</div>
        <div v-if="on.length" class="onpg">
          <span v-for="l in on" :key="l.field + l.value" class="chip rm" :title="`${l.value} — ${what(l.field)}`">
            <ValueMark :field="l.field" :value="l.value" /><span class="v">{{ l.value }}</span>
            <button class="iconbtn inline" title="Untie — it stays saved" @click="untie(url, l.field, l.value)"><Icon name="x" :size="10" /></button>
          </span>
        </div>
        <div class="tfind"><div class="inbox"><Icon name="search" :size="14" />
          <input v-model="tq" class="in small" placeholder="Tie it to an author, a tag…" spellcheck="false"
                 @keydown.enter="tq.trim() && hits[0] && tieTo(hits[0])" /></div></div>
        <div v-if="hits.length" class="list hits">
          <button v-for="h in hits" :key="h.field + h.value" class="row dense" :title="`Put it on the page of ${h.value}`" @click="tieTo(h)">
            <ValueMark :field="h.field" :value="h.value" /><span class="main">{{ h.value }}</span><span class="meta">{{ h.what }} · {{ h.n }}</span>
          </button>
        </div>
      </div>
    </template>
    <div v-if="link" class="lfoot">
      <button class="btn small ghost danger" @click="remove">Remove</button>
      <span class="gap"></span>
      <button class="btn small ghost" @click="inSources"><Icon name="sources" :size="12" />All of this site's</button>
    </div>
  </div>
</template>

<style scoped>
.sp { width: 320px; --edge: var(--sp-5); }
.si { color: var(--fav); }
.t { flex: 1; min-width: 0; font: 600 var(--fs-body)/1.2 var(--sans); color: var(--tx); }
.t small { display: block; margin-top: 3px; overflow: hidden; text-overflow: ellipsis; line-height: 1.3; }
.say { padding: var(--sp-4) var(--sp-5); }
.sec { padding: var(--sp-3) var(--sp-2); }
.sec + .sec { border-top: 1px solid var(--line); }
.plbl { margin: 2px 10px var(--sp-2); }
.name { padding: 0 10px var(--sp-1); }
/* eight rows, then it scrolls: a site with many folders must not push the foot off the window */
.picks { max-height: 247px; }
.newf { display: flex; align-items: center; flex: none; height: var(--h-ctl); padding: 0 10px; }
.lfoot { border-radius: 0 0 var(--r-box) var(--r-box); }
.gap { flex: 1; }
.onpg { display: flex; flex-wrap: wrap; gap: var(--sp-2); padding: 0 10px var(--sp-3); }
.onpg > .chip { max-width: 100%; }
.tfind { padding: 0 10px; }
.tfind .inbox { width: 100%; }
.hits { margin-top: var(--sp-1); }
</style>
