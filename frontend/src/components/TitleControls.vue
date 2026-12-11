<script setup lang="ts">
// The right end of the band over a list of titles — the library's, a value
// page's: its search, its order, its view, its filters and its menu; or, while
// titles are being picked, what can be done to them.
import { computed } from 'vue'
import Dropdown from './Dropdown.vue'
import Icon from './Icon.vue'
import MenuButton from './MenuButton.vue'
import SearchBox from './SearchBox.vue'
import Toast from './Toast.vue'
import { TITLE_SORTS } from '../data'
import type { Picking } from '../listing'
import { useShown } from '../nav'
import { activeFilterCount, type LibraryFilters } from '../store'

// `found`: how many titles the list has; `bare`: there is nothing to narrow
const props = defineProps<{ sel: LibraryFilters; picking: Picking; found: number; bare?: boolean }>()
const filters = defineModel<boolean>('filters', { required: true }) // the filter block is open
const active = computed(() => activeFilterCount(props.sel))
const { shown } = useShown()
</script>

<template>
  <div class="controls">
    <template v-if="picking.on">
      <span class="meta hot">{{ picking.ids.length }} selected</span>
      <button class="btn ghost" :disabled="picking.ids.length === found" title="Select everything matching the current filters" @click="picking.all()">All {{ found }}</button>
      <button class="btn" :class="picking.editing ? 'on' : 'accent'" :disabled="!picking.ids.length && !picking.editing"
              title="See what these titles hold and change it on all of them" @click="picking.editing = !picking.editing">
        <Icon name="edit" :size="14" />Edit fields
      </button>
      <button class="btn danger" :disabled="!picking.ids.length" @click="picking.remove()"><Icon name="x" :size="14" />Delete</button>
      <button class="btn ghost" @click="picking.turn(false)">Cancel</button>
    </template>
    <template v-else>
      <template v-if="!bare">
        <SearchBox v-model="sel.search" placeholder="Search title, author…" />
        <Dropdown :model-value="sel.sort" :options="TITLE_SORTS" @update:model-value="sel.sort = String($event)" />
        <div class="seg">
          <button class="opt ic" :class="{ on: sel.density === 'grid' }" title="Covers" @click="sel.density = 'grid'"><Icon name="grid" :size="16" /></button>
          <button class="opt ic" :class="{ on: sel.density === 'dense' }" title="Dense list" @click="sel.density = 'dense'"><Icon name="rows" :size="16" /></button>
          <button class="opt ic" :class="{ on: sel.density === 'expanded' }" title="Detailed rows" @click="sel.density = 'expanded'"><Icon name="detail" :size="16" /></button>
        </div>
        <button class="btn" :class="{ on: filters }" title="Filters" @click="filters = !filters">
          <Icon name="filter" :size="14" />Filters
          <span v-if="active" class="numbadge">{{ active }}</span>
        </button>
      </template>
      <MenuButton v-slot="{ close }">
        <button v-if="found" class="item" @click="close(); picking.turn(true)"><Icon name="check" :size="14" />Select titles…</button>
        <slot name="menu" :close="close" />
      </MenuButton>
    </template>
    <!-- this tab's own: it shows only while the tab is in front, as the tab's
         screen would; deferred, because the stack is drawn after the views -->
    <Teleport defer to="#toasts">
      <Toast v-if="picking.applied && shown" icon="undo" @close="picking.done(null)">{{ picking.applied.text }}
        <template #action><button class="lnk" @click="picking.undo()">Undo</button></template>
      </Toast>
    </Teleport>
  </div>
</template>

<style scoped>
.controls { margin-left: auto; display: flex; align-items: center; gap: var(--sp-3); min-width: 0; }
</style>
