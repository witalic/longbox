<script setup lang="ts">
// What a site's "Copy its folders" panel holds (design/sources.md): the other
// sites, to tick, each given the folders of this one it has not got — empty,
// after its own, in this site's order. No link goes anywhere.
import { computed, reactive, ref } from 'vue'
import Icon from './Icon.vue'
import { changeSources, many } from '../sources'
import { store } from '../store'
import { vFocus } from '../focus'
import type { Source } from '../data'

const props = defineProps<{ from: Source }>()
const emit = defineEmits<{ (e: 'done'): void }>()

const lacking = (s: Source) => props.from.folders.filter((f) => !s.folders.some((g) => g.toLowerCase() === f.toLowerCase()))
const others = computed(() => store.sources.filter((s) => s.domain !== props.from.domain))
const open = computed(() => others.value.filter((s) => lacking(s).length))
const q = ref('')
const listed = computed(() => open.value.filter((s) => s.domain.includes(q.value.trim().toLowerCase())))
const ticked = reactive(new Set<string>())
const toggle = (domain: string) => (ticked.has(domain) ? ticked.delete(domain) : ticked.add(domain))
const allTicked = computed(() => listed.value.every((s) => ticked.has(s.domain)))
function tickListed() {
  const on = !allTicked.value
  for (const s of listed.value) on ? ticked.add(s.domain) : ticked.delete(s.domain)
}

async function copy() {
  const to = open.value.filter((s) => ticked.has(s.domain))
  if (!to.length) return
  emit('done')
  const n = props.from.folders.length
  await changeSources(`The ${many(n, 'folder')} of ${props.from.domain} ${n === 1 ? 'is' : 'are'} on ${to.length === 1 ? to[0].domain : `${to.length} more sites`} now`,
    { sites: Object.fromEntries(to.map((s) => [s.domain, { folders: [...s.folders, ...lacking(s)] }])) })
}
</script>

<template>
  <div class="eyebrow mlabel">Copy {{ from.folders.length === 1 ? 'its folder' : `its ${from.folders.length} folders` }}, without links, to</div>
  <template v-if="open.length">
    <div v-if="open.length > 6" class="find">
      <input v-model="q" v-focus class="in small" placeholder="Find a site…" spellcheck="false" />
    </div>
    <div class="sites scroll">
      <button v-if="listed.length > 1" class="item" @click="tickListed">
        <span class="fbox" :class="{ on: allTicked }"><Icon v-if="allTicked" name="check" :size="10" /></span>
        <span class="v">All {{ listed.length }}{{ q.trim() ? ' found' : '' }}</span>
      </button>
      <button v-for="s in listed" :key="s.domain" class="item" :title="`It gets: ${lacking(s).join(', ')}`" @click="toggle(s.domain)">
        <span class="fbox" :class="{ on: ticked.has(s.domain) }"><Icon v-if="ticked.has(s.domain)" name="check" :size="10" /></span>
        <span class="v">{{ s.domain }}</span><span class="meta">+{{ lacking(s).length }}</span>
      </button>
      <div v-if="!listed.length" class="hint none">No site matches.</div>
    </div>
  </template>
  <div v-else class="hint none">Every other site has these folders already.</div>
  <div v-if="others.length > open.length && open.length" class="hint none">{{ many(others.length - open.length, 'site') }} {{ others.length - open.length === 1 ? 'has' : 'have' }} them all already.</div>
  <template v-if="ticked.size">
    <div class="sep"></div>
    <div class="go"><button class="btn accent" @click="copy"><Icon name="copy" :size="14" />Copy to {{ many(ticked.size, 'site') }}</button></div>
  </template>
</template>

<style scoped>
.find { padding: var(--sp-1); }
.find .in { width: 100%; }
.sites { display: flex; flex-direction: column; gap: 1px; max-height: 320px; }
.none { padding: var(--sp-1) 10px; }
.go { display: flex; justify-content: flex-end; padding: var(--sp-1); }
</style>
