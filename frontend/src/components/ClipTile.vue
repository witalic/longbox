<script setup lang="ts">
// An entry as a Watch feed shows it (design/watch.md): its picture, its maker's
// face beside its name, people and when — or, `size`d, beside its text in a
// column. A click opens it in the tab (Back returns to the list as it was), a
// middle-click in a new one behind. Why it is offered says itself under it; its
// ⋯ does the rest, in whatever list it stands.
import { computed, inject, ref } from 'vue'
import Avatar from './Avatar.vue'
import EntryPreview from './EntryPreview.vue'
import Icon from './Icon.vue'
import MenuButton from './MenuButton.vue'
import type { TitleCard, WatchItem } from '../data'
import { openTitle } from '../nav'
import { WATCH_TAB, goWatch, liveEntry, openValue, putLater, stepBeside, type WatchPlace } from '../watch'
import { entryIsNew, entryLength, entryName, entryShortName, entryWhen } from '../watchcards'

const props = withDefaults(defineProps<{
  item: WatchItem
  title?: TitleCard
  size?: '' | 'beside' | 'small' | 'tiny'
  on?: boolean
  // a list played in order: the entry's number at its start ('' — it has none),
  // and its name without the series — unless the list is of several works (`full`)
  ord?: string
  full?: boolean
  snip?: string
  // Later's own list: the entry plays on through Later, and is not offered to it again
  inLater?: boolean
  // in the list beside the stage: a click changes the stage, and the list stays
  beside?: boolean
}>(), { size: '', on: false, ord: undefined, full: false, snip: '', inLater: false, beside: false })

const tab = inject(WATCH_TAB, undefined)
const e = computed(() => liveEntry(props.item.entry))
const whole = computed(() => !!props.item.series)
const name = computed(() => (props.ord !== undefined && !props.full ? entryShortName(e.value, props.title)
  : entryName(e.value, props.title, whole.value)))
const people = computed(() => props.title?.authors ?? [])
const when = computed(() => (whole.value ? 'View the whole series' : entryWhen(e.value, props.title)))
const length = computed(() => entryLength(e.value, props.title, whole.value))
const fresh = computed(() => entryIsNew(e.value))
// its ⋯ is made once it is pointed at: a feed of hundreds of cards keeps no menus it never opens
const armed = ref(false)

function open(background: boolean) {
  if (props.beside && !background && tab) return stepBeside(tab, e.value.titleId, e.value.id)
  const place: WatchPlace = { kind: 'watch', title: e.value.titleId, entry: e.value.id }
  goWatch(props.inLater ? { ...place, list: 'later' } : place, background, tab)
}
const series = (background = false) => goWatch({ kind: 'series', title: e.value.titleId }, background, tab)
const person = (who: string, background = false) => openValue('authors', who, background)
</script>

<template>
  <div class="tile clip link" :class="[size && 'beside', size, { on }]" :title="name"
       @click="open(false)" @mousedown.middle.prevent="open(true)" @mouseenter="armed = true">
    <span v-if="ord !== undefined" class="ord meta">
      <Icon v-if="on" name="play" :size="10" fill="currentColor" /><template v-else>{{ ord }}</template>
    </span>
    <div class="cover">
      <EntryPreview :title-id="e.titleId" :chapter="e" :tiny="item.tiny" marks />
      <span v-if="fresh" class="nw"><span class="badge solid">New</span></span>
      <span v-if="length" class="badge media len"><Icon v-if="whole" name="list" :size="10" />{{ length }}</span>
    </div>
    <div class="mb">
      <span v-if="!size && people[0]" class="face" :title="people[0]" @click.stop="person(people[0])"
            @mousedown.middle.prevent.stop="person(people[0], true)"><Avatar :name="people[0]" /></span>
      <div class="tx">
        <div class="tt">{{ name }}</div>
        <div v-if="!size && people.length" class="ln" :title="people.join(', ')">
          <template v-for="(who, i) in people" :key="who">{{ i ? ', ' : '' }}<span class="lk"
            @click.stop="person(who)" @mousedown.middle.prevent.stop="person(who, true)">{{ who }}</span></template>
        </div>
        <div class="ln" :title="when">
          <span v-if="whole" class="lk" @click.stop="series()" @mousedown.middle.prevent.stop="series(true)">{{ when }}</span>
          <template v-else>{{ when }}</template>
        </div>
        <div v-if="size && size !== 'tiny' && people.length && ord === undefined" class="ln who" :title="people.join(', ')">
          <template v-for="(who, i) in people" :key="who">{{ i ? ', ' : '' }}<span class="lk"
            @click.stop="person(who)" @mousedown.middle.prevent.stop="person(who, true)">{{ who }}</span></template>
        </div>
        <div v-if="item.why && size !== 'tiny'" class="ln why" :title="`Why it is here: ${item.why}`">{{ item.why }}</div>
        <div v-if="snip && size" class="snip">{{ snip }}</div>
      </div>
      <span v-if="size !== 'tiny'" class="more" @click.stop @mousedown.middle.prevent.stop>
        <MenuButton v-if="armed" plain small :width="250">
          <template #default="{ close }">
            <button v-if="!inLater" class="item" @click="close(); putLater(e.titleId, e.id)">
              <Icon name="later" :size="14" /><span class="v">Later</span>
            </button>
            <button class="item" @click="close(); open(true)"><Icon name="plus" :size="14" /><span class="v">Open in a new tab</span></button>
            <button v-if="title && title.chapterCount > 1" class="item" @click="close(); series()">
              <Icon name="list" :size="14" /><span class="v">Go to the series</span>
            </button>
            <button v-for="who in people" :key="who" class="item" @click="close(); person(who)">
              <Icon name="authors" :size="14" /><span class="v">Go to {{ who }}</span>
            </button>
            <button class="item" @click="close(); openTitle(e.titleId)"><Icon name="library" :size="14" /><span class="v">Open in the library</span></button>
          </template>
        </MenuButton>
      </span>
    </div>
  </div>
</template>

<style scoped>
/* the length clears the progress line under it */
.cover .len { position: absolute; right: var(--sp-2); bottom: var(--sp-3); }
.mb { display: flex; align-items: flex-start; gap: var(--sp-4); min-width: 0; flex: 1; }
.face { flex: none; display: flex; cursor: pointer; }
.tx { flex: 1; min-width: 0; display: flex; flex-direction: column; }
.ln { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font: 400 var(--fs-ui)/1.5 var(--sans); color: var(--tx3); }
.tile.small .ln, .tile.tiny .ln { font-size: var(--fs-small); }
.lk { cursor: pointer; }
.lk:hover { color: var(--tx); }
.who { margin-top: var(--sp-2); }
.snip { margin-top: var(--sp-3); display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; font: 400 var(--fs-ui)/1.5 var(--sans); color: var(--tx3); }
.more { flex: none; width: var(--h-ctl-s); height: var(--h-ctl-s); margin: calc(-1 * var(--sp-1)) calc(-1 * var(--sp-3)) 0 0; visibility: hidden; }
.tile:hover .more, .more:has(.on) { visibility: visible; }
.ord { width: var(--h-ctl-s); flex: none; align-self: center; display: flex; justify-content: center; }
.tile.on .ord { color: var(--accent); }
/* why it is offered: the rule that put it here, said on the card */
.why { color: var(--tx2); }
</style>
