<script setup lang="ts">
// Every modal question (design/design-system.md): the window dimmed behind it,
// a title, the body, the answers at its foot. What it asks and what each answer
// does are the caller's (ConfirmModal, MasterDialog); a click beside it or Esc
// is `close`. A `form` dialog submits on Enter in one of its fields.
defineProps<{ open: boolean; title: string; form?: boolean }>()
const emit = defineEmits<{ (e: 'close'): void; (e: 'submit'): void }>()
</script>

<template>
  <Transition name="fade">
    <!-- data-modal: a panel the dialog was asked from stays open under it (popover.ts) -->
    <div v-if="open" class="scrim" data-modal @click.self="emit('close')" @keydown.esc="emit('close')">
      <component :is="form ? 'form' : 'div'" class="dialog" role="dialog" aria-modal="true" @submit.prevent="emit('submit')">
        <div class="title">{{ title }}</div>
        <slot />
        <div class="acts"><slot name="actions" /></div>
      </component>
    </div>
  </Transition>
</template>

<style scoped>
.fade-enter-active, .fade-leave-active { transition: opacity .14s ease; }
.fade-enter-from, .fade-leave-to { opacity: 0; }
</style>
