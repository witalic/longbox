<script setup lang="ts">
// Titles as a list shows them — covers, a dense table or detailed rows — with
// what can be done to each: opened, rated, favourited, picked. The library's
// results and a value page's works are the same list (design/value-pages.md).
import { watch } from 'vue'
import Avatar from './Avatar.vue'
import CoverArt from './CoverArt.vue'
import Icon from './Icon.vue'
import Stars from './Stars.vue'
import { api } from '../api'
import { coverStyle, mediaLabel, orderedChaptersOf, statusColor, type Chapter, type TitleCard } from '../data'
import { ensurePoster, ensurePostersFor } from '../frames'
import type { Picking } from '../listing'
import { activeAppTab, followValue, openReader, openTitle, openTitleBackground, openValuePage, useShown } from '../nav'
import { loadTitles, setRating, store, toggleFav, type Density } from '../store'

// `titles`: the page of them on screen
const props = defineProps<{ titles: TitleCard[]; density: Density; picking: Picking }>()

function click(t: TitleCard) {
  if (props.picking.on) props.picking.toggle(t.id)
  else void openTitle(t.id)
}
// a person's chip leads to their page; on that very page, or while titles are
// being picked, it is part of the row
function clickPerson(t: TitleCard, name: string) {
  const here = activeAppTab()?.place
  const theirs = here?.kind === 'page' && here.field === 'authors' && here.value.toLowerCase() === name.toLowerCase()
  if (props.picking.on || theirs) click(t)
  else followValue('authors', name)
}

function unreadLabel(t: TitleCard): string {
  return t.unread > 0 ? `${t.unread} new` : '—'
}
// The expanded strip previews the FIRST downloaded chapter: its first pages as
// fixed-proportion tiles (2:3), horizontally scrollable when they overflow —
// same cached server-side thumbnails as the title page's pane.
const PREVIEW_PAGES = 10
// A list holds cards; a detailed row is drawn from its WHOLE title, asked for
// with the page it is on — nothing until it has come.
function orderedChapterRows(t: TitleCard): Chapter[] {
  const whole = store.byId[t.id]
  return whole ? orderedChaptersOf(whole.chapters, whole.chapterOrder) : []
}
function previewChapter(t: TitleCard): Chapter | undefined {
  // the expanded strip previews PAGES; an episode has no page tiles to show
  return orderedChapterRows(t).find((c) => c.dl && c.kind !== 'video' && c.pages > 0)
}
// A downloaded EPISODE has no page to show, but it is not nothing: the strip
// names it and plays it, on a poster the window cuts once (frames.ts) — and a
// tab behind another one cuts none for titles that are not its own.
const { whenShown } = useShown()
watch([() => props.titles, () => props.density], () => whenShown(postersNow), { immediate: true })
async function postersNow() {
  const page = props.titles
  ensurePostersFor(page)
  if (props.density !== 'expanded') return
  await loadTitles(page.map((t) => t.id))
  // the detailed row's strip wears its episodes' posters
  for (const t of page) {
    if (!previewChapter(t)) for (const c of previewEpisodes(t)) ensurePoster(t.id, c)
  }
}

function previewEpisodes(t: TitleCard): Chapter[] {
  return orderedChapterRows(t).filter((c) => c.dl && c.kind === 'video').slice(0, PREVIEW_PAGES)
}
function recent(t: TitleCard): Chapter[] {
  return orderedChapterRows(t).slice(0, 8)
}
function pageThumb(t: TitleCard, c: Chapter, index: number): string {
  // cap 1.5 crops webtoon-length pages to the tiles' 2:3 shape (previews only)
  return api.chapterPageSrc(t.id, c.id, index, c.v, 240, 1.5)
}
</script>

<template>
  <!-- GRID -->
  <div v-if="density === 'grid'" class="tiles grid">
    <div v-for="t in titles" :key="t.id" class="tile link" :class="{ on: picking.has(t.id) }" @click="click(t)"
         @mousedown.middle.prevent="!picking.on && openTitleBackground(t.id)">
      <CoverArt :covers="t.covers" :title="t.title">
        <span v-if="t.unread && !picking.on" class="badge solid nw">{{ t.unread }} new</span>
        <span v-if="picking.on" class="fbox media nw" :class="{ on: picking.has(t.id) }"><Icon v-if="picking.has(t.id)" name="check" :size="10" /></span>
        <button v-if="!picking.on" class="ne iconbtn media" :class="{ on: t.fav }" @click.stop="toggleFav(t)">
          <Icon name="star" :size="14" :fill="t.fav ? 'var(--fav)' : 'none'" />
        </button>
      </CoverArt>
      <div class="tt" :title="t.title">{{ t.title }}</div>
      <div class="tm">
        <Stars :value="t.rating" :size="12" interactive @set="setRating(t, $event)" />
        <span class="meta">{{ t.type }}</span>
      </div>
    </div>
  </div>

  <!-- DENSE -->
  <div v-else-if="density === 'dense'" class="tlist table flush" :class="{ sel: picking.on }">
    <div class="th">
      <span v-if="picking.on"></span>
      <span></span><span class="eyebrow">TITLE</span>
      <span class="eyebrow">AUTHOR</span>
      <span class="eyebrow">TYPE · STATUS</span>
      <span class="eyebrow num">CH</span>
      <span class="eyebrow num">PAGES</span>
      <span class="eyebrow num">MY RATING</span>
      <span class="eyebrow num">UNREAD</span><span></span>
    </div>
    <div v-for="t in titles" :key="t.id" class="tr link" :class="{ on: picking.has(t.id) }" @click="click(t)"
         @mousedown.middle.prevent="!picking.on && openTitleBackground(t.id)">
      <span v-if="picking.on" class="fbox" :class="{ on: picking.has(t.id) }"><Icon v-if="picking.has(t.id)" name="check" :size="10" /></span>
      <span class="cover thumb" :class="{ none: !t.cover }" :style="coverStyle(t.cover, 96)"></span>
      <span :title="t.title">{{ t.title }}</span>
      <span class="dpeople">
        <span v-if="t.authors.length" class="pline">
          <span class="eyebrow prole">BY</span>
          <a v-for="a in t.authors" :key="a" class="chip pchip" :title="`${a} — open the page`" @click.stop="clickPerson(t, a)" @mousedown.middle.prevent.stop="openValuePage('authors', a, true)"><Avatar :name="a" :size="20" /><span class="v">{{ a }}</span></a>
        </span>
        <span v-else style="color:var(--tx3)">—</span>
      </span>
      <span class="dts">
        <span class="eyebrow">{{ t.type }}</span>
        <span class="sdot" :style="{ background: statusColor(t.status) }"></span><span class="cap">{{ t.status }}</span>
      </span>
      <span class="mono num dnum" :style="{ color: t.chapterCount ? 'var(--tx2)' : 'var(--tx3)' }">{{ t.chapterCount || '—' }}</span>
      <span class="mono num dnum" :style="{ color: t.pageCount ? 'var(--tx2)' : 'var(--tx3)' }">{{ t.pageCount || '—' }}</span>
      <div class="drate"><Stars :value="t.rating" :size="13" interactive @set="setRating(t, $event)" /></div>
      <span class="mono num" :style="{ color: t.unread ? 'var(--accent)' : 'var(--tx3)' }">{{ unreadLabel(t) }}</span>
      <button class="iconbtn plain" :style="{ color: t.fav ? 'var(--fav)' : 'var(--tx3)' }" @click.stop="toggleFav(t)">
        <Icon name="star" :size="14" :fill="t.fav ? 'var(--fav)' : 'none'" />
      </button>
    </div>
  </div>

  <!-- EXPANDED -->
  <div v-else class="exp">
    <div v-for="t in titles" :key="t.id" class="card ecard" :class="{ selon: picking.has(t.id) }" @click="click(t)"
         @mousedown.middle.prevent="!picking.on && openTitleBackground(t.id)">
      <span v-if="picking.on" class="fbox rowsel" :class="{ on: picking.has(t.id) }"><Icon v-if="picking.has(t.id)" name="check" :size="10" /></span>
      <CoverArt class="ecover" :covers="t.covers" :title="t.title" :w="320" />
      <div class="emeta">
        <div class="etitlerow"><span class="etitle">{{ t.title }}</span><span v-if="t.type" class="badge accent">{{ t.type }}</span></div>
        <div class="estatus">
          <span class="sdot" :style="{ background: statusColor(t.status) }"></span><span class="cap">{{ t.status }}</span>
          <template v-if="t.authors.length">
            <span class="edot">·</span><span class="eyebrow prole">BY</span>
            <a v-for="a in t.authors" :key="a" class="chip pchip" :title="`${a} — open the page`" @click.stop="clickPerson(t, a)" @mousedown.middle.prevent.stop="openValuePage('authors', a, true)"><Avatar :name="a" :size="20" /><span class="v">{{ a }}</span></a>
          </template>
          <template v-if="t.year"><span class="edot">·</span><span style="color:var(--tx3)">{{ t.year }}</span></template>
        </div>
        <div class="egenres">
          <span v-for="g in t.genres" :key="g" class="chip" :title="g"><span class="v">{{ g }}</span></span>
          <span v-for="tg in t.tags.slice(0, 8)" :key="'t' + tg" class="chip dashed" :title="tg"><span class="v">{{ tg }}</span></span>
          <span v-if="t.tags.length > 8" class="chip">+{{ t.tags.length - 8 }}</span>
        </div>
        <div class="efoot">
          <button class="iconbtn plain" :style="{ color: t.fav ? 'var(--fav)' : 'var(--tx3)' }" @click.stop="toggleFav(t)">
            <Icon name="star" :size="14" :fill="t.fav ? 'var(--fav)' : 'none'" />
          </button>
          <Stars :value="t.rating" :size="15" interactive @set="setRating(t, $event)" />
          <span class="meta">{{ t.chapterCount }} ch<template v-if="t.pageCount"> · {{ t.pageCount }} pg</template></span>
          <span class="meta" :style="{ color: t.unread ? 'var(--accent)' : 'var(--tx3)' }">{{ unreadLabel(t) }}</span>
        </div>
      </div>
      <div class="estrip scroll">
        <template v-if="previewChapter(t)">
          <!-- a page tile opens the READER right at that page (.stop keeps
               the card's own click from also opening the title view) -->
          <div v-for="i in Math.min(previewChapter(t)!.pages, PREVIEW_PAGES)" :key="i" class="ptile link"
               :title="`Read ch. ${previewChapter(t)!.num} from page ${i}`"
               @click.stop="picking.on ? picking.toggle(t.id) : openReader(t.id, previewChapter(t)!.id, i - 1)">
            <img :src="pageThumb(t, previewChapter(t)!, i - 1)" loading="lazy" alt="" />
            <span class="badge media">{{ i }}</span>
          </div>
        </template>
        <template v-else-if="previewEpisodes(t).length">
          <div v-for="c in previewEpisodes(t)" :key="c.id" class="ptile link ep"
               :class="{ shot: c.poster }"
               :title="`Play ep. ${c.num}${c.lang ? ' · ' + c.lang : ''}`"
               @click.stop="picking.on ? picking.toggle(t.id) : openReader(t.id, c.id, 0)">
            <img v-if="c.poster" :src="api.chapterFramesSrc(t.id, c.id, 'poster', c.stills, 240)" loading="lazy" alt="" />
            <Icon v-else name="film" :size="20" />
            <div class="eplbl mono">{{ c.num || '—' }}</div>
            <div class="meta eplen">{{ mediaLabel(c) }}</div>
            <span v-if="c.read === 'unread'" class="pgnew"></span>
          </div>
        </template>
        <template v-else>
          <div v-for="c in recent(t)" :key="c.id" class="ptile"
               :title="`Chapter ${c.num}${c.lang ? ' · ' + c.lang : ''} · not downloaded`">
            <div class="pgempty mono">{{ c.num || '—' }}</div>
            <span v-if="c.read === 'unread'" class="pgnew"></span>
          </div>
        </template>
      </div>
    </div>
  </div>
</template>

<style scoped>
.sdot { width: 6px; height: 6px; border-radius: 50%; display: inline-block; }
.cap { text-transform: capitalize; }

/* grid */
.grid { --tile: var(--tile-m); padding: 20px 24px 24px; }

/* the dense list */
.tlist { padding: 12px 0 24px; --cols: 20px minmax(0, 1.4fr) minmax(0, 1fr) 118px 38px 56px 96px 64px 30px; }
.tlist.sel { --cols: 14px 20px minmax(0, 1.4fr) minmax(0, 1fr) 118px 38px 56px 96px 64px 30px; }
/* a cover the row's height allows, at the cover's 2:3 */
.thumb { width: 20px; }
.dts { display: flex; align-items: center; gap: 7px; font-size: var(--fs-small); color: var(--tx2); }
.dnum { font-size: var(--fs-small); }
.drate { display: flex; justify-content: flex-end; }

/* people: every name a proper CHIP (like the title page) — unmistakably
   clickable, opens the Authors tab focused on that person */
.dpeople { display: flex; flex-direction: column; gap: 4px; }
.pline { display: flex; align-items: center; gap: 6px; min-width: 0; overflow: hidden; }
.prole { flex: none; }
.pchip { min-width: 0; }
.edot { color: var(--tx3); }

.rowsel { align-self: center; }
.ecard.selon { outline: 2px solid var(--accent); outline-offset: 1px; }

/* expanded */
.exp { padding: 16px 24px 24px; display: flex; flex-direction: column; gap: 12px; }
.ecard { display: flex; gap: 20px; padding: 16px; cursor: pointer; align-items: stretch; }
.ecard:hover { border-color: color-mix(in srgb, var(--tx3) 35%, var(--line)); }
.ecover { width: 132px; align-self: flex-start; }
.emeta { flex: 0 1 300px; min-width: 180px; display: flex; flex-direction: column; }
.etitlerow { display: flex; align-items: center; gap: 9px; flex-wrap: wrap; }
.etitle { font: 600 var(--fs-title)/1.1 var(--sans); color: var(--tx); }
.estatus { margin-top: 6px; display: inline-flex; align-items: center; gap: 6px; font: 500 var(--fs-small)/1 var(--sans); color: var(--tx2); }
.egenres { margin-top: 11px; display: flex; flex-wrap: wrap; gap: 5px; }
.efoot { margin-top: auto; display: flex; align-items: center; gap: 12px; padding-top: 8px; }
/* the strip scrolls horizontally when its thumbnails overflow */
.estrip { flex: 1; min-width: 0; display: flex; gap: 10px; overflow-x: auto; padding-bottom: 4px; align-items: flex-start; }
.estrip .ptile { width: 130px; }
/* an episode: its number and length, on its poster when there is one */
.ptile.ep { flex-direction: column; gap: 5px; color: var(--tx3); }
.ptile.ep img { object-fit: cover; }
/* over a frame the label needs its own ground */
.ptile.ep.shot .eplbl, .ptile.ep.shot .eplen { position: relative; padding: 2px 6px; border-radius: var(--r-in); background: var(--shade); color: var(--on-media); }
.eplbl { font: 600 var(--fs-ui)/1 var(--mono); color: var(--tx); }
.pgempty { font: 600 var(--fs-title)/1 var(--mono); color: var(--tx3); opacity: .6; }
.pgnew { position: absolute; top: 5px; right: 5px; width: 7px; height: 7px; border-radius: 50%; background: var(--accent); box-shadow: 0 0 0 2px var(--shade); }
</style>
