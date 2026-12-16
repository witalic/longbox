<script setup lang="ts">
import {
  computed, defineComponent, h, onBeforeUnmount, onMounted, ref, watch,
  type Component, type PropType,
} from 'vue'
import Icon from './components/Icon.vue'
import ConfirmModal from './components/ConfirmModal.vue'
import MasterDialog from './components/MasterDialog.vue'
import Toast from './components/Toast.vue'
import RailSection from './components/RailSection.vue'
import { store, init, shownAxes, runningDownloads, unfinishedDownloads, vaultPass, passIcon, passPercent, pausedImports, mediaJobs, copies, previewPass, DRAFT } from './store'
import {
  activeAppTab, tabById, leaveDraft, goLibrary, goBrowse, isSection, copyLibraryTab, newLibraryTab, openSection, sections, showApp,
  showSources,
  goBack, goForward, type AppTab, type LibraryPlace, type Section,
} from './nav'
import { openBrowse } from './browser'
import { draftState } from './draft'
import { initSessions, restoreSession, sessionHistory } from './sessions'
import { draftTab, stripMode } from './striptabs'
import { liveRows, moving, openActivity } from './activity'
import { hueFor } from './data'
import TabList from './components/TabList.vue'
import TabStrip from './components/TabStrip.vue'
import ActivityQuick from './components/ActivityQuick.vue'
import CloseAsk from './components/CloseAsk.vue'
import UpdateAsk from './components/UpdateAsk.vue'
import UpdatePanel from './components/UpdatePanel.vue'
import { available, canCheck, noticed, updates, watchUpdates } from './updates'
import { watchLogins } from './logins'
import TabHost from './components/TabHost.vue'
import TitleView from './views/TitleView.vue'
import ReaderView from './views/ReaderView.vue'
import ValuePeek from './components/ValuePeek.vue'
import VaultLost from './components/VaultLost.vue'
import SourcesView from './views/SourcesView.vue'
import BrowserView from './views/BrowserView.vue'
import WatchHost from './components/WatchHost.vue'
import WatchRail from './components/WatchRail.vue'
import { newWatchTab, showWatch, watchBack, watchForward, watchSaid, watchState, type WatchTab } from './watch'

// The destinations. Browsing BY a field is not one of them: it is the library
// seen through an axis, and you enter it by picking that axis in the rail below
// — which is also where you leave it. A nav item for it duplicated the rail and
// read like a second browser.
const nav = [
  { key: 'watch', label: 'Watch', icon: 'watch' },
  { key: 'library', label: 'Library', icon: 'library' },
  { key: 'web', label: 'Web', icon: 'browser' },
  { key: 'sources', label: 'Sources', icon: 'sources' },
  { key: 'metadata', label: 'Metadata', icon: 'meta' },
  { key: 'import', label: 'Import', icon: 'import' },
  { key: 'activity', label: 'Activity', icon: 'activity' },
  { key: 'settings', label: 'Settings', icon: 'settings' },
] as const

// what the window shows — a section, or the app tab in front — lights its line
function navActive(key: string): boolean {
  if (key === 'watch') return store.view === 'watch'
  if (key === 'web') return store.view === 'browser'
  if (key === 'sources') return store.view === 'sources'
  if (isSection(store.view)) return key === store.view
  return key === 'library' && stripMode.value === 'app'
}
// Navigation is inert by design: the draft lives outside the views and survives
// moving around; no guard is needed here (discarding is what asks). A section
// is a screen of its own, as it was left.
function navClick(key: string) {
  if (key === 'watch') showWatch()
  else if (key === 'web') openBrowse()
  else if (key === 'sources') showSources()
  // From the web or Watch, Library is the way back: to the app tab that was left
  // there, whatever it holds (as Web returns to the page you were on). Within the
  // app it is the library itself.
  else if (key === 'library') { if (stripMode.value !== 'app') showApp(); else goLibrary() }
  else openSection(key as Section)
}

// Back / Forward for the tab in front: Alt+← / Alt+→ and the mouse's side
// buttons — an app tab's, or a Watch tab's (which has no buttons for them). In
// the web the page's own history answers them.
const walks = () => (stripMode.value === 'watch' ? [watchBack, watchForward]
  : stripMode.value === 'app' && !isSection(store.view) ? [goBack, goForward] : null)
function onHistoryKey(e: KeyboardEvent) {
  const walk = walks()
  if (!walk || !e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return
  if (e.code === 'ArrowLeft') {
    e.preventDefault()
    walk[0]()
  } else if (e.code === 'ArrowRight') {
    e.preventDefault()
    walk[1]()
  }
}
function onHistoryButton(e: MouseEvent) {
  const walk = walks()
  if (!walk || (e.button !== 3 && e.button !== 4)) return
  e.preventDefault()
  if (e.type !== 'mouseup') return
  walk[e.button === 3 ? 0 : 1]()
}
onMounted(() => {
  window.addEventListener('keydown', onHistoryKey)
  window.addEventListener('mousedown', onHistoryButton)
  window.addEventListener('mouseup', onHistoryButton)
})
onBeforeUnmount(() => {
  window.removeEventListener('keydown', onHistoryKey)
  window.removeEventListener('mousedown', onHistoryButton)
  window.removeEventListener('mouseup', onHistoryButton)
})

// The screens the KeepAlive holds — the sections' and every app tab's but a
// title's, which redraws from the vault's own copy each time (TitleView, ReaderView).
const hosted = computed(() => {
  if (isSection(store.view)) return sections[store.view]
  if (stripMode.value !== 'app') return null
  const tab = activeAppTab()
  return tab && tab.place.kind !== 'title' && tab.place.kind !== 'reader' ? tab : null
})
// KeepAlive keeps a screen by its component's NAME, so each tab gets a name of
// its own: a closed tab's screen goes with it (`include`), and an open tab's is
// never put away for room — unsaved work in it included.
const hosts = new Map<string, Component>()
function hostOf(id: string): Component {
  let host = hosts.get(id)
  if (!host) {
    host = defineComponent({
      name: `tab-${id}`,
      props: { tab: { type: Object as PropType<AppTab>, required: true } },
      setup: (props) => () => h(TabHost, { tab: props.tab }),
    })
    hosts.set(id, host)
  }
  return host
}
// Watch's tabs are kept the same way, each by a host of its own
const watchHosts = new Map<string, Component>()
function watchHostOf(id: string): Component {
  let host = watchHosts.get(id)
  if (!host) {
    host = defineComponent({
      name: `tab-${id}`,
      props: { tab: { type: Object as PropType<WatchTab>, required: true } },
      setup: (props) => () => h(WatchHost, { tab: props.tab }),
    })
    watchHosts.set(id, host)
  }
  return host
}
const watching = computed(() => (store.view === 'watch' ? watchState.tabs.find((t) => t.id === watchState.activeId) ?? null : null))
watch(() => watchState.tabs.map((t) => t.id), (open) => {
  for (const id of watchHosts.keys()) if (!open.includes(id)) watchHosts.delete(id)
})
const keptIds = computed(() => [...Object.values(sections), ...store.tabs, ...watchState.tabs].map((t) => t.id))
const keptHosts = computed(() => keptIds.value.map((id) => `tab-${id}`))
watch(keptIds, (open) => {
  for (const id of hosts.keys()) if (!open.includes(id)) hosts.delete(id)
})

// What the app is doing — the library job and the transfers — in the footer: a
// quick look over the page in front, and from it the way into Activity.
const quick = ref(false)
const updOpen = ref(false) // the panel of a release that is out
const unfinished = computed(() => unfinishedDownloads())
const runningCount = computed(() => runningDownloads().length)
const mediaRunning = computed(() => mediaJobs.some((j) => j.state === 'running')
  || copies.jobs.some((j) => j.state === 'running'))
const previewing = computed(() => previewPass.running && previewPass.total > 0)
const previewPercent = computed(() => Math.floor((previewPass.done / previewPass.total) * 100))
const RING = 2 * Math.PI * 8.5 // the progress ring's circumference
const activityTitle = computed(() => [
  vaultPass.running ? `${vaultPass.op} — ${passPercent()}%` : '',
  runningCount.value ? `${runningCount.value} downloading` : unfinished.value.length ? 'unfinished downloads' : '',
  mediaJobs.length ? `${mediaJobs.length} being added to titles` : '',
  copies.jobs.length ? `${copies.jobs.length} playable cop${copies.jobs.length === 1 ? 'y' : 'ies'} to make` : '',
  pausedImports.value.length ? `${pausedImports.value.length} import${pausedImports.value.length === 1 ? '' : 's'} paused` : '',
  previewing.value ? `previews — ${previewPercent.value}%${previewPass.paused ? ', paused' : ''}` : '',
  store.loose ? `${store.loose} in the library's downloads` : '',
].filter(Boolean).join(' · '))

// ---- the shelves: the `type` facet, the one field a title physically lives on
// The shelf narrows the library AND the browse groups (they are the same
// selection), so it has to be visible in both — a filter you cannot see from the
// screen it is filtering is just a broken screen.
const SHELF_VIEWS = ['library', 'title', 'reader', 'authors', 'page']
const shelfViews = computed(() => SHELF_VIEWS.includes(store.view))
const narrowsHere = computed(() => store.view === 'library' || store.view === 'authors')
const shelfPicked = computed(() => store.library.shelf)
const focusedAxis = computed(() => (tabById(store.libFocus)?.place as LibraryPlace | undefined)?.axis ?? '')
const shelves = computed(() => (store.globalFacets.type ?? []).map((g) => ({
  v: g.v, n: g.n, on: shelfPicked.value === g.v,
})))
function pickShelf(v: string) {
  // Where the shelf is visibly at work (library, browse) a second click on the
  // open one CLEARS it, and you stay where you are. From a title or the reader
  // the same click is navigation — "take me to this shelf" — so it never clears
  // and it goes to the library.
  store.library.shelf = !v || (narrowsHere.value && shelfPicked.value === v) ? '' : v
  if (!narrowsHere.value) goLibrary()
}

const axisFields = computed(() => shownAxes())

// A new title saved or discarded anywhere (the capture dock too) leaves the
// draft's place empty: back to the tab it was started from.
watch(draftTab, (name) => { if (!name && store.activeTab === DRAFT) leaveDraft() })

// A notice pops up and goes by itself: no click is asked to be rid of it. A
// newer one starts the wait over, and the pointer on it holds it while there.
let noticeTimer: number | undefined
function noticeGoes(ms: number) {
  window.clearTimeout(noticeTimer)
  noticeTimer = window.setTimeout(() => { store.notice = null }, ms)
}
const noticeHeld = () => window.clearTimeout(noticeTimer)
watch(() => store.notice, (said) => {
  window.clearTimeout(noticeTimer)
  if (said) noticeGoes(5000)
})

const draftOpen = computed(() => !!draftState.cur)

function toggleTheme() {
  store.theme = store.theme === 'light' ? 'dark' : 'light'
}

void init().then(watchUpdates)
void watchLogins().catch(() => { /* the logins stay as the shell last said */ })
initSessions()
// the app came back into a vault that had dropped: the tabs it had are put back
// (the last run's session is the newest in the history now)
if (new URLSearchParams(window.location.search).has('restore') && sessionHistory.length) restoreSession(0)
</script>

<template>
  <div class="app">
    <!-- chrome 2b (design handoff): ONE full-width titlebar — brand (no box),
         tabs, then the right cluster ⌄ | – ▢ ✕; the sidebar starts BELOW it -->
    <div class="tabbar">
      <div class="brand">
        <svg class="logo" viewBox="0 0 72 72" aria-hidden="true"><defs><linearGradient id="lbgrad" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#8194f4"/><stop offset="1" stop-color="#3e4eb2"/></linearGradient></defs><rect width="72" height="72" rx="17" fill="url(#lbgrad)"/><path d="M27 19h9v25h13v9H27z" fill="#fff"/></svg>
        <span class="name">{{ store.appMeta.name || 'longbox' }}</span>
      </div>
      <TabStrip />
      <TabList />
      <span class="wdiv"></span>
    </div>

    <div class="approw">
    <aside class="side">
      <nav class="nav">
        <button v-for="n in nav" :key="n.key" class="navitem" :class="{ on: navActive(n.key) }"
                :title="n.key === 'library' ? 'The library — middle-click for a new library tab'
                  : n.key === 'watch' ? 'Watch — middle-click for a new Watch tab' : n.label"
                @click="navClick(n.key)"
                @mousedown.middle.prevent="n.key === 'library' ? newLibraryTab({}, true) : n.key === 'watch' && newWatchTab(true)">
          <Icon :name="n.icon" :size="16" />{{ n.label }}
          <span v-if="n.key === 'web' && draftOpen" class="draftdot" title="A draft is open"></span>
          <span v-if="n.key === 'activity' && moving(liveRows)" class="meta hot">{{ moving(liveRows) }}</span>
        </button>
      </nav>
      <!-- Contextual rail: whichever view is on screen teleports its own
           section here (shelves, sources, groups). Empty is a valid state. -->
      <div id="siderail" class="siderail scroll">
        <WatchRail v-if="store.view === 'watch'" />
        <!-- Shelves are navigation over GLOBAL state, so they stay put while you
             open a title or read one; the per-view sections teleport in below.
             A middle-click acts on the press: in a rail that scrolls, the press
             starts the browser's autoscroll and the click never comes. -->
        <RailSection v-if="shelfViews" label="SHELVES">
          <button class="row dense" :class="{ on: !shelfPicked }" title="All types — middle-click for a new tab"
                  @click="pickShelf('')" @mousedown.middle.prevent="copyLibraryTab({ shelf: '' })">
            <span class="sdot" style="background: transparent"></span>
            <span class="main cap">All types</span>
            <span class="meta">{{ store.total }}</span>
          </button>
          <button v-for="sh in shelves" :key="sh.v" class="row dense" :class="{ on: sh.on }"
                  :title="`${sh.v} — middle-click for a new tab`"
                  @click="pickShelf(sh.v)" @mousedown.middle.prevent="copyLibraryTab({ shelf: sh.v })">
            <span class="sdot" :style="{ background: hueFor(sh.v) }"></span>
            <span class="main cap">{{ sh.v }}</span>
            <span class="meta">{{ sh.n }}</span>
          </button>
        </RailSection>
        <!-- the same axes the browse view groups by, as navigation into it -->
        <RailSection v-if="shelfViews" label="BROWSE BY">
          <button v-for="f in axisFields" :key="f.id" class="row dense"
                  :class="{ on: store.view === 'authors' && focusedAxis === f.id }"
                  :title="`${store.view === 'authors' && focusedAxis === f.id
                    ? 'Back to the library' : `Browse by ${f.label.toLowerCase()}`} — middle-click for a new tab`"
                  @click="goBrowse(f.id)" @mousedown.middle.prevent="copyLibraryTab({ axis: f.id })">
            <span class="main">{{ f.label }}</span>
          </button>
        </RailSection>
      </div>

      <div class="lfoot">
        <span class="dot" :style="{ background: 'var(--good)' }"></span>
        <span class="hint lib">Local library</span>
        <div style="flex:1"></div>
        <!-- what the app is doing right now, and the way into all of it: a library
             job draws how far it is around its own icon, the transfers their count -->
        <button v-if="vaultPass.running || unfinished.length || mediaJobs.length || copies.jobs.length || pausedImports.length || previewing || store.loose"
                class="actbtn iconbtn small plain" :class="{ hot: vaultPass.running || !!runningCount || mediaRunning || (previewing && !previewPass.paused) }" :title="activityTitle" @click="quick = !quick">
          <template v-if="vaultPass.running">
            <span class="ring"><svg class="rs" viewBox="0 0 20 20"><circle cx="10" cy="10" r="8.5" class="track" />
              <circle cx="10" cy="10" r="8.5" class="arc" :style="{ strokeDasharray: RING, strokeDashoffset: RING * (1 - passPercent() / 100) }" /></svg>
              <Icon :name="passIcon(vaultPass.key)" :size="10" /></span>
            <span class="meta actnum">{{ passPercent() }}%<template v-if="unfinished.length"> · {{ unfinished.length }}</template></span>
          </template>
          <template v-else-if="unfinished.length">
            <Icon name="download" :size="12" />
            <span class="meta actnum">{{ unfinished.length }}</span>
          </template>
          <template v-else-if="mediaJobs.length">
            <Icon name="plus" :size="12" />
            <span class="meta actnum">{{ mediaJobs.length }}</span>
          </template>
          <template v-else-if="copies.jobs.length">
            <Icon name="film" :size="12" />
            <span class="meta actnum">{{ copies.jobs.length }}</span>
          </template>
          <template v-else-if="pausedImports.length">
            <Icon name="import" :size="12" />
            <span class="meta actnum">{{ pausedImports.length }}</span>
          </template>
          <template v-else-if="previewing">
            <Icon :name="passIcon('previews')" :size="12" />
            <span class="meta actnum">{{ previewPercent }}%</span>
          </template>
          <!-- nothing moving: the files waiting in the library's downloads -->
          <template v-else>
            <Icon name="folder" :size="12" />
            <span class="meta actnum">{{ store.loose }}</span>
          </template>
        </button>
        <!-- a release is out (design/update-check.md): one quiet arrow, the warning
             colour only when it fixes security issues -->
        <button v-if="noticed && available" class="updbtn iconbtn small plain" :class="{ sec: available.security, on: updOpen }"
                :title="`${available.latest} is out${available.security ? ' — it fixes security issues' : ''}`"
                @click="updOpen = !updOpen">
          <Icon name="update" :size="12" />
        </button>
        <button class="iconbtn small plain" title="Toggle theme" @click="toggleTheme">
          <Icon name="moon" :size="12" />
        </button>
      </div>
    </aside>
    <UpdatePanel v-if="updOpen && noticed" @close="updOpen = false" />
    <UpdateAsk v-if="canCheck && updates.check === null" />

    <ActivityQuick v-if="quick" @close="quick = false" />

    <!-- main -->
    <main class="appmain">
      <div class="viewport scroll">
        <!-- every app tab but a title keeps its screen while it is open -->
        <KeepAlive :include="keptHosts">
          <component :is="hostOf(hosted.id)" v-if="hosted" :key="hosted.id" :tab="hosted" />
          <component :is="watchHostOf(watching.id)" v-else-if="watching" :key="watching.id" :tab="watching" />
        </KeepAlive>
        <TitleView v-if="store.view === 'title'" />
        <ReaderView v-else-if="store.view === 'reader'" class="reader-host" />
        <SourcesView v-else-if="store.view === 'sources'" />
        <!-- kept mounted so the embedded browser (pages + history) survives leaving Browse -->
        <BrowserView v-show="store.view === 'browser'" class="browser-host" />
      </div>
    </main>
    </div>
    <!-- Every passing answer, one stack; a view's own (LibraryView's Undo) is
         teleported in. Failures used to be written to store.error and never
         shown: a refused upload, a failed reorder or delete simply did nothing. -->
    <div id="toasts" class="toasts">
      <Toast v-if="store.error" tone="danger" class="failed" @click="store.error = null">{{ store.error }}</Toast>
      <Transition name="pass">
        <Toast v-if="store.view === 'watch' && watchSaid" passing tone="good">{{ watchSaid }}</Toast>
      </Transition>
      <Transition name="pass">
        <Toast v-if="store.notice" passing :tone="store.notice.going ? undefined : 'good'" :icon="store.notice.going ? 'download' : undefined"
               @mouseenter="noticeHeld" @mouseleave="noticeGoes(2000)">{{ store.notice.text }}
          <template #action><button class="lnk" @click="openActivity(store.notice.at); store.notice = null">Show</button></template>
        </Toast>
      </Transition>
    </div>
    <CloseAsk />
    <!-- after every panel a question is asked from: on one layer, the later is drawn on top -->
    <ConfirmModal />
    <MasterDialog />
    <ValuePeek />
    <VaultLost />
  </div>
</template>

<style scoped>
.app { height: 100vh; display: flex; flex-direction: column; overflow: hidden; }
.approw { flex: 1; min-height: 0; display: flex; }
.side { width: 220px; height: 100%; flex: none; background: var(--bg2); border-right: 1px solid var(--line); display: flex; flex-direction: column; --edge: var(--sp-5); }
/* the brand lives IN the titlebar — no box, no borders (chrome 2b) */
.brand { display: flex; align-items: center; gap: 9px; padding-right: 18px; flex: none; }
.brand .logo { width: 24px; height: 24px; flex: none; }
.brand .name { font: 700 var(--fs-body)/1 var(--sans); letter-spacing: -.2px; color: var(--tx); }
.nav { padding: 12px 10px 6px; display: flex; flex-direction: column; gap: 2px; flex: none; }
/* the rail scrolls; the foot below it stays put however long the list gets */
.siderail { flex: 1; min-height: 0; overflow-y: auto; }
.sdot { width: 5px; height: 5px; border-radius: 50%; flex: none; }
.cap { text-transform: capitalize; }
.draftdot { margin-left: auto; width: 7px; height: 7px; border-radius: 50%; background: var(--warn); }
.lfoot .dot { width: 8px; height: 8px; border-radius: 50%; flex: none; }
.lfoot .lib { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; line-height: 1.3; }
/* the count beside the icon widens it; the part has no variant that carries a count */
.actbtn { width: auto; padding: 0 var(--sp-1); gap: var(--sp-1); white-space: nowrap; }
.actbtn.hot { color: var(--accent); }
.actnum { color: inherit; }
.ring { position: relative; width: 20px; height: 20px; flex: none; display: inline-flex; align-items: center; justify-content: center; }
.ring .rs { position: absolute; inset: 0; transform: rotate(-90deg); }
.ring circle { fill: none; stroke-width: 2; }
.ring .track { stroke: var(--line); }
.ring .arc { stroke: var(--accent); stroke-linecap: round; transition: stroke-dashoffset .3s ease; }
.updbtn { color: var(--accent); }
.updbtn.sec { color: var(--warn); }

.appmain { flex: 1; min-width: 0; display: flex; flex-direction: column; background: var(--bg); }

/* the single, browser-style tab strip */
.tabbar { height: var(--h-chrome); flex: none; background: var(--bg2); border-bottom: 1px solid var(--line); display: flex; align-items: center; padding-left: 14px; }
.wdiv { width: 1px; height: 22px; margin: 0 4px; background: var(--line); flex: none; }
.viewport { flex: 1; min-height: 0; }
/* bottom-centred, over a dialog; the failure keeps the bottom place and the
   rest stack above it. The gaps beside and between them take no clicks. */
.toasts { position: fixed; left: 50%; bottom: var(--sp-6); transform: translateX(-50%); z-index: var(--z-toast);
  display: flex; flex-direction: column-reverse; align-items: center; gap: var(--sp-3); pointer-events: none; }
.toasts :deep(.toast) { pointer-events: auto; }
/* a failure goes with a click anywhere on it */
.failed { cursor: pointer; }
/* frameless drag regions live in styles.css (GLOBAL — a scoped :global()
   variant once compiled into a rule that made the whole window a drag region
   and killed every click) */
.browser-host { height: 100%; }
.reader-host { height: 100%; }
</style>
