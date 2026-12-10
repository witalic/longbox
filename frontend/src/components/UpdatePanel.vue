<script setup lang="ts">
// A release is out: what it is, and the two ways to it — both in the system's
// browser (design/update-check.md). Opened from the sidebar's footer, above it.
import Icon from './Icon.vue'
import { ago } from '../data'
import { usePanel } from '../popover'
import { store } from '../store'
import { available, dismiss, openRelease } from '../updates'

const emit = defineEmits<{ close: [] }>()
const root = usePanel('.updbtn', () => emit('close'))

function later() {
  dismiss()
  emit('close')
}
</script>

<template>
  <section v-if="available" ref="root" class="pop upd" aria-labelledby="updpop-title">
    <div id="updpop-title" class="title">longbox {{ available.latest }} is out</div>
    <div class="hint s">released {{ ago(available.published) }} · you have {{ store.appMeta.version }}</div>
    <div v-if="available.security" class="callout warn sec">
      <Icon name="shield" :size="14" />
      <span>It fixes security issues — in the built-in browser, among others.</span>
    </div>
    <div class="acts">
      <button class="btn" @click="openRelease(available.latest)">What's new</button>
      <button class="btn" @click="openRelease('latest')">Download</button>
      <button class="btn ghost later" @click="later">Not now</button>
    </div>
    <div class="hint ext">Both open in your browser. Not now hides this until a newer version.</div>
  </section>
</template>

<style scoped>
.upd { position: fixed; left: 10px; bottom: 52px; width: 330px; padding: 15px 16px 12px; }
.s { margin-top: 5px; }
.sec { margin-top: 11px; }
.acts { display: flex; gap: 8px; margin-top: 13px; align-items: center; }
.later { margin-left: auto; border-color: transparent; }
.ext { margin-top: 9px; }
</style>
