<script setup lang="ts">
// A link added by its address (design/sources.md). It goes to the site its
// address is on, whichever site the page is narrowed to, into a folder of that
// site — one it has, or a new one by its name.
import { computed, ref, watch } from 'vue'
import Combo from './Combo.vue'
import Dialog from './Dialog.vue'
import { addressKey } from '../data'
import { vFocus } from '../focus'
import { changeSources, siteOf, siteTyped, wholeAddress } from '../sources'

const props = defineProps<{ site: string }>() // the site asked from; '' for any
const emit = defineEmits<{ (e: 'close'): void; (e: 'added', domain: string): void }>()

const url = ref('')
const name = ref('')
const folder = ref('')
const bad = ref(false)
watch(url, () => { bad.value = false })

const typed = computed(() => siteTyped(url.value))
const domain = computed(() => typed.value || props.site)
const site = computed(() => siteOf(domain.value))
watch(domain, () => { folder.value = '' }) // a folder is one site's
const twin = computed(() => (typed.value
  ? site.value?.bookmarks.find((b) => addressKey(b.url) === addressKey(wholeAddress(url.value))) : undefined))

async function add() {
  if (!typed.value) {
    bad.value = true
    return
  }
  const at = domain.value, s = site.value
  const to = s?.folders.find((f) => f.toLowerCase() === folder.value.toLowerCase()) ?? folder.value
  const address = wholeAddress(url.value)
  const link = { name: name.value.trim() || address, url: address, folder: to }
  const ok = await changeSources(`Added to ${at}${to ? `, in "${to}"` : ''}`, { sites: { [at]: {
    bookmarks: [...(s?.bookmarks ?? []), link],
    folders: to && !s?.folders.includes(to) ? [...(s?.folders ?? []), to] : s?.folders ?? [],
  } } })
  if (ok) emit('added', at)
}
</script>

<template>
  <Dialog open title="Add a link" form @close="emit('close')" @submit="add">
    <div class="form">
      <span class="flabel">Address</span>
      <input v-model="url" v-focus class="in" :class="{ bad }" :placeholder="`https://${site?.domain ?? ''}`" spellcheck="false" />
      <span class="flabel">Name</span>
      <input v-model="name" class="in" spellcheck="false" />
      <span class="flabel">Site</span>
      <span class="where" :title="domain">{{ domain || 'the one its address is on' }}</span>
      <span class="flabel">Folder</span>
      <Combo v-model="folder" :suggestions="site?.folders ?? []" wide placeholder="No folder — type a name to make one" />
    </div>
    <div class="said">
      <span v-if="bad" class="err">Type the link's address first.</span>
      <span v-else-if="twin" class="hint warn">Saved there already: {{ twin.name }}</span>
      <span v-else-if="site && typed && typed !== props.site && props.site" class="hint warn">This address is on another site, so the link goes there.</span>
      <span v-else-if="typed && !site" class="hint">A new site in the list.</span>
    </div>
    <template #actions>
      <button type="button" class="btn ghost" @click="emit('close')">Cancel</button>
      <button class="btn accent">Add link</button>
    </template>
  </Dialog>
</template>

<style scoped>
.form { grid-template-columns: 76px minmax(0, 1fr); margin-top: var(--sp-5); }
.where { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font: 500 var(--fs-ui)/var(--h-ctl) var(--sans); color: var(--tx2); }
/* kept, so an answer never moves the buttons */
.said { height: 18px; margin-top: var(--sp-4); overflow: hidden; white-space: nowrap; }
.said .hint { display: block; overflow: hidden; text-overflow: ellipsis; }
.warn { color: var(--warn); }
</style>
