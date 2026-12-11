<script setup lang="ts">
// What a "Move to …" menu holds (design/sources.md): the folders of a site, or
// the groups of sites, the one they are all in already marked; none; and a new
// one, by its name.
import { ref } from 'vue'
import Icon from './Icon.vue'
import { vFocus } from '../focus'

const props = defineProps<{
  kind: 'folder' | 'group'
  label: string
  places: { name: string; count: number }[]
  now: string | null // where all of what is moved is now; null: in more than one
}>()
const emit = defineEmits<{ (e: 'pick', name: string): void }>()

const fresh = ref('')
function create() {
  const typed = fresh.value.trim()
  if (!typed) return
  emit('pick', props.places.find((p) => p.name.toLowerCase() === typed.toLowerCase())?.name ?? typed)
}
</script>

<template>
  <div class="eyebrow mlabel">{{ label }}</div>
  <div v-if="places.length || now !== ''" class="places scroll">
    <button v-for="p in places" :key="p.name" class="item" :class="{ on: p.name === now }" :title="p.name"
            @click="emit('pick', p.name)">
      <Icon :name="kind === 'folder' ? 'folder' : 'grid'" :size="14" /><span class="v">{{ p.name }}</span>
      <Icon v-if="p.name === now" name="check" :size="14" class="tick" /><span v-else class="meta">{{ p.count }}</span>
    </button>
    <button v-if="now !== ''" class="item" @click="emit('pick', '')">
      <Icon name="minus" :size="14" /><span class="v">No {{ kind }}</span></button>
  </div>
  <div v-if="places.length || now !== ''" class="sep"></div>
  <div class="newone">
    <input v-model="fresh" v-focus class="in small" :placeholder="`Name a new ${kind}, then Enter`" spellcheck="false"
           @keydown.enter="create" />
  </div>
</template>

<style scoped>
.places { display: flex; flex-direction: column; gap: 1px; max-height: 320px; }
.newone { padding: var(--sp-1); }
</style>
