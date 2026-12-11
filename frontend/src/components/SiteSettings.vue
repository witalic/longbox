<script setup lang="ts">
// Sources → a site's settings (design/sources.md): everything kept about one
// site but its links — its homepage, its group, whether the browser's rail
// shows it, its recipe, its logins, what it left in the browser — and taking
// it off the list.
import { computed, ref, watch } from 'vue'
import Combo from './Combo.vue'
import Dialog from './Dialog.vue'
import SourcesLogins from './SourcesLogins.vue'
import { api } from '../api'
import { askConfirm } from '../confirm'
import type { Source } from '../data'
import { changeSources, clearCookies, clearSiteData, many, removeSites, siteOf, withGroup, writeSources } from '../sources'
import { sourceGroupNames, store } from '../store'

const props = defineProps<{ domain: string }>()
const emit = defineEmits<{ (e: 'close'): void; (e: 'open', site: Source): void }>()

const site = computed(() => siteOf(props.domain))
watch(site, (s) => { if (!s) emit('close') }) // it is gone from the list

const home = ref('')
watch(() => site.value?.homepage, (h) => { home.value = h ?? '' }, { immediate: true })
async function commitHome() {
  const value = home.value.trim()
  if (!site.value || value === site.value.homepage) return
  if (value && !/^https?:\/\//i.test(value)) {
    store.error = 'A homepage is an http(s) address.'
    home.value = site.value.homepage
    return
  }
  await writeSources(() => api.putSourcePrefs(props.domain, { homepage: value }))
}
// A name typed that does not exist yet CREATES the group: filing a site only
// into groups made somewhere else is not filing, it is paperwork.
function setGroup(name: string) {
  const group = name.trim()
  void changeSources('', { sites: { [props.domain]: { group } }, ...withGroup(group) })
}
function toggleShown() {
  if (site.value) void writeSources(() => api.putSourcePrefs(props.domain, { frozen: !site.value!.frozen }))
}

async function forgetRecipe() {
  const ok = await askConfirm({
    title: 'Forget recipe', danger: true, okLabel: 'Forget',
    message: `Forget everything learned about ${props.domain}? Its titles are untouched; you'll teach the fields again on the next capture.`,
  })
  if (!ok) return
  await writeSources(async () => {
    await api.removeRecipe(props.domain)
    return api.sources() // titles do not change with it: only the list of sites does
  })
}

// What it left in the browser, counted by the shell; a window with no shell
// has no browser to count.
const hasShell = !!window.longbox
const cookies = ref<number | null>(null)
async function count() {
  try {
    cookies.value = (await window.longbox?.siteData(props.domain))?.cookies ?? null
  } catch { /* nothing counted: the row says so */ }
}
void count()
const left = computed(() => (!hasShell ? 'The browser runs in the desktop app'
  : `${cookies.value === null ? 'Cookies' : many(cookies.value, 'cookie')}, site storage and cached pages`))
async function clear(what: typeof clearCookies) {
  await what([props.domain])
  await count()
}
</script>

<template>
  <Dialog v-if="site" open :title="domain" size="wide" @close="emit('close')">
    <div class="cards scroll">
      <div class="card">
        <div class="srow"><div class="what"><b>Homepage</b><span class="hint">Where its name leads</span></div>
          <input v-model="home" class="in mono" :placeholder="`https://${domain}/`" spellcheck="false"
                 @keydown.enter="($event.target as HTMLInputElement).blur()" @blur="commitHome" />
          <button class="btn" title="Open it in the browser" @click="emit('open', site)">Open</button></div>
        <div class="srow"><div class="what"><b>Group</b></div>
          <div class="pick"><Combo :model-value="site.group" :suggestions="sourceGroupNames()" wide lazy
                                   placeholder="No group — type a name to create one" @update:model-value="setGroup" /></div></div>
        <div class="srow"><div class="what"><b>Show in the browser's side panel</b><span class="hint">Hidden, it keeps its recipe and its links</span></div>
          <button class="toggle" :class="{ on: !site.frozen }" role="switch" :aria-checked="!site.frozen" @click="toggleShown"></button></div>
      </div>
      <div class="card">
        <div class="srow"><div class="what"><b>Recipe</b><span class="hint" :title="site.fields.join(', ')">{{
          site.hasRecipe ? `Version ${site.recipeVer} reads ${site.fields.join(', ')}` : 'Not learned yet: capture a title from this site' }}</span></div>
          <button v-if="site.hasRecipe" class="btn" @click="forgetRecipe">Forget…</button></div>
        <div class="srow"><div class="what"><b>Left in the browser</b><span class="hint">{{ left }}</span></div>
          <template v-if="hasShell">
            <button v-if="cookies" class="btn" @click="clear(clearCookies)">Clear cookies…</button>
            <button class="btn" @click="clear(clearSiteData)">Clear all…</button>
          </template></div>
      </div>
      <SourcesLogins :domain="domain" :homepage="site.homepage" />
      <div class="card">
        <div class="srow"><div class="what"><b>Remove this site from the list</b><span class="hint">{{
          site.titles ? `Its ${many(site.titles, 'title')} keep their links to it` : 'Its saved links are kept, and not shown' }}</span></div>
          <button class="btn danger" @click="removeSites([domain])">Remove…</button></div>
      </div>
    </div>
    <template #actions><button class="btn" @click="emit('close')">Done</button></template>
  </Dialog>
</template>

<style scoped>
.cards { display: flex; flex-direction: column; gap: var(--sp-4); }
.srow > .in, .pick { width: 250px; flex: none; }
.srow > .btn { flex: none; }
.what > .hint { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.toggle { border: none; padding: 0; }
</style>
