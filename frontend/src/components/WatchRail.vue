<script setup lang="ts">
// Watch's guide in the rail (design/watch.md): its lists, as a media site's.
// A click goes there in the tab in front, a middle-click opens a tab behind.
import { computed } from 'vue'
import Icon from './Icon.vue'
import RailSection from './RailSection.vue'
import { activeWatchTab, goWatch, type WatchPlace } from '../watch'

const here = computed(() => activeWatchTab()?.place.kind ?? '')
const row = (kind: 'home' | 'following' | 'history' | 'later' | 'favs'): WatchPlace =>
  (kind === 'later' ? { kind } : { kind, chip: '' })
const TOP = [['home', 'house', 'Home'], ['following', 'subs', 'Following']] as const
const YOU = [['history', 'history', 'History'], ['later', 'later', 'Later'], ['favs', 'heart', 'Favourites']] as const
</script>

<template>
  <RailSection label="WATCH">
    <button v-for="[k, icon, label] in TOP" :key="k" class="row dense" :class="{ on: here === k }"
            :title="`${label} — middle-click for a new tab`"
            @click="goWatch(row(k))" @mousedown.middle.prevent="goWatch(row(k), true)">
      <Icon :name="icon" :size="14" /><span class="main">{{ label }}</span>
    </button>
  </RailSection>
  <RailSection label="YOU">
    <button v-for="[k, icon, label] in YOU" :key="k" class="row dense" :class="{ on: here === k }"
            :title="`${label} — middle-click for a new tab`"
            @click="goWatch(row(k))" @mousedown.middle.prevent="goWatch(row(k), true)">
      <Icon :name="icon" :size="14" /><span class="main">{{ label }}</span>
    </button>
  </RailSection>
</template>
