<script setup lang="ts">
// Where a title came from, a chip a site: a click opens its page in the
// browser, with this title as what a capture goes into.
import { computed, reactive } from 'vue'
import Icon from './Icon.vue'
import { openInBrowser } from '../browser'
import { faviconFor, type Title } from '../data'
import { sourcesOf, type SourceLink } from '../facts'

const props = defineProps<{ title: Title }>()
const sources = computed(() => sourcesOf(props.title))
// domains whose favicon failed to load → fall back to the initial letters
const noIcon = reactive<Record<string, boolean>>({})
const hint = (s: SourceLink) => (s.bound ? `${s.url}${s.count ? `\n${s.count} downloaded from here` : ''}`
  : `${s.count} downloaded from ${s.domain} — open the latest one's page`)
</script>

<template>
  <button v-for="s in sources" :key="s.domain" class="chip" :title="hint(s)" @click="openInBrowser(title.id, s.url)">
    <span class="srcinit">
      <img v-if="!noIcon[s.domain]" class="favimg" :src="faviconFor(s.domain)" alt="" @error="noIcon[s.domain] = true" />
      <template v-else>{{ (s.domain.slice(0, 2) || '?').toUpperCase() }}</template>
    </span><span class="v">{{ s.domain }}</span>
    <span v-if="s.count" class="meta">{{ s.count }}</span>
    <Icon name="forward" :size="12" class="go" />
  </button>
</template>

<style scoped>
.srcinit { margin-left: -6px; width: 18px; height: 18px; border-radius: var(--r-ctl); display: inline-flex; align-items: center; justify-content: center; font: 600 var(--fs-label)/1 var(--sans); color: var(--tx); background: var(--panel); border: 1px solid var(--line); overflow: hidden; }
.favimg { width: 14px; height: 14px; object-fit: contain; }
.go { color: var(--tx3); }
</style>
