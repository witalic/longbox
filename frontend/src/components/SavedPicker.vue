<script setup lang="ts">
// What a value page's "From saved links" panel holds (design/value-pages.md):
// the saved links, by site in the order the Sources page has them — those
// named for the value at first, any other by a search. A tick puts one on the
// page being edited, an untick takes it off; Save keeps it.
import { computed, ref } from 'vue'
import Icon from './Icon.vue'
import { addressKey, readableUrl, type Bookmark } from '../data'
import { vFocus } from '../focus'
import { store } from '../store'

const props = defineProps<{ value: string; chosen: Set<string> }>() // `chosen`: the addresses on the page, by addressKey
const emit = defineEmits<{ (e: 'toggle', b: Bookmark): void }>()

const words = (s: string) => s.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim()
const q = ref('')
const LIMIT = 60
const sites = computed(() => {
  const typed = words(q.value).split(' ').filter(Boolean)
  const own = ` ${words(props.value)} `
  const fits = (b: Bookmark) => {
    let path = ''
    try { path = decodeURIComponent(new URL(b.url).pathname) } catch { /* no address to read */ }
    const text = ` ${words(b.name)} ${words(path)} `
    return typed.length ? typed.every((w) => text.includes(w)) : own.trim().length > 2 && text.includes(own)
  }
  let left = LIMIT
  return store.sources.map((s) => {
    const links = left > 0 ? s.bookmarks.filter(fits).slice(0, left) : []
    left -= links.length
    return { domain: s.domain, links }
  }).filter((s) => s.links.length)
})
const on = (b: Bookmark) => props.chosen.has(addressKey(b.url))
</script>

<template>
  <div class="eyebrow mlabel">Tie a saved link</div>
  <div class="find"><div class="inbox"><Icon name="search" :size="14" />
    <input v-model="q" v-focus class="in small" placeholder="Its name or address…" spellcheck="false" /></div></div>
  <div class="links scroll">
    <template v-for="s in sites" :key="s.domain">
      <div class="eyebrow mlabel">{{ s.domain }}</div>
      <button v-for="b in s.links" :key="b.url" class="item" :title="readableUrl(b.url)" @click="emit('toggle', b)">
        <span class="fbox" :class="{ on: on(b) }"><Icon v-if="on(b)" name="check" :size="10" /></span>
        <span class="v">{{ b.name }}</span><span v-if="b.folder" class="meta">{{ b.folder }}</span>
      </button>
    </template>
    <div v-if="!sites.length" class="hint say">{{ q.trim() ? 'No saved link is called that.' : `No saved link names ${value} — find one by its name or address.` }}</div>
  </div>
</template>

<style scoped>
.find { padding: var(--sp-1); }
.find .inbox { width: 100%; }
.links { display: flex; flex-direction: column; gap: 1px; max-height: 340px; }
.say { padding: var(--sp-1) 10px var(--sp-2); }
</style>
