<script setup lang="ts">
// The ⋯ action menu that every view band ends with — or, with a `label`, an
// action that has a choice to make (Move to folder). Dropdown.vue is NOT this:
// it picks a value and emits `update:modelValue`; this one runs commands. Same
// outside-click idiom, different job — so they stay two widgets. It hangs from
// its button as every panel of the app does (popover.ts).
import Icon from './Icon.vue'
import { usePopover } from '../popover'

// `tone`: the labelled button's, as `.btn` has them; `small`: the icon's, in a row
const props = withDefaults(defineProps<{
  title?: string; width?: number; icon?: string; plain?: boolean; small?: boolean; label?: string; tone?: '' | 'accent' | 'danger'
}>(), { title: 'More', width: 230, icon: 'more', plain: false, small: false, label: '', tone: '' })

const { open, root, panel, pos, inDialog, toggle, close } = usePopover(() => props.width)
</script>

<template>
  <div ref="root" class="mbwrap">
    <button v-if="label" class="btn" :class="[tone, { on: open }]" :title="title" @click="toggle">
      <Icon :name="icon" :size="14" />{{ label }}<Icon name="chevron" :size="12" />
    </button>
    <button v-else class="iconbtn" :class="{ on: open, plain, small }" :title="title" @click="toggle">
      <Icon :name="icon" :size="14" />
    </button>
    <Teleport to="body">
      <div v-if="open" ref="panel" class="menu" :class="{ over: inDialog }"
           :style="{ width: `${width}px`, left: `${pos.left}px`, top: `${pos.top}px` }">
        <slot :close="close" />
      </div>
    </Teleport>
  </div>
</template>

<style scoped>
.mbwrap { position: relative; display: inline-flex; flex: none; }
.menu { position: fixed; max-height: calc(100vh - 24px); overflow-y: auto; }
</style>
