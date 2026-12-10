<script setup lang="ts">
// Activity › Unfiled: the files of the library's downloads folder — what came
// with no entry armed, until it is imported or deleted (design/subtitles.md).
import Icon from './Icon.vue'
import EmptyState from './EmptyState.vue'
import { importFolder, loadLoose, loose } from '../activity'
import { api } from '../api'
import { newTab } from '../browser'
import { askConfirm } from '../confirm'
import { bytes, hostOf, whenAt, type LooseFile } from '../data'
import { store } from '../store'

const canOpen = !!window.longbox?.openFolder
const ext = (name: string) => (name.includes('.') ? name.split('.').pop()! : 'file').slice(0, 4)
const from = (f: LooseFile) => hostOf(f.pageUrl || f.fileUrl)
const failed = (e: unknown) => { store.error = e instanceof Error ? e.message : String(e) }

async function show(name?: string) {
  try {
    const { path } = await api.looseFolder()
    if (!(await window.longbox?.openFolder(path, name))) store.error = `Could not open ${path}`
  } catch (e) { failed(e) }
}
async function bringIn() {
  try { importFolder((await api.looseFolder()).path) } catch (e) { failed(e) }
}
async function drop(f: LooseFile) {
  if (!(await askConfirm({ title: 'Delete the file', danger: true, okLabel: 'Delete', message: `Delete ${f.name} from the library's downloads?` }))) return
  try { await api.deleteLooseFile(f.name) } catch (e) { failed(e) }
  await loadLoose()
}
</script>

<template>
  <EmptyState v-if="!loose.length" inset title="Nothing waiting">A file downloaded with no entry armed lands here, until you add it to a title or delete it.</EmptyState>
  <section v-else class="part">
    <div class="sechead"><span class="eyebrow">FILES WITH NO TITLE YET</span><span class="meta">{{ loose.length }}</span>
      <span class="right">
        <button class="btn small" @click="bringIn"><Icon name="import" :size="12" />Import them…</button>
        <button v-if="canOpen" class="btn ghost small" @click="show()"><Icon name="folder" :size="12" />Open the folder</button>
      </span></div>
    <div class="table files">
      <div class="th"><span></span><span></span><span class="eyebrow c-from">FROM</span><span class="eyebrow num">SIZE</span><span class="eyebrow num">ARRIVED</span><span></span></div>
      <div v-for="f in loose" :key="f.name" class="tr">
        <div class="kind"><span class="badge">{{ ext(f.name) }}</span></div>
        <span :title="f.name">{{ f.name }}</span>
        <span class="c-from"><button v-if="f.pageUrl" class="lnk plain" :title="`Open the page it came from — ${f.pageUrl}`" @click="newTab(f.pageUrl)">{{ from(f) }}</button>
          <template v-else>{{ from(f) }}</template></span>
        <span class="fig num">{{ bytes(f.size) }}</span>
        <span class="fig num dim">{{ whenAt(f.at) }}</span>
        <div class="acts">
          <button v-if="canOpen" class="iconbtn small plain" title="Show it in its folder" @click="show(f.name)"><Icon name="folder" :size="14" /></button>
          <button class="iconbtn small plain danger" title="Delete the file" @click="drop(f)"><Icon name="trash" :size="14" /></button>
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.files { --cols: 44px minmax(0, 1fr) 150px 84px 110px 62px; }
.kind { display: flex; justify-content: center; }
@container view (max-width: 980px) {
  .files { --cols: 44px minmax(0, 1fr) 84px 110px 62px; }
  .c-from { display: none; }
}
</style>
