<script setup lang="ts">
// What the Sources page's "Tie to a page" panel holds (design/value-pages.md):
// one saved link's — the pages it is on, ticked (a click unties), the values
// named in it, any other found by a search; or several links' — one value,
// and all of them go on its page.
import { computed, ref } from 'vue'
import Icon from './Icon.vue'
import ValueMark from './ValueMark.vue'
import type { Bookmark } from '../data'
import { vFocus } from '../focus'
import { findValues, namedIn, onPage, pagesOf, tie, untie, type ValueHit } from '../pagelinks'
import { many } from '../sources'
import { store } from '../store'

const props = defineProps<{ links: Bookmark[] }>()
const emit = defineEmits<{ (e: 'done'): void }>()

const one = computed(() => (props.links.length === 1 ? props.links[0] : null))
const q = ref('')
const what = (field: string) => store.fields.find((f) => f.id === field)?.label ?? field
const on = computed(() => (one.value ? pagesOf(one.value.url) : []))
const named = computed(() => (one.value ? namedIn(one.value).filter((h) => !onPage(one.value!.url, h.field, h.value)) : []))
const found = computed(() => findValues(q.value))
const tied = (h: { field: string; value: string }) => !!one.value && !!onPage(one.value.url, h.field, h.value)

async function pick(h: { field: string; value: string }) {
  if (!one.value) {
    if (await tie(props.links, h.field, h.value)) emit('done')
    return
  }
  if (tied(h)) await untie(one.value.url, h.field, h.value)
  else await tie([one.value], h.field, h.value)
}
const count = (h: ValueHit) => `${h.what} · ${h.n}`
</script>

<template>
  <div class="eyebrow mlabel">{{ one ? 'Tie it to a page' : `Tie ${many(links.length, 'link')} to the page of` }}</div>
  <div class="find"><div class="inbox"><Icon name="search" :size="14" />
    <input v-model="q" v-focus class="in small" placeholder="Any author, tag, studio, character…" spellcheck="false" /></div></div>
  <div class="vals scroll">
    <template v-if="q.trim()">
      <button v-for="h in found" :key="h.field + h.value" class="item" @click="pick(h)">
        <span v-if="one" class="fbox" :class="{ on: tied(h) }"><Icon v-if="tied(h)" name="check" :size="10" /></span>
        <ValueMark :field="h.field" :value="h.value" /><span class="v">{{ h.value }}</span><span class="meta">{{ count(h) }}</span>
      </button>
      <div v-if="!found.length" class="hint say">No author, tag or other value is called that.</div>
    </template>
    <template v-else-if="one">
      <template v-if="on.length">
        <div class="eyebrow mlabel">On the page of</div>
        <button v-for="l in on" :key="l.field + l.value" class="item" title="Untie — it stays saved" @click="pick(l)">
          <span class="fbox on"><Icon name="check" :size="10" /></span>
          <ValueMark :field="l.field" :value="l.value" /><span class="v">{{ l.value }}</span><span class="meta">{{ what(l.field) }}</span>
        </button>
      </template>
      <template v-if="named.length">
        <div class="eyebrow mlabel">Named in it</div>
        <button v-for="h in named" :key="h.field + h.value" class="item" @click="pick(h)">
          <span class="fbox"></span>
          <ValueMark :field="h.field" :value="h.value" /><span class="v">{{ h.value }}</span><span class="meta">{{ count(h) }}</span>
        </button>
      </template>
      <div v-if="!on.length && !named.length" class="hint say">Type the name of an author, a tag, a studio…</div>
    </template>
    <div v-else class="hint say">Type the name of an author, a tag, a studio…</div>
  </div>
  <template v-if="one">
    <div class="sep"></div>
    <div class="hint say">A page shows it under the name it has here, and follows it if it changes.</div>
  </template>
</template>

<style scoped>
.find { padding: var(--sp-1); }
.find .inbox { width: 100%; }
.vals { display: flex; flex-direction: column; gap: 1px; max-height: 320px; }
.say { padding: var(--sp-1) 10px var(--sp-2); }
</style>
