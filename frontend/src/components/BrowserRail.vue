<script setup lang="ts">
// The browser's own part of the rail (design/sources.md): the sites, in the
// groups and the order the Sources page gives them, as plain bands, one label
// after another. A site opens its homepage, and its chevron unfolds what is
// kept under it: its folders, each opening into its links, then the links in
// none. No cap: the rail scrolls, and a site silently missing from the list is
// a site the owner thinks longbox never learned.
import { computed, reactive, watch } from 'vue'
import Icon from './Icon.vue'
import RailSection from './RailSection.vue'
import { newTab } from '../browser'
import { linksByFolder, readableUrl, type Source } from '../data'
import { isBoolMap, readLocal, writeLocal } from '../local'
import { folderLine, railOpen, siteLine } from '../sources'
import { sourceGroupNames, store } from '../store'

defineProps<{ domain: string }>() // the site of the page in front

const sections = computed(() => {
  // A FROZEN source is still a source — it keeps its recipe, its links and its
  // titles — it has just been finished with, so this is the one place it stops
  // appearing. Sources is where it is shown again.
  const by = (name: string) => store.sources.filter((x) => !x.frozen && (x.group || '') === name)
  const named = sourceGroupNames().map((g) => ({ label: g.toUpperCase(), rows: by(g) }))
    .filter((sec) => sec.rows.length)
  // A site you only saved a page of is a source with nothing taught about it
  // yet. It belongs in the rail — that is where its links are — but not mixed
  // in with the sites longbox can actually capture from, so it gets its own
  // band. With no groups yet, the other one is simply called SOURCES.
  const rest = by('')
  const taught = rest.filter((x) => x.hasRecipe)
  const untaught = rest.filter((x) => !x.hasRecipe)
  return [
    ...named,
    ...(taught.length ? [{ label: named.length ? 'NO GROUP' : 'SOURCES', rows: taught }] : []),
    ...(untaught.length ? [{ label: 'NO RECIPE', rows: untaught }] : []),
  ]
})

// Which groups are folded away. Remembered, because a rail is furniture: it
// should look tomorrow the way you left it today. Absent means OPEN, so a new
// group appears rather than hiding itself.
const groupFolded = reactive<Record<string, boolean>>(
  readLocal('lb.railGroups', isBoolMap, {} as Record<string, boolean>))
watch(groupFolded, () => writeLocal('lb.railGroups', { ...groupFolded }), { deep: true })
function setGroupOpen(label: string, open: boolean) {
  if (open) delete groupFolded[label]
  else groupFolded[label] = true
}

// The rail comes and goes with the browser, so what is unfolded is kept outside.
const open = (line: string) => !!railOpen[line]
function turn(line: string) {
  railOpen[line] = !railOpen[line]
}
const partsOf = (s: Source) => linksByFolder(s).filter((part) => part.links.length)
</script>

<template>
  <RailSection v-for="sec in sections" :key="sec.label" :label="sec.label" collapsible
               :hint="String(sec.rows.length)" :open="!groupFolded[sec.label]"
               @update:open="setGroupOpen(sec.label, $event)">
    <template v-for="src in sec.rows" :key="src.id">
      <button class="row dense site" :class="{ on: src.domain === domain }"
              :title="`${src.homepage}${src.hasRecipe ? ` · recipe v${src.recipeVer}` : ' · no recipe yet'}`"
              @click="newTab(src.homepage)">
        <span class="rdot" :style="{ background: src.hasRecipe ? 'var(--good)' : 'transparent' }"></span>
        <span class="main">{{ src.domain }}</span>
        <span class="meta">{{ src.titles }}</span>
        <span v-if="src.bookmarks.length" class="iconbtn inline" :title="open(siteLine(src.domain)) ? 'Hide its links' : 'Show its links'"
              @click.stop="turn(siteLine(src.domain))">
          <Icon name="chevron" :size="10" :style="{ transform: open(siteLine(src.domain)) ? '' : 'rotate(-90deg)' }" />
        </span>
      </button>
      <div v-if="open(siteLine(src.domain)) && src.bookmarks.length" class="list kept">
        <template v-for="part in partsOf(src)" :key="part.folder">
          <button v-if="part.folder" class="row dense folder" :class="{ open: open(folderLine(src.domain, part.folder)) }"
                  :title="part.folder" @click="turn(folderLine(src.domain, part.folder))">
            <Icon name="folder" :size="14" />
            <span class="main">{{ part.folder }}</span>
            <span class="iconbtn inline"><Icon name="chevron" :size="10"
              :style="{ transform: open(folderLine(src.domain, part.folder)) ? '' : 'rotate(-90deg)' }" /></span>
          </button>
          <div v-if="!part.folder || open(folderLine(src.domain, part.folder))" class="list" :class="{ kept: part.folder }">
            <button v-for="(b, i) in part.links" :key="`${b.url} ${i}`" class="row dense" :title="`${b.name} — ${readableUrl(b.url)}`"
                    @click="newTab(b.url)">
              <Icon name="star" :size="12" fill="currentColor" style="color:var(--fav)" />
              <span class="main">{{ b.name }}</span>
            </button>
          </div>
        </template>
      </div>
    </template>
  </RailSection>
</template>

<style scoped>
.rdot { width: 5px; height: 5px; border-radius: 50%; flex: none; }
.site > .main { font-weight: 600; }
/* what a site or a folder holds hangs from a line under it */
.kept { margin-left: 15px; padding-left: 2px; border-left: 1px solid var(--line); }
.kept .kept { margin-left: 14px; }
.kept .row { gap: var(--sp-3); padding: 0 var(--sp-2) 0 var(--sp-3); }
.folder > svg { color: var(--tx2); fill: var(--tx2); }
.folder:hover > svg, .folder.open > svg { color: var(--tx); fill: var(--tx); }
</style>
