<script setup lang="ts">
// The list beside the stage (design/watch.md §5): the entries of the work on it,
// or what its maker made — switched between, whichever there is. Its head opens
// the list's own page; the entry open is marked, and kept in sight.
import { computed, nextTick, ref, watch } from 'vue'
import ClipTile from './ClipTile.vue'
import Icon from './Icon.vue'
import type { TitleCard, WatchItem } from '../data'
import { autoplay, type SideKind } from '../watch'

// `ord`: the number at the row's start, '' for none; `full`: a list of several works
export interface SideRow { item: WatchItem; title?: TitleCard; ord: string; on: boolean }
// a list there is nothing for keeps its place in the switch, disabled: the head
// does not move from one entry to the next
export interface SideTab { v: SideKind; label: string; none: string }
const props = defineProps<{ name: string; count: string; hint: string; rows: SideRow[]; full?: boolean; tabs: SideTab[] }>()
const kind = defineModel<SideKind>('kind', { required: true })
const emit = defineEmits<{ open: [background: boolean] }>()

const folded = defineModel<boolean>('folded', { required: true })
const listEl = ref<HTMLElement | null>(null)
const keyOf = (r: SideRow) => `${r.item.entry.titleId}/${r.item.entry.id}`
// the entry open, and the list it is in: another list around it finds it again
const at = computed(() => [props.name, props.rows.length && keyOf(props.rows[0]), ...props.rows.filter((r) => r.on).map(keyOf)].join('\n'))
// the list moves only when the entry open is out of sight in it
watch([at, listEl], async () => {
  await nextTick()
  const box = listEl.value
  const on = box?.querySelector<HTMLElement>('.tile.on')
  if (!box || !on) return
  const b = box.getBoundingClientRect()
  const r = on.getBoundingClientRect()
  if (r.top < b.top || r.bottom > b.bottom) box.scrollTop += r.top - b.top - (b.height - r.height) / 2
}, { immediate: true })
</script>

<template>
  <div class="card plist">
    <div class="head">
      <div class="sechead">
        <span class="title link" :title="hint" @click="emit('open', false)" @mousedown.middle.prevent="emit('open', true)">{{ name }}</span>
        <span class="meta">{{ count }}</span>
        <span class="right">
          <button class="iconbtn plain small" :title="folded ? 'Unfold' : 'Fold'" :aria-expanded="!folded" @click="folded = !folded">
            <Icon name="chevron" :size="14" :class="{ turned: !folded }" />
          </button>
        </span>
      </div>
      <div class="sechead">
        <span class="seg small">
          <button v-for="x in tabs" :key="x.v" class="opt" :class="{ on: x.v === kind }" :aria-pressed="x.v === kind" :disabled="!!x.none"
                  :title="x.none || undefined" @click="kind = x.v">{{ x.label }}</button>
        </span>
        <span class="right">
          <button class="check" role="switch" :aria-checked="autoplay" title="The next one starts when this one ends" @click="autoplay = !autoplay">
            <span class="hint">Autoplay</span><span class="toggle" :class="{ on: autoplay }"></span></button>
        </span>
      </div>
    </div>
    <div v-if="!folded" ref="listEl" class="pl scroll">
      <ClipTile v-for="r in rows" :key="keyOf(r)" :item="r.item" :title="r.title" size="tiny" class="inlist" beside :ord="r.ord" :full="full"
                :on="r.on" />
    </div>
  </div>
</template>

<style scoped>
.plist { overflow: hidden; }
.head { padding: var(--sp-2) var(--sp-4) var(--sp-3) var(--sp-5); border-bottom: 1px solid var(--line); }
.turned { transform: rotate(180deg); }
.pl { max-height: 330px; overflow-y: auto; padding: var(--sp-1) var(--sp-2) var(--sp-2); }
</style>
