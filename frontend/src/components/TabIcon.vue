<script setup lang="ts">
// What a tab is, at 16px: a place of the app its face (TabFace.vue), a page its
// own icon — the first letter of its site until it has one.
import { ref } from 'vue'
import Icon from './Icon.vue'
import TabFace from './TabFace.vue'
import type { Tab } from '../striptabs'
import { WATCH_ICONS } from '../watch'

defineProps<{ tab: Tab }>()
const broken = ref('') // the icon that would not load
</script>

<template>
  <TabFace v-if="tab.app" :tab="tab.app" />
  <Icon v-else-if="tab.watch" :name="WATCH_ICONS[tab.watch.place.kind] ?? 'watch'" :size="12" class="wface" />
  <img v-else-if="tab.web.icon && tab.web.icon !== broken" class="pageicon" :class="{ asleep: tab.web.asleep }" :src="tab.web.icon" alt=""
       referrerpolicy="no-referrer" draggable="false" @error="broken = tab.web.icon" />
  <span v-else class="letter" :class="{ asleep: tab.web.asleep }">{{ (tab.web.label[0] || '?').toUpperCase() }}</span>
</template>

<style scoped>
.pageicon { width: 16px; height: 16px; flex: none; object-fit: contain; border-radius: var(--r-in); }
.wface { margin: 0 2px; color: var(--tx2); }
.letter { width: 16px; height: 16px; border-radius: var(--r-in); background: var(--hover); display: inline-flex; align-items: center; justify-content: center; font: 700 var(--fs-label)/1 var(--sans); color: var(--tx3); flex: none; }
/* its page is out of memory until the tab is opened (tabsleep.ts) */
.asleep { opacity: .4; }
</style>
