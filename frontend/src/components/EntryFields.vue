<script setup lang="ts">
// The shared LABEL / LANG / GROUP / LINK rows of an entry form — the add form
// and both inline edits on the title page render the SAME fields; only the
// action buttons differ and stay with the caller. Row styling comes from the
// host's `.entryform :deep()` rules, so the grammar has one CSS source.
//
// Every one of the three is a Combo: the list opens with what is actually in
// use (this title, then this source), and widens to everything known once you
// start typing. A label additionally offers the next few numbers, a section
// the parts this title already has.
import Combo from './Combo.vue'

withDefaults(defineProps<{
  langSuggest: string[]
  groupSuggest: string[]
  labelSuggest?: string[]
  sectionSuggest?: string[]
  langMore?: string[]
  groupMore?: string[]
  labelPlaceholder?: string
}>(), { labelSuggest: () => [], sectionSuggest: () => [], langMore: () => [], groupMore: () => [],
        labelPlaceholder: '' })

const label = defineModel<string>('label', { required: true })
const lang = defineModel<string>('lang', { required: true })
const group = defineModel<string>('group', { required: true })
const url = defineModel<string>('url', { required: true })
const section = defineModel<string>('section', { required: true })
</script>

<template>
  <div class="irow">
    <span class="eyebrow elabel">LABEL *</span>
    <Combo v-model="label" :suggestions="labelSuggest" wide
           :placeholder="labelPlaceholder" style="flex:1" />
  </div>
  <div class="irow">
    <span class="eyebrow elabel">LANG</span>
    <Combo v-model="lang" :suggestions="langSuggest" :more-suggestions="langMore" wide
           placeholder="EN" style="width:96px;flex:none" />
    <span class="eyebrow elabel">GROUP</span>
    <Combo v-model="group" :suggestions="groupSuggest" :more-suggestions="groupMore" wide
           placeholder="translator / site" style="flex:1;min-width:0" />
  </div>
  <div class="irow">
    <span class="eyebrow elabel">SECTION</span>
    <Combo v-model="section" :suggestions="sectionSuggest" wide
           placeholder="Vol. 01 / Season 2 / 2025 — none groups nothing" style="flex:1" />
  </div>
  <div class="irow"><span class="eyebrow elabel">LINK</span><input v-model="url" class="in mono" style="flex:1" placeholder="https://…" /></div>
</template>
