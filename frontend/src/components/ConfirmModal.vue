<script setup lang="ts">
import { nextTick, ref, watch } from 'vue'
import { confirmState, resolveConfirm } from '../confirm'
import Dialog from './Dialog.vue'
import Icon from './Icon.vue'

// The keyboard rests where a stray Enter does no harm: on Cancel when the
// answer destroys, on the answer otherwise.
const cancelBtn = ref<HTMLButtonElement | null>(null)
const okBtn = ref<HTMLButtonElement | null>(null)
watch(() => confirmState.open, async (open) => {
  if (!open) return
  await nextTick()
  ;(confirmState.req.danger ? cancelBtn : okBtn).value?.focus()
})
</script>

<template>
  <Dialog :open="confirmState.open" :title="confirmState.req.title || 'Please confirm'" @close="resolveConfirm(false)">
    <p class="prose">{{ confirmState.req.message }}</p>
    <div v-if="confirmState.req.choices?.length" class="choices">
      <button v-for="(c, i) in confirmState.req.choices" :key="i" class="choice" :class="{ on: c.on }"
              role="checkbox" :aria-checked="c.on" @click="c.on = !c.on">
        <span class="fbox" :class="{ on: c.on }"><Icon v-if="c.on" name="check" :size="10" /></span>
        <span class="ctext"><span class="clbl">{{ c.label }}</span><span v-if="c.hint" class="hint">{{ c.hint }}</span></span>
      </button>
    </div>
    <template #actions>
      <button ref="cancelBtn" class="btn ghost" @click="resolveConfirm(false)">Cancel</button>
      <button v-if="confirmState.req.altLabel" class="btn" @click="resolveConfirm('alt')">{{ confirmState.req.altLabel }}</button>
      <button ref="okBtn" class="btn" :class="confirmState.req.danger ? 'danger fill' : 'accent'" @click="resolveConfirm(true)">
        {{ confirmState.req.okLabel || 'OK' }}
      </button>
    </template>
  </Dialog>
</template>

<style scoped>
.choices { margin-top: 14px; display: flex; flex-direction: column; gap: 6px; }
.choice { display: flex; align-items: center; gap: 10px; width: 100%; padding: 8px 10px; border: 1px solid var(--line); border-radius: var(--r-ctl); background: var(--bg2); color: var(--tx); cursor: pointer; text-align: left; }
.choice:hover { border-color: var(--tx3); }
.ctext { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
.clbl { font: 600 var(--fs-ui)/1.2 var(--sans); }
</style>
