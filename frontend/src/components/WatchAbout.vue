<script setup lang="ts">
// What the entry on the stage is (design/watch.md §5): one box under its
// buttons, everything the work's record holds said once — the same fields as on
// its title page (facts.ts), each value a step to its page in Watch. Who made
// it stands over the box, and is not said again (`maker`: the field it was).
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import SourceChips from './SourceChips.vue'
import { FLAG_DEFS, ago, type Chapter, type Title } from '../data'
import { factsOf, sourcesOf } from '../facts'
import { leadsOn } from '../peek'
import { store, visibleFields } from '../store'
import { openValue } from '../watch'
import { capital, entryWhen } from '../watchcards'

const props = defineProps<{ title: Title; chapter: Chapter; maker: string }>()
const t = computed(() => props.title)
const c = computed(() => props.chapter)
const line = computed(() => [capital(t.value.type || ''), t.value.year, t.value.status].filter(Boolean))
const flags = computed(() => FLAG_DEFS.filter((f) => t.value.flags[f.key]))
const said = computed(() => [c.value.section, c.value.dlAt && `added ${ago(c.value.dlAt)}`,
  c.value.read === 'read' && entryWhen({ ...c.value, titleId: t.value.id, order: 0 }, t.value)].filter(Boolean))
const values = computed(() => [...t.value.genres.map((v) => ({ field: 'genres', v })), ...t.value.tags.map((v) => ({ field: 'tags', v }))])

// the rest of the record, a cell a field: its values as chips, or its text
interface Cell { label: string; field: string; list: string[]; text: string; opens: boolean; figure: boolean; wide: boolean }
const cell = (label: string, field: string, list: string[], text = '', opens = !!list.length, figure = false): Cell =>
  ({ label, field, list, text, opens, figure, wide: list.length > 3 || [...list, text].join('').length > 32 })
const facts = computed(() => factsOf(t.value, visibleFields('title', store.fields.filter((f) => f.editable))))
const cells = computed<Cell[]>(() => [
  ...(props.maker !== 'studio' && t.value.studio.length ? [cell('Studio', 'studio', t.value.studio)] : []),
  ...(t.value.characters.length ? [cell('Cast', 'characters', t.value.characters)] : []),
  ...(t.value.alt ? [cell('Also known as', 'alt', [], t.value.alt)] : []),
  ...facts.value.filter(({ f }) => f.control !== 'multiline')
    .map(({ f, list, text }) => cell(f.label, f.id, list, list.length ? '' : text, leadsOn(f), f.type === 'number' || f.type === 'date')),
])
const notes = computed(() => facts.value.filter(({ f }) => f.control === 'multiline'))
const sources = computed(() => sourcesOf(t.value).length)

// a long description opens whole when asked
const whole = ref(false)
const long = ref(false)
const descEl = ref<HTMLElement | null>(null)
function measure() {
  if (descEl.value && !whole.value) long.value = descEl.value.scrollHeight > descEl.value.clientHeight + 2
}
const sized = new ResizeObserver(measure)
watch(descEl, (el, was) => {
  if (was) sized.unobserve(was)
  if (el) sized.observe(el)
})
onBeforeUnmount(() => sized.disconnect())
watch(() => t.value.desc, () => void nextTick(measure))
</script>

<template>
  <div class="card about">
    <div v-if="line.length || flags.length || said.length" class="line">
      <span v-for="x in line" :key="x">{{ x }}</span>
      <span v-for="f in flags" :key="f.key" class="badge" :style="{ color: f.color }">{{ f.label }}</span>
      <span v-for="x in said" :key="String(x)" class="dim">{{ x }}</span>
    </div>
    <div v-if="t.desc">
      <p ref="descEl" class="prose desc" :class="{ cut: !whole }">{{ t.desc }}</p>
      <button v-if="long" class="lnk" @click="whole = !whole">{{ whole ? 'Show less' : 'Show more' }}</button>
    </div>
    <div v-if="values.length" class="vals">
      <button v-for="x in values" :key="`${x.field}:${x.v}`" class="chip" :class="{ dashed: x.field === 'tags' }"
              :title="`${x.v} — its page; middle-click for a new tab`" @click="openValue(x.field, x.v)"
              @mousedown.middle.prevent="openValue(x.field, x.v, true)"><span class="v">{{ x.v }}</span></button>
    </div>
    <div v-if="cells.length || notes.length || sources" class="cells">
      <div v-for="x in cells" :key="x.field" class="field" :class="{ broad: x.wide }">
        <span class="eyebrow">{{ x.label }}</span>
        <div v-if="x.list.length" class="vals">
          <component :is="x.opens ? 'button' : 'span'" v-for="v in x.list" :key="v" class="chip"
                     :title="x.opens ? `${v} — its page; middle-click for a new tab` : v" @click="x.opens && openValue(x.field, v)"
                     @mousedown.middle.prevent="x.opens && openValue(x.field, v, true)"><span class="v">{{ v }}</span></component>
        </div>
        <span v-else class="val" :class="{ mono: x.figure, lk: x.opens }"
              :title="x.opens ? 'Its page — middle-click for a new tab' : undefined" @click="x.opens && openValue(x.field, x.text)"
              @mousedown.middle.prevent="x.opens && openValue(x.field, x.text, true)">{{ x.text }}</span>
      </div>
      <div v-if="sources" class="field"><span class="eyebrow">{{ sources > 1 ? 'Sources' : 'Source' }}</span><div class="vals"><SourceChips :title="t" /></div></div>
      <div v-for="{ f, text } in notes" :key="f.id" class="field all"><span class="eyebrow">{{ f.label }}</span><p class="val">{{ text }}</p></div>
    </div>
  </div>
</template>

<style scoped>
.about { display: flex; flex-direction: column; gap: var(--sp-4); padding: var(--sp-5); }
.line { display: flex; flex-wrap: wrap; align-items: center; gap: var(--sp-1) var(--sp-4); font: 600 var(--fs-ui)/1.5 var(--sans); color: var(--tx); }
.line .dim { font-weight: 400; color: var(--tx2); }
.desc { margin: 0; max-width: 84ch; white-space: pre-line; overflow-wrap: anywhere; }
.desc.cut { display: -webkit-box; -webkit-line-clamp: 6; -webkit-box-orient: vertical; overflow: hidden; }
.desc + .lnk { margin-top: var(--sp-2); }
.vals { display: flex; flex-wrap: wrap; gap: var(--sp-2); min-width: 0; }
.cells { display: grid; grid-template-columns: repeat(auto-fill, minmax(190px, 1fr)); grid-auto-flow: dense; gap: var(--sp-5) var(--sp-6);
  padding-top: var(--sp-5); border-top: 1px solid var(--line); }
.cells:first-child { padding-top: 0; border-top: 0; }
.cells > .field { min-width: 0; }
.broad { grid-column: span 2; }
.all { grid-column: 1 / -1; }
/* one line stands as tall as the chips in the cells beside it */
.val { margin: 0; padding: 3px 0; max-width: 84ch; white-space: pre-line; overflow-wrap: anywhere; font: 500 var(--fs-ui)/1.5 var(--sans); color: var(--tx); }
.val.mono { font-family: var(--mono); }
.val.lk { cursor: pointer; }
.val.lk:hover { color: var(--accent); }
</style>
