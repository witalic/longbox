<script setup lang="ts">
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import Icon from './Icon.vue'

// `group`: options sharing one are listed under it, in the order given;
// `meta`: a word about the option, at its end (how much it holds)
interface Opt { v: string | number; l: string; group?: string; meta?: string | number }
const props = withDefaults(defineProps<{
  label?: string
  modelValue: string | number
  options: Opt[]
  searchable?: boolean // auto-enabled when > 6 options
  // a form's field: the row's full width, and never lit as a filter that is on —
  // a field always holds a value
  block?: boolean
}>(), { label: '', searchable: undefined, block: false })
const emit = defineEmits<{ (e: 'update:modelValue', v: string | number): void }>()

const open = ref(false)
const q = ref('')
const root = ref<HTMLElement | null>(null)

const useSearch = computed(() => props.searchable ?? props.options.length > 6)
const filtered = computed(() => {
  if (!useSearch.value || !q.value.trim()) return props.options
  const s = q.value.toLowerCase()
  return props.options.filter((o) => o.l.toLowerCase().includes(s))
})
const current = computed(() => props.options.find((o) => o.v === props.modelValue) ?? props.options[0])
const active = computed(() => !props.block && props.modelValue !== 'all' && props.modelValue !== 0)

function toggle() { open.value = !open.value; if (open.value) q.value = '' }
function pick(o: Opt) { emit('update:modelValue', o.v); open.value = false }
function onDocDown(e: MouseEvent) {
  if (root.value && !root.value.contains(e.target as Node)) open.value = false
}
onMounted(() => document.addEventListener('mousedown', onDocDown))
onBeforeUnmount(() => document.removeEventListener('mousedown', onDocDown))
</script>

<template>
  <div ref="root" class="dd" :class="{ on: active, block }" style="position:relative" @click="toggle">
    <span v-if="label" class="k">{{ label }}</span><span class="cur">{{ current?.l }}</span><Icon name="chevron" :size="12" class="chev" />
    <div v-if="open" class="menu" :style="{ minWidth: block ? '100%' : '180px' }" @click.stop>
      <div v-if="useSearch" class="inbox ddsearch">
        <Icon name="search" :size="14" />
        <input v-model="q" class="in" placeholder="Search…" @click.stop />
      </div>
      <div class="ddlist scroll">
        <template v-for="(o, i) in filtered" :key="String(o.v)">
          <div v-if="o.group && o.group !== filtered[i - 1]?.group" class="eyebrow mlabel">{{ o.group }}</div>
          <div class="item" :class="{ on: o.v === modelValue }" @click="pick(o)">
            <span class="v" :title="o.l">{{ o.l }}</span><span v-if="o.meta !== undefined" class="meta">{{ o.meta }}</span>
            <Icon v-else-if="o.v === modelValue" name="check" :size="14" class="tick" />
          </div>
        </template>
        <div v-if="!filtered.length" class="hint ddempty">No matches</div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.menu { position: absolute; top: calc(100% + 6px); left: 0; }
.ddsearch { margin-bottom: var(--sp-1); }
.ddlist { max-height: 240px; display: flex; flex-direction: column; gap: 2px; }
.ddempty { padding: 8px 10px; }
.dd.block { display: flex; width: 100%; min-width: 0; }
.dd.block .cur { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; line-height: 1.3; }
</style>
