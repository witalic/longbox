<script setup lang="ts">
// Every modal question (design/design-system.md): the window dimmed behind it,
// a title, the body, the answers at its foot. What it asks and what each answer
// does are the caller's (ConfirmModal, MasterDialog); a click beside it or Esc
// is `close`. A `form` dialog submits on Enter in one of its fields.
import { ref, watch } from 'vue'

const props = defineProps<{ open: boolean; title: string; form?: boolean }>()
const emit = defineEmits<{ (e: 'close'): void; (e: 'submit'): void }>()

// the keyboard is the dialog's while it is open — a caller with a better place
// for it (a field, an answer) puts it there after
const scrim = ref<HTMLElement | null>(null)
watch(() => props.open, (on) => { if (on) scrim.value?.focus() }, { flush: 'post' })
</script>

<template>
  <Transition name="fade">
    <!-- data-modal: a panel the dialog was asked from stays open under it (popover.ts) -->
    <div v-if="open" ref="scrim" class="scrim" data-modal tabindex="-1" @click.self="emit('close')" @keydown.esc="emit('close')">
      <component :is="form ? 'form' : 'div'" class="dialog" role="dialog" aria-modal="true" @submit.prevent="emit('submit')">
        <div class="title">{{ title }}</div>
        <slot />
        <div class="acts"><slot name="actions" /></div>
      </component>
    </div>
  </Transition>
</template>

<style scoped>
.scrim:focus { outline: none; }
.fade-enter-active, .fade-leave-active { transition: opacity .14s ease; }
.fade-enter-from, .fade-leave-to { opacity: 0; }
</style>
