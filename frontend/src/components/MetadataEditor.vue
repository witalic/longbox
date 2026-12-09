<script setup lang="ts">
// The ONE metadata editor (design/state-model.md §4): used by the Title view's
// edit mode and the browser's capture panel. Every field is the same widget —
// one label row (name · provenance badge · pick/clear actions) over a full-width
// control, in a single column so it works in the 344px capture dock as-is.
// A human edit marks the field `manual`, making it untouchable for auto capture.
//
// WHICH fields exist is not decided here. The registry is served by the backend
// (design/metadata-model.md), so a field the app gains — or the user defines —
// draws itself without a line of code in this file.
import { computed, reactive, ref, watch } from 'vue'
import { DEFAULT_STATUSES, FLAG_DEFS, fieldBlocks, type FieldDef, type FlagKey } from '../data'
import { addFlags, arrive, clearField, draftState, ruleTarget, setCoverUrl, setManual, throughRules, unlinkSource } from '../draft'
import { store, visibleFields } from '../store'
import Combo from './Combo.vue'
import Icon from './Icon.vue'

const props = withDefaults(defineProps<{
  capture?: boolean // show per-field pick buttons (browser context)
  wide?: boolean    // two columns — a title page has the room, the 344px dock does not
  // Which fields to offer. 'title' honours what the user hid on title pages;
  // the dock lists everything until the SOURCE says otherwise (a different scope).
  surface?: 'title' | 'capture'
  // capture only: ids this SOURCE does not offer (kept in its recipe)
  hidden?: string[]
}>(), { capture: false, wide: false, surface: 'capture', hidden: () => [] })

// In two columns the bespoke rows and the long ones still take the full width.
// A title does NOT: a one-line name in a 900px input reads as a mistake.
const SPAN = new Set(['cover', 'flags', 'multiline'])
function spans(f: FieldDef): boolean { return props.wide && SPAN.has(f.control) }

const blocks = computed(() => fieldBlocks(rows.value))

// A one-line field shows one line of a value that may be far longer — a title
// with a subtitle, a row of alternates joined by bars. Such a row can be OPENED
// into a wrapping box, and the control to do it appears only when there is more
// than a line's worth to see: a short field keeps its quiet row.
const opened = reactive<Record<string, boolean>>({})
const LONG_ENOUGH = 42
function canOpen(f: FieldDef): boolean {
  return f.control === 'line' && (!!opened[f.id] || text(f).length > LONG_ENOUGH)
}

const emit = defineEmits<{
  (e: 'capture', field: string): void
  (e: 'merge', field: string): void
}>()

const d = computed(() => draftState.cur)
const rows = computed(() => {
  const editable = store.fields.filter((f) => f.editable)
  if (props.surface === 'title') return visibleFields('title', editable)
  return editable.filter((f) => f.required || !props.hidden.includes(f.id))
})

// The draft's meta as a bag: which keys are in it is the registry's business,
// not this component's.
type Bag = Record<string, unknown>
const bag = () => (d.value!.meta as unknown as Bag)

function text(f: FieldDef): string { return String(bag()[f.id] ?? '') }
function setText(f: FieldDef, value: string) { bag()[f.id] = value; setManual(f.id) }
// A chips value is a list. A draft saved before a field became one — or a
// capture that stored text — must not be spread into one chip per CHARACTER,
// which is what `v-for` over a string does.
function list(f: FieldDef): string[] {
  const v = bag()[f.id]
  if (Array.isArray(v)) return v as string[]
  return typeof v === 'string' && v.trim() ? [v] : []
}

function badge(field: string): 'auto' | 'manual' | '' {
  return d.value?.provenance[field]?.origin ?? ''
}

// Open vocabularies: everything the library already holds, minus what this
// title already carries. Only STATUS is seeded with values the vault may not
// have yet — a small closed set every library ends up using. TYPE is not: a
// suggested word nobody in this vault uses is how one library ends up holding
// `comic` and `comics` with one title under each.
const COMMON: Record<string, readonly string[]> = { status: DEFAULT_STATUSES }
function suggestions(f: FieldDef): string[] {
  const all = [...new Set([...(COMMON[f.id] ?? []), ...(store.vocab[f.id] ?? [])])]
  return f.control === 'chips' ? all.filter((v) => !list(f).includes(v)) : all
}

// What a library rule made of something the owner TYPED — shown under the
// field, so a rule is never a surprise, with the way to keep the typed spelling
// this once (design/metadata-management.md §4). Notes belong to the draft they
// were made in: another draft starts with none.
interface TypedNote { typed: string; became: string; by: string; added: string[] }
const notes = reactive<Record<string, TypedNote>>({})
watch(d, () => { for (const k of Object.keys(notes)) delete notes[k] })
const labelOf = (id: string) => (store.fields.find((f) => f.id === id)?.label ?? id).toLowerCase()

// What a rule put into OTHER fields than the one typed (a tag moved to status,
// a flag) goes there too — the owner typed it, so it is theirs. The sidecar saw
// the draft's values, so a single field it fills was empty and a list it
// returns already holds what was there.
function takeOthers(f: FieldDef, values: Record<string, string | string[]>, changed: Record<string, string>) {
  for (const k of Object.keys(changed)) {
    if (k === f.id) continue
    if (k === 'flags') addFlags(d.value!, values[k])
    else bag()[k] = values[k]
    setManual(k)
  }
}
function noteFor(f: FieldDef, typed: string, values: Record<string, string | string[]>,
                 changed: Record<string, string>, added: string[]) {
  const others = Object.keys(changed).filter((k) => k !== f.id)
  if (!changed[f.id] && !others.length) {
    delete notes[f.id]
    return
  }
  const own = values[f.id]
  const became = [
    ...(Array.isArray(own) ? own : own ? [own] : []),
    ...others.map((k) => `${labelOf(k)}: ${[values[k]].flat().join(', ')}`),
  ].join(' · ') || 'nothing'
  notes[f.id] = { typed, became, by: changed[f.id] || changed[others[0]], added }
}

async function addChip(f: FieldDef, value: string) {
  const s = value.trim()
  const draft = d.value
  if (!s || !draft) return
  const ruled = await throughRules({ [f.id]: [s] }, '', ruleTarget(draft, false))
  if (d.value !== draft) return // the draft was replaced meanwhile
  const b = bag()
  if (!Array.isArray(b[f.id])) b[f.id] = []
  const l = b[f.id] as string[]
  const own = ruled.values[f.id]
  const added = (Array.isArray(own) ? own : []).filter((v) => !l.includes(v))
  if (added.length) {
    l.push(...added)
    setManual(f.id)
  }
  takeOthers(f, ruled.values, ruled.changed)
  noteFor(f, s, ruled.values, ruled.changed, added)
}
// A value committed into a vocabulary (type, status) goes through the rules —
// the combo is lazy, so this is a pick, an Enter or a blur, never a keystroke.
async function setVocab(f: FieldDef, value: string) {
  setText(f, value)
  const draft = d.value
  if (!value.trim() || !draft) return
  const ruled = await throughRules({ [f.id]: value }, '', ruleTarget(draft, false))
  if (d.value !== draft || text(f) !== value) return
  const own = ruled.values[f.id]
  if (ruled.changed[f.id]) setText(f, typeof own === 'string' ? own : '')
  takeOthers(f, ruled.values, ruled.changed)
  noteFor(f, value, ruled.values, ruled.changed, [])
}
// Store what was typed, this once, instead of what the rule made of it.
function keepTyped(f: FieldDef) {
  const n = notes[f.id]
  if (!n) return
  if (f.control === 'chips') {
    const l = list(f)
    for (const v of n.added) {
      const i = l.indexOf(v)
      if (i >= 0) l.splice(i, 1)
    }
    if (!l.includes(n.typed)) l.push(n.typed)
  } else {
    bag()[f.id] = n.typed
  }
  setManual(f.id)
  delete notes[f.id]
}
function removeChip(f: FieldDef, i: number) {
  list(f).splice(i, 1)
  setManual(f.id)
}

function flag(k: FlagKey): boolean { return !!d.value?.meta.flags[k] }
// a flag the owner sets or clears is theirs: capture (and a rule) may not undo it
function toggleFlag(k: FlagKey) {
  if (!d.value) return
  d.value.meta.flags[k] = !d.value.meta.flags[k]
  setManual('flags')
}

// A cover by its address, typed in place — Electron has no window.prompt.
const coverUrlOpen = ref(false)
const coverUrl = ref('')
const coverUrlBad = ref(false)
function openCoverUrl() {
  coverUrlOpen.value = !coverUrlOpen.value
  coverUrl.value = d.value?.cover.sourceUrl || ''
  coverUrlBad.value = false
}
function useCoverUrl() {
  const url = coverUrl.value.trim()
  if (!/^https?:\/\//i.test(url)) {
    coverUrlBad.value = true
    return
  }
  setCoverUrl(url, d.value?.meta.source.url || '')
  coverUrlOpen.value = false
}
// another draft is another cover
watch(d, () => { coverUrlOpen.value = false })
function coverBg(preview: string) {
  return preview ? { background: `#181a1f url('${preview.replace(/'/g, '%27')}') center/cover no-repeat` } : {}
}
</script>

<template>
  <div v-if="d" class="me" :class="{ wide: props.wide }">
    <template v-for="b in blocks" :key="b.key">
    <div class="blocklbl"><span>{{ b.label }}</span><i class="rule"></i></div>
    <div class="blockrows">
    <div v-for="f in b.rows" :key="f.id" class="fieldrow" :class="{ span: spans(f) }">
      <div class="lblrow">
        <span class="lbl">{{ f.label.toUpperCase() }}<span v-if="f.required" class="req">*</span></span>
        <span v-if="badge(f.id)" class="pbadge" :class="badge(f.id)">{{ badge(f.id) }}</span>
        <span v-if="d.ruled[f.id]" class="pbadge ruled" :title="`Changed by ${d.ruled[f.id]} on its way in`">rule</span>
        <span v-if="f.control !== 'flags'" class="acts">
          <button v-if="props.capture" class="fact" title="Pick on page" @click="emit('capture', f.id)"><Icon name="pick" :size="12" :sw="1.9" /></button>
          <!-- a list can be gathered across pages; a single value can only be replaced -->
          <button v-if="props.capture && f.type === 'list'" class="fact"
                  title="Merge this page's values in — new ones are added, the ones already here are left alone"
                  @click="emit('merge', f.id)"><Icon name="plus" :size="11" :sw="2.4" /></button>
          <button v-if="canOpen(f)" class="fact"
                  :title="opened[f.id] ? 'Back to one line' : 'Open the field — the value is longer than the row'"
                  @click="opened[f.id] = !opened[f.id]">
            <Icon name="chevron" :size="11" :sw="2.2"
                  :style="opened[f.id] ? 'transform:rotate(180deg)' : ''" />
          </button>
          <button v-if="f.control === 'cover'" class="fact wide" :class="{ on: coverUrlOpen }" title="Use an image URL"
                  @click="openCoverUrl">URL</button>
          <button class="fact" :disabled="f.control === 'cover' && d.cover.kind === 'none'"
                  :title="f.required ? 'Clear' : `Clear — ${f.label.toLowerCase()} is optional`"
                  @click="clearField(f.id)"><Icon name="x" :size="10" :sw="2.4" /></button>
        </span>
      </div>

      <!-- one control per shape; the registry says which -->
      <!-- opened: the same textarea a multiline field uses, kept short -->
      <textarea v-if="f.control === 'line' && opened[f.id]" :value="text(f)" class="in area ta open"
                :class="{ tin: f.id === 'title', needed: f.required && !text(f).trim() }"
                :placeholder="f.placeholder"
                @input="setText(f, ($event.target as HTMLTextAreaElement).value)"></textarea>
      <input v-else-if="f.control === 'line'" :value="text(f)" class="in"
             :class="{ tin: f.id === 'title', needed: f.required && !text(f).trim(), yearin: f.id === 'year' }"
             :placeholder="f.placeholder" @input="setText(f, ($event.target as HTMLInputElement).value)" />

      <textarea v-else-if="f.control === 'multiline'" :value="text(f)" class="in area ta"
                :placeholder="f.placeholder"
                @input="setText(f, ($event.target as HTMLTextAreaElement).value)"></textarea>

      <input v-else-if="f.control === 'number'" :value="text(f)" class="in numin"
             type="number" inputmode="decimal" :placeholder="f.placeholder"
             @input="setText(f, ($event.target as HTMLInputElement).value)" />

      <input v-else-if="f.control === 'date'" :value="text(f)" class="in datein"
             type="date" @input="setText(f, ($event.target as HTMLInputElement).value)" />

      <Combo v-else-if="f.control === 'vocab'" :model-value="text(f)" :suggestions="suggestions(f)"
             wide lazy :placeholder="f.placeholder" @update:model-value="arrive(setVocab(f, $event))" />

      <div v-else-if="f.control === 'chips'" class="chips">
        <span v-for="(v, i) in list(f)" :key="v" class="chip" :class="{ ruled: notes[f.id]?.added.includes(v) }">{{ v }}<span v-if="notes[f.id]?.added.includes(v)" class="rmark">RULE</span><span class="rm" @click="removeChip(f, i)">×</span></span>
        <Combo :suggestions="suggestions(f)" add-mode :placeholder="f.placeholder" @add="arrive(addChip(f, $event))" />
      </div>

      <div v-else-if="f.control === 'flags'" class="flagrow">
        <label v-for="fl in FLAG_DEFS" :key="fl.key" class="flag"
               :style="{ color: flag(fl.key) ? fl.color : 'var(--tx2)', borderColor: flag(fl.key) ? fl.color : 'var(--line)' }"
               @click="toggleFlag(fl.key)">
          <span class="box" :style="{ borderColor: flag(fl.key) ? fl.color : 'var(--line)', background: flag(fl.key) ? fl.color : 'transparent' }">
            <Icon v-if="flag(fl.key)" name="check" :size="9" :sw="3.2" style="color:var(--accent-ink)" />
          </span>{{ fl.label }}
        </label>
      </div>

      <div v-else-if="f.control === 'cover'" class="coverrow">
        <div class="coverthumb" :style="coverBg(d.cover.preview)">
          <Icon v-if="!d.cover.preview" name="image" :size="16" style="color:var(--tx3)" />
        </div>
        <div class="coverhint">
          <template v-if="d.cover.kind === 'captured'">Captured from the page — the stored bytes are exactly this image.</template>
          <template v-else-if="d.cover.kind === 'url'">From URL — fetched when you save.</template>
          <template v-else-if="d.cover.kind === 'keep'">Keeping the stored cover.</template>
          <template v-else>No cover yet{{ props.capture ? ' — pick it on the page or paste a URL' : '' }}.</template>
        </div>
      </div>
      <div v-if="f.control === 'cover' && coverUrlOpen" class="urlrow">
        <input v-model="coverUrl" class="in mono" placeholder="https://… — the image's own address" autofocus
               @input="coverUrlBad = false" @keydown.enter="useCoverUrl" @keydown.esc="coverUrlOpen = false" />
        <button class="btn ghost small" @click="coverUrlOpen = false">Cancel</button>
        <button class="btn accent small" :disabled="!coverUrl.trim()" @click="useCoverUrl">Use</button>
      </div>
      <div v-if="f.control === 'cover' && coverUrlOpen && coverUrlBad" class="urlbad">An image address starts with http:// or https://.</div>

      <!-- what a rule made of something you typed, and the way to keep your spelling -->
      <div v-if="notes[f.id]" class="rulenote">
        You typed <b>{{ notes[f.id].typed }}</b> — stored as <b>{{ notes[f.id].became }}</b> by {{ notes[f.id].by }}.
        <button class="keep" @click="keepTyped(f)">Keep as typed</button>
      </div>
    </div>
    <!-- the page the title is captured from: not a field (library/fields.py),
         but where a title page unlinks it -->
    <div v-if="b.key === 'identity' && props.surface === 'title'" class="fieldrow">
      <div class="lblrow">
        <span class="lbl">SOURCE</span>
        <span class="acts">
          <button class="fact" :disabled="!d.meta.source.url"
                  title="Unlink — the title and its entries stay; Capture from web no longer opens this page"
                  @click="unlinkSource"><Icon name="x" :size="10" :sw="2.4" /></button>
        </span>
      </div>
      <div v-if="d.meta.source.url" class="srcline" :title="d.meta.source.url">
        <span class="srcdom">{{ d.meta.source.domain || d.meta.source.url }}</span>
        <span class="srcurl">{{ d.meta.source.url }}</span>
      </div>
      <div v-else class="coverhint">Not linked — capturing from a page links it.</div>
    </div>
    </div>
    </template>
  </div>
</template>

<style scoped>
.me { display: flex; flex-direction: column; gap: 4px; min-width: 0; }
/* a form is read, not filled edge to edge: two columns of a readable width,
   which shrink together rather than stretching to whatever the window is */
.me.wide { max-width: 900px; }
.blocklbl { display: flex; align-items: center; gap: 10px; font: 700 10px/1 ui-monospace, monospace;
             letter-spacing: .16em; color: var(--tx2); padding: 22px 0 10px; }
.blocklbl:first-child { padding-top: 2px; }
/* the rule is what makes it a HEADING and not another field label */
.blocklbl .rule { flex: 1; height: 1px; background: var(--line); }
.blockrows { display: flex; flex-direction: column; gap: 13px; min-width: 0; }
.me.wide .blockrows { display: grid; grid-template-columns: repeat(2, minmax(0, 420px)); gap: 13px 20px; align-items: start; }
.me.wide .span { grid-column: 1 / -1; }

.fieldrow { display: flex; flex-direction: column; gap: 6px; min-width: 0; }
.lblrow { display: flex; align-items: center; gap: 7px; min-height: 20px; }
.lbl { font: 700 9px/1 ui-monospace, monospace; letter-spacing: .12em; color: var(--tx3); }
.req { color: var(--warn); margin-left: 2px; }
.acts { margin-left: auto; display: flex; gap: 3px; align-items: center; }
.fact { height: 20px; min-width: 20px; display: inline-flex; align-items: center; justify-content: center; border: none; border-radius: 5px; background: transparent; color: var(--tx3); cursor: pointer; padding: 0 3px; }
.fact:hover { background: var(--hover); color: var(--tx); }
.fact.wide { font: 700 9px/1 ui-monospace, monospace; letter-spacing: .06em; padding: 0 6px; }
.fact:disabled { opacity: .4; cursor: default; }
.fact.on { background: var(--accentSoft); color: var(--accent); }

/* provenance badge — the field widget's origin mark */
.pbadge { font: 700 8px/1 ui-monospace, monospace; letter-spacing: .1em; text-transform: uppercase; padding: 3px 6px; border-radius: 4px; flex: none; }
.pbadge.auto { color: var(--accent); background: var(--accentSoft); }
.pbadge.manual { color: var(--warn); background: rgba(214,164,79,.12); }
.pbadge.ruled { color: var(--accent); border: 1px solid color-mix(in srgb, var(--accent) 45%, transparent); }
.chip.ruled { border-color: color-mix(in srgb, var(--accent) 55%, var(--line)); }
.rmark { font: 700 8px/1 ui-monospace, monospace; letter-spacing: .06em; color: var(--accent); }
.rulenote { margin-top: 6px; font: 400 11.5px/1.45 system-ui; color: var(--tx3); }
.rulenote b { color: var(--tx2); font-weight: 600; }
.keep { border: none; background: transparent; padding: 0; margin-left: 4px; color: var(--accent); font: 600 11.5px/1 system-ui; cursor: pointer; }

.in { font: 500 12.5px/1.3 system-ui; color: var(--tx); background: var(--panel); border: 1px solid var(--line); border-radius: 7px; padding: 8px 10px; outline: none; width: 100%; }
.in:focus { border-color: var(--accent); box-shadow: 0 0 0 2px var(--accentSoft); }
.tin { font-weight: 600; }
.tin.needed { border-color: color-mix(in srgb, var(--warn) 55%, var(--line)); }
.yearin { width: 110px; }
.numin { width: 140px; }
.datein { width: 170px; }
.ta { min-height: 76px; resize: vertical; }
/* an opened one-line field: enough room for a long title, not a description */
.ta.open { min-height: 58px; line-height: 1.45; }

.coverrow { display: flex; gap: 12px; align-items: flex-start; }
.coverthumb { width: 76px; height: 110px; flex: none; border-radius: 6px; border: 1px solid var(--line); background: var(--panel2); display: flex; align-items: center; justify-content: center; overflow: hidden; }
.coverhint { font: 400 11px/1.5 system-ui; color: var(--tx3); padding-top: 4px; min-width: 0; }
.urlrow { display: flex; gap: 6px; align-items: center; margin-top: 8px; }
.urlrow .in { flex: 1; min-width: 0; height: 30px; font: 400 11px/1 ui-monospace, monospace; }
.urlbad { margin-top: 5px; font: 400 11px/1.4 system-ui; color: var(--warn); }
.srcline { display: flex; align-items: baseline; gap: 8px; min-width: 0; font: 500 12.5px/1.3 system-ui; color: var(--tx); padding: 8px 10px; border: 1px solid var(--line); border-radius: 7px; background: var(--panel); }
.srcdom { flex: none; }
.srcurl { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 11px; color: var(--tx3); }


.flagrow { display: flex; gap: 7px; flex-wrap: wrap; }
.flag { display: inline-flex; align-items: center; gap: 6px; cursor: pointer; font: 500 10.5px/1 system-ui; border: 1px solid; padding: 6px 9px; border-radius: 6px; }
.flag .box { width: 12px; height: 12px; border-radius: 3px; border: 1.5px solid; display: inline-flex; align-items: center; justify-content: center; }

.chips { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; min-width: 0; }
.chip { display: inline-flex; align-items: center; gap: 6px; font: 500 11.5px/1 system-ui; color: var(--tx); background: var(--panel2); border: 1px solid var(--line); padding: 5px 9px; border-radius: 6px; max-width: 100%; }
.rm { color: var(--tx3); cursor: pointer; font-size: 13px; }
.rm:hover { color: var(--adult); }
</style>
