<script setup lang="ts">
// Every modal question (design/design-system.md): the window dimmed behind it,
// a title, the body, the answers at its foot. What it asks and what each answer
// does are the caller's (ConfirmModal, MasterDialog); a click beside it or Esc
// is `close`. A `form` dialog submits on Enter in one of its fields. A `wide`
// one holds more than a question (a site's settings); a `large` one is a list
// to work in, and draws its own bands.
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'

const props = defineProps<{ open: boolean; title: string; form?: boolean; size?: 'wide' | 'large' }>()
const emit = defineEmits<{ (e: 'close'): void; (e: 'submit'): void }>()

// The keyboard is the dialog's while it is open — a caller with a better place
// for it (a field, an answer) puts it there — and goes back where it was, or to
// the dialog under this one.
const scrim = ref<HTMLElement | null>(null)
let before: Element | null = null
function giveBack() {
  const under = [...document.querySelectorAll<HTMLElement>('[data-modal]')].filter((el) => el !== scrim.value).pop()
  if (before instanceof HTMLElement && before.isConnected && before !== document.body) before.focus()
  else under?.focus()
}
watch(() => props.open, (on) => { if (on) before = document.activeElement; else giveBack() }, { immediate: true })
// Esc closes the one on top, wherever the keyboard is: what had it may be gone
// from the dialog (a button that did its work, a field that was filled).
function onEsc(e: KeyboardEvent) {
  if (e.key !== 'Escape' || e.defaultPrevented || !props.open) return
  if ([...document.querySelectorAll('[data-modal]')].pop() === scrim.value) emit('close')
}
onMounted(() => document.addEventListener('keydown', onEsc))
onBeforeUnmount(() => {
  document.removeEventListener('keydown', onEsc)
  if (props.open) giveBack()
})
watch(scrim, (el) => { if (!el?.contains(document.activeElement)) el?.focus() }, { flush: 'post' })
</script>

<template>
  <Transition name="fade">
    <!-- data-modal: a panel the dialog was asked from stays open under it (popover.ts) -->
    <div v-if="open" ref="scrim" class="scrim" data-modal tabindex="-1" @click.self="emit('close')">
      <component :is="form ? 'form' : 'div'" class="dialog" :class="size" role="dialog" aria-modal="true" :aria-label="title"
                 @submit.prevent="emit('submit')">
        <slot v-if="size === 'large'" />
        <template v-else>
          <div class="title">{{ title }}</div>
          <slot />
          <div class="acts"><slot name="actions" /></div>
        </template>
      </component>
    </div>
  </Transition>
</template>

<style scoped>
.scrim:focus { outline: none; }
.fade-enter-active, .fade-leave-active { transition: opacity .14s ease; }
.fade-enter-from, .fade-leave-to { opacity: 0; }
</style>
