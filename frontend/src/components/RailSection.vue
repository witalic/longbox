<script setup lang="ts">
// One section of the contextual rail (shelves, sources, groups). The VIEW owns
// what goes in it — it has the data and the state — while this widget owns the
// section's head and its fold. Rows are the caller's .row.dense <button>s.
//
// A section can FOLD when the caller says so: a rail listing a dozen source
// groups is a wall, and which of them you are working in changes by the hour.
// The open state belongs to the caller (it is the thing worth remembering), so
// it arrives as a model rather than living here.
import Icon from './Icon.vue'

const props = withDefaults(
  defineProps<{ label: string; hint?: string; collapsible?: boolean }>(),
  { hint: '', collapsible: false })
const open = defineModel<boolean>('open', { default: true })
</script>

<template>
  <div class="railgroup">
    <component :is="props.collapsible ? 'button' : 'div'" class="railsec"
               :title="props.collapsible ? (open ? `Hide ${label}` : `Show ${label}`) : undefined"
               @click="props.collapsible && (open = !open)">
      <span class="eyebrow">{{ label }}</span>
      <span v-if="hint" class="hint">{{ hint }}</span>
      <Icon v-if="props.collapsible" name="chevron" :size="12" class="secchev"
            :style="open ? '' : 'transform: rotate(-90deg)'" />
    </component>
    <div v-show="open" class="list"><slot /></div>
  </div>
</template>

<style scoped>
.railgroup { padding: var(--sp-1) 10px 0; }
.secchev { transition: transform .12s ease; }
/* a row under another one in the section: a source's bookmarks */
.list :slotted(.sub) { padding-left: 30px; }
</style>
