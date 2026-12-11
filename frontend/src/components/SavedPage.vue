<script setup lang="ts">
// What the star in the browser's toolbar opens (design/sources.md). Pressing it
// SAVES the page at once — under its own domain, into the folder a page of that
// site was last saved into — and this panel is where the name and the folder
// are changed, or the page is taken back out. It stays with the page the star
// was pressed on, wherever its tab goes meanwhile.
import { computed, onBeforeUnmount, ref } from 'vue'
import Icon from './Icon.vue'
import { api } from '../api'
import type { Bookmark, SitePrefs } from '../data'
import { vFocus } from '../focus'
import { showSources } from '../nav'
import { siteOf, sourcesPage, writeSources } from '../sources'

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
  if (to) void write(() => (link.value && link.value.name !== to ? { bookmarks: changed({ name: to }) } : null))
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
</style>
