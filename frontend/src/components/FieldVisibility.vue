<script setup lang="ts">
// Which fields a surface offers, in ONE grammar: a row per field, the eye hides
// it, and everything hidden collapses into HIDDEN · n at the end of the same
// list. No separate settings screen — the list IS the setting.
// The scope is the caller's business: this widget only shows what it is given.
import { computed, ref } from 'vue'
import type { FieldDef } from '../data'
import Icon from './Icon.vue'

const props = defineProps<{
  fields: FieldDef[]  // what this surface can offer, in registry order
  hidden: FieldDef[]  // the ones currently hidden here
  title?: string   // '' = no header at all (a caller that already has one)
  note?: string
  // Filters use the same list to CHOOSE the field whose values are shown below.
  // Left undefined the rows only hide, which is all the other surfaces need.
  selected?: string
  counts?: Record<string, number>
}>()
const emit = defineEmits<{
  (e: 'set', id: string, hidden: boolean): void
  (e: 'pick', id: string): void
}>()

const openHidden = ref(false)
const shown = computed(() => props.fields)
</script>

<template>
  <div class="fv">
    <div v-if="title" class="fvhead">
      <span class="eyebrow">{{ title }}</span>
      <span class="hint fvhint">the eye hides one</span>
    </div>
    <div v-if="note" class="hint fvnote">{{ note }}</div>
    <div class="list fvlist scroll">
      <div v-for="f in shown" :key="f.id" class="row dense"
           :class="{ link: props.selected !== undefined, on: props.selected === f.id }"
           @click="props.selected !== undefined && emit('pick', f.id)">
        <span class="main">{{ f.label }}</span>
        <span v-if="props.counts?.[f.id]" class="numbadge">{{ props.counts[f.id] }}</span>
        <span v-if="!f.builtin" class="badge accent">CUSTOM</span>
        <span v-if="f.required" class="badge" title="Required — it cannot be hidden">REQUIRED</span>
        <button v-else class="iconbtn inline" title="Hide this field here" @click.stop="emit('set', f.id, true)">
          <Icon name="eyeoff" :size="10" />
        </button>
      </div>

      <template v-if="hidden.length">
        <button class="row dense" @click="openHidden = !openHidden">
          <Icon name="chevron" :size="10" :style="{ transform: openHidden ? '' : 'rotate(-90deg)' }" />
          <span class="eyebrow">HIDDEN · {{ hidden.length }}</span>
        </button>
        <button v-for="f in (openHidden ? hidden : [])" :key="f.id" class="row dense sub"
                @click="emit('set', f.id, false)">
          <span class="main">{{ f.label }}</span>
          <span class="meta">show</span>
        </button>
      </template>
    </div>
  </div>
</template>

<style scoped>
.fv { display: flex; flex-direction: column; min-height: 0; }
.fvhead { height: 32px; flex: none; display: flex; align-items: center; gap: 8px; padding: 0 6px; }
.fvhint { margin-left: auto; }
.fvnote { padding: 6px; border-bottom: 1px solid var(--line); margin-bottom: 4px; }
.fvlist { max-height: 320px; overflow-y: auto; }
.sub { padding-left: 24px; }
</style>
