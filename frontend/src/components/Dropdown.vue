<script setup lang="ts">
import { ref, computed, nextTick, onMounted, onBeforeUnmount, watch } from 'vue'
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
  // in a row of buttons, one of a few that always holds: never lit either
  choice?: boolean
  end?: boolean // its list hangs from its right edge
}>(), { label: '', searchable: undefined, block: false, choice: false, end: false })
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
const active = computed(() => !props.block && !props.choice && props.modelValue !== 'all' && props.modelValue !== 0)

// its list goes over it where there is no room under it
const listEl = ref<HTMLElement | null>(null)
const up = ref(false)
async function toggle() {
  open.value = !open.value
  if (!open.value) return
  q.value = ''
  up.value = false
  await nextTick()
  at.value = Math.max(0, props.options.findIndex((o) => o.v === props.modelValue))
  const list = listEl.value?.getBoundingClientRect()
  up.value = !!list && list.bottom > window.innerHeight - 8 && root.value!.getBoundingClientRect().top > list.height + 14
}
// By the keys as well: Enter or Space opens it, the arrows go through it, Enter
// picks, Escape closes. Closed by a click, it gives the keys back to the page.
const at = ref(0)
watch(q, () => { at.value = 0 })
function onKey(e: KeyboardEvent) {
  const typing = (e.target as HTMLElement).tagName === 'INPUT'
  if (!open.value) {
    if (e.key !== 'Enter' && e.key !== ' ') return
    void toggle().then(() => listEl.value?.querySelector('input')?.focus()) // a long list is typed into
  } else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    const n = filtered.value.length
    if (n) at.value = (at.value + (e.key === 'ArrowDown' ? 1 : n - 1)) % n
    void nextTick(() => listEl.value?.querySelector('.item.hov')?.scrollIntoView({ block: 'nearest' }))
  } else if (e.key === 'Enter' || (e.key === ' ' && !typing)) {
    const o = filtered.value[at.value]
    if (o) pick(o)
    root.value?.focus() // it was in the search, which is gone
  } else if (e.key === 'Escape') {
    open.value = false
    root.value?.focus()
  } else return
  e.preventDefault()
  e.stopPropagation()
}
function onClick(o?: Opt) {
  if (o) pick(o)
  else void toggle()
  if (!open.value) root.value?.blur()
}
function pick(o: Opt) { emit('update:modelValue', o.v); open.value = false }
function onDocDown(e: MouseEvent) {
  if (root.value && !root.value.contains(e.target as Node)) open.value = false
}
onMounted(() => document.addEventListener('mousedown', onDocDown))
onBeforeUnmount(() => document.removeEventListener('mousedown', onDocDown))
</script>

<template>
  <div ref="root" class="dd" :class="{ on: active, block }" style="position:relative" tabindex="0" role="combobox"
       aria-haspopup="listbox" :aria-expanded="open" @click="onClick()" @keydown="onKey">
    <span v-if="label" class="k">{{ label }}</span><span class="cur">{{ current?.l }}</span><Icon name="chevron" :size="12" class="chev" />
    <div v-if="open" ref="listEl" class="menu" :class="{ end, up }" :style="{ minWidth: block ? '100%' : '180px' }" @click.stop>
      <div v-if="useSearch" class="inbox ddsearch">
        <Icon name="search" :size="14" />
        <input v-model="q" class="in" placeholder="Search…" @click.stop />
      </div>
      <div class="ddlist scroll" role="listbox">
        <template v-for="(o, i) in filtered" :key="String(o.v)">
          <div v-if="o.group && o.group !== filtered[i - 1]?.group" class="eyebrow mlabel">{{ o.group }}</div>
          <div class="item" role="option" :aria-selected="o.v === modelValue" :class="{ on: o.v === modelValue, hov: i === at }"
               @click="onClick(o)" @mousemove="at = i">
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
.menu.end { left: auto; right: 0; }
.menu.up { top: auto; bottom: calc(100% + 6px); }
/* a trigger held to a width cuts what it holds */
.cur { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; line-height: 1.3; }
.ddsearch { margin-bottom: var(--sp-1); }
.ddlist { max-height: 240px; display: flex; flex-direction: column; gap: 2px; }
.ddempty { padding: 8px 10px; }
.dd.block { display: flex; width: 100%; min-width: 0; }
</style>
