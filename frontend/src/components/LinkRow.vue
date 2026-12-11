<script setup lang="ts">
// One saved link in the Sources page's list: its box, its name over its
// address, the pages it is on, when it was saved, and what can be done to it. A
// component of its own so that thousands stay quick to tick: only the row
// ticked is drawn again.
import Icon from './Icon.vue'
import ValueMark from './ValueMark.vue'
import { dayOf, readableUrl, type Bookmark, type PageLinkOn } from '../data'
import { openValuePage } from '../nav'

// `flat`: listed under its address with the others saved at it, so it says its folder
const props = defineProps<{ b: Bookmark; on: boolean; flat: boolean; pages: PageLinkOn[] }>()
defineEmits<{
  (e: 'tick', by: MouseEvent): void; (e: 'open'): void; (e: 'edit'): void; (e: 'remove'): void; (e: 'tie', at: HTMLElement): void
  (e: 'lift'): void; (e: 'over', by: DragEvent): void; (e: 'land'): void; (e: 'end'): void
}>()

const under = () => (props.flat ? (props.b.folder ? `In ${props.b.folder}` : 'No folder') : readableUrl(props.b.url).replace(/^https?:\/\//, ''))
</script>

<template>
  <div class="tr two link" :class="{ on }" :draggable="!flat" @click="$emit('tick', $event)" @dblclick="$emit('open')"
       @dragstart="$emit('lift')" @dragover="$emit('over', $event)" @drop.prevent="$emit('land')" @dragend="$emit('end')">
    <button class="check" title="Shift-click selects everything in between" @click.stop="$emit('tick', $event)" @dblclick.stop>
      <span class="fbox" :class="{ on }"><Icon v-if="on" name="check" :size="10" /></span>
    </button>
    <div class="main">
      <Icon name="star" :size="12" fill="currentColor" class="saved" />
      <b :title="b.name">{{ b.name }}</b>
      <span class="hint" :title="readableUrl(b.url)">{{ under() }}</span>
    </div>
    <span class="pgs" :title="pages.length > 1 ? `On the pages of ${pages.map((l) => l.value).join(', ')}` : ''">
      <button v-if="pages.length" class="chip" :title="`Open the page of ${pages[0].value}`"
              @click.stop="openValuePage(pages[0].field, pages[0].value)" @dblclick.stop>
        <ValueMark :field="pages[0].field" :value="pages[0].value" /><span class="v">{{ pages[0].value }}</span>
      </button>
      <span v-if="pages.length > 1" class="meta">+{{ pages.length - 1 }}</span>
    </span>
    <span class="meta" :title="b.added ? `Saved on ${dayOf(b.added)}` : ''">{{ dayOf(b.added) }}</span>
    <div class="acts" @dblclick.stop>
      <button class="iconbtn small plain" title="Open in the browser" @click.stop="$emit('open')"><Icon name="browser" :size="14" /></button>
      <button class="iconbtn small plain" title="Tie it to a page — an author, a tag…"
              @click.stop="$emit('tie', $event.currentTarget as HTMLElement)"><Icon name="tag" :size="14" /></button>
      <button class="iconbtn small plain" title="Change the name and the address" @click.stop="$emit('edit')"><Icon name="edit" :size="14" /></button>
      <button class="iconbtn small plain danger" title="Delete" @click.stop="$emit('remove')"><Icon name="trash" :size="14" /></button>
    </div>
    <span v-if="!flat" class="grip"><Icon name="more" :size="14" /></span>
  </div>
</template>

<style scoped>
.main > .saved { color: var(--fav); }
.pgs { display: flex; align-items: center; gap: var(--sp-1); min-width: 0; overflow: hidden; }
.pgs > .chip { min-width: 0; }
.pgs > .meta { flex: none; }
</style>
