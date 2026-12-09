<script setup lang="ts">
// The master password of the vault's logins (design/password-manager.md): given
// once per app start, set the first time. The app's dialog, over everything —
// never a page's.
import { computed, nextTick, ref, watch } from 'vue'
import Dialog from './Dialog.vue'
import Icon from './Icon.vue'
import StrengthMeter from './StrengthMeter.vue'
import { dropMasterAsk, giveMaster, masterAsk, strength } from '../logins'

const first = ref('')
const again = ref('')
const input = ref<HTMLInputElement | null>(null)
watch(() => masterAsk.mode, async (mode) => {
  first.value = ''
  again.value = ''
  if (mode) {
    await nextTick()
    input.value?.focus()
  }
})

const setup = computed(() => masterAsk.mode === 'setup')
const ready = computed(() => (setup.value ? strength(first.value) > 0 && first.value === again.value
  : first.value.length > 0))

function submit() {
  if (ready.value) void giveMaster(first.value)
}
</script>

<template>
  <Dialog :open="!!masterAsk.mode" form :title="setup ? 'Set a master password' : 'Unlock passwords'"
          @close="dropMasterAsk" @submit="submit">
    <p class="prose">{{ setup
      ? 'It opens this vault\'s logins, on any computer the vault is opened from. It is never stored.'
      : 'The master password of this vault\'s logins.' }}</p>
    <div class="fields">
      <input ref="input" v-model="first" class="in" type="password" autocomplete="off" spellcheck="false"
             :placeholder="setup ? 'Master password' : ''" :disabled="masterAsk.busy" />
      <template v-if="setup">
        <StrengthMeter :value="first" />
        <input v-model="again" class="in" type="password" autocomplete="off" spellcheck="false"
               placeholder="The same again" :disabled="masterAsk.busy" />
        <div v-if="again && again !== first" class="err">The two are not the same.</div>
      </template>
      <div v-if="masterAsk.error" class="err">{{ masterAsk.error }}</div>
    </div>
    <div v-if="setup" class="callout warn forgot"><Icon name="warn" :size="14" />
      <span>Forgotten, it cannot be recovered — and the logins are lost with it.</span></div>
    <template #actions>
      <button type="button" class="btn ghost" @click="dropMasterAsk">Cancel</button>
      <button type="submit" class="btn accent" :disabled="!ready || masterAsk.busy">
        {{ masterAsk.busy ? (setup ? 'Setting…' : 'Unlocking…') : setup ? 'Set' : 'Unlock' }}</button>
    </template>
  </Dialog>
</template>

<style scoped>
.fields { margin-top: 14px; display: flex; flex-direction: column; gap: 8px; }
.forgot { margin-top: 12px; }
</style>
