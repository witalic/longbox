<script setup lang="ts">
// The reader's OTHER surface. A title can hold both kinds at once — episodes
// plus a bonus image set — so the choice is made per chapter, not per title,
// and this component owns only playback: the shell around it (chapter list,
// navigation, progress marks) is the reader's, exactly as for pages.
//
// Position is the video answer to "which page was I on": written through on a
// slow tick and on pause, restored on open. Duration is what only a player can
// measure without an ffprobe the app does not ship — reported once.
//
// Nothing is streamed until playback is ASKED for. Until then the surface is
// the contact sheet cut from the episode (frames.ts): an episode should look
// like something before it plays, and a black rectangle with a scrub bar tells
// nobody what is in the file. Each cell of the sheet is the spot it was cut
// from, so clicking one starts there.
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import Icon from './Icon.vue'
import { api } from '../api'
import { matches } from '../keys'
import { READ_ORDER, copies, copyJobFor, markForward, markSeen, requestCopy, retryCopy, setPosition }
  from '../store'
import { SHEET_CELLS, SHEET_COLS, SHEET_GRID, SHEET_ROWS, cellFraction, ensureSheet, isCutting }
  from '../frames'
import { UNSUPPORTED_HINT, copyNote, formatDuration, stutterNote, unsupportedTitle, watchedAt, type Chapter,
  type ReadState, type Title } from '../data'

const props = withDefaults(
  defineProps<{ title: Title; chapter: Chapter; autoplay?: boolean }>(),
  { autoplay: false })
// played to its end — what Watch's Autoplay goes on from
const emit = defineEmits<{ ended: [] }>()

const el = ref<HTMLVideoElement | null>(null)
// Why the window gave up on an episode the vault calls playable: it refused
// the file outright, or it opened it and decodes no picture — a codec variant
// this machine's graphics cannot take, which would otherwise play its sound over
// a black screen with nothing said. Either way it asks for a playable copy.
const failed = ref<'' | 'open' | 'picture'>('')
// the playable copy on its way for this episode (design/playable-copies.md)
const copyJob = computed(() => copyJobFor(props.title.id, props.chapter.id))
// The player is MOUNTED only once playback is asked for — an unmounted one
// fetches nothing, which is the whole point of showing the sheet first.
const armed = ref(props.autoplay)
// a cell was clicked: start THERE, not at the resume point
const startAt = ref<number | null>(null)
// A stall has to be VISIBLE. Without this the two ways playback can fail —
// bytes not arriving, or frames not decoding in time — look identical, and
// the player just seems broken.
const stalled = ref(false)

// Whether this machine keeps up is MEASURED on this playback, never predicted:
// Chromium's own forecast ("smooth") is a memory of earlier playbacks, wrong both
// ways, and a warning shown before anything stutters is one nobody can trust. So
// it says so only once frames are actually being dropped — judged over a stretch
// of steady playback, as a pause, a seek or a stall says nothing about decoding.
const DROP_WINDOW_SECONDS = 5
const DROP_SHARE = 0.1 // a tenth of the frames gone is stutter anyone can see
const dropping = ref(false)
let dropBase: { at: number; total: number; dropped: number } | null = null
function restartDropWindow() { dropBase = null }
function sampleDrops() {
  const v = el.value
  if (!v || v.paused || v.seeking || stalled.value) { dropBase = null; return }
  const q = v.getVideoPlaybackQuality()
  if (!dropBase) { dropBase = { at: v.currentTime, total: q.totalVideoFrames, dropped: q.droppedVideoFrames }; return }
  if (v.currentTime - dropBase.at < DROP_WINDOW_SECONDS) return
  // time moved on and not one frame was drawn: a picture track the window kept
  // and cannot decode — the same black screen as one it dropped on opening
  if (!q.totalVideoFrames && props.chapter.codec) {
    noPicture()
    return
  }
  const total = q.totalVideoFrames - dropBase.total
  if (total > 0) dropping.value = (q.droppedVideoFrames - dropBase.dropped) / total > DROP_SHARE
  dropBase = { at: v.currentTime, total: q.totalVideoFrames, dropped: q.droppedVideoFrames }
}
let dropTimer: ReturnType<typeof setInterval> | undefined

// A file the window plays and drops frames of can have its picture made anew
// (design/playable-copies.md); a copy of an episode it plays is only ever that.
const smoothing = computed(() => (props.chapter.playable ? copyJob.value : undefined))
const canSmooth = computed(() => dropping.value && copies.available && !props.chapter.copyEncoded && !smoothing.value)
const caveat = computed(() => {
  const c = props.chapter
  if (c.kind !== 'video') return ''
  if (dropping.value || smoothing.value) {
    const v = el.value
    const what = [c.codec.toUpperCase(), v?.videoWidth ? `${v.videoWidth}×${v.videoHeight}` : ''].filter(Boolean).join(' ')
    return stutterNote(c, what, smoothing.value, copies.available)
  }
  if (c.faststart === false) {
    return 'This file keeps its index at the end, so the player fetches the tail before the '
      + 'first frame — that is the slow start. Seeking far can also take a moment: the '
      + 'decoder has to replay from the previous keyframe.'
  }
  return ''
})
const src = computed(() => api.chapterVideoSrc(props.title.id, props.chapter.id, props.chapter.v))

const hasSheet = computed(() => props.chapter.sheet === SHEET_GRID)
const sheetSrc = computed(() => (hasSheet.value
  ? api.chapterFramesSrc(props.title.id, props.chapter.id, 'sheet', props.chapter.stills) : ''))
const posterSrc = computed(() => (!hasSheet.value && props.chapter.poster
  ? api.chapterFramesSrc(props.title.id, props.chapter.id, 'poster', props.chapter.stills, 640) : ''))
const cellTimes = computed(() =>
  Array.from({ length: SHEET_CELLS }, (_, i) => props.chapter.duration * cellFraction(i)))
const gridStyle = {
  gridTemplateColumns: `repeat(${SHEET_COLS}, 1fr)`,
  gridTemplateRows: `repeat(${SHEET_ROWS}, 1fr)`,
}
// Each tile shows ITS OWN frame out of the one stored sheet — the sheet is a
// sprite, and a tile is one window onto it. That is what keeps a timestamp on
// the frame it names whatever shape the pane happens to be: the tiles ARE the
// picture, so there is nothing to line up and no letterbox to leave behind.
function cellStyle(i: number) {
  const col = i % SHEET_COLS
  const row = Math.floor(i / SHEET_COLS)
  return {
    backgroundImage: `url("${sheetSrc.value}")`,
    backgroundSize: `${SHEET_COLS * 100}% ${SHEET_ROWS * 100}%`,
    backgroundPosition: `${(col / (SHEET_COLS - 1)) * 100}% ${(row / (SHEET_ROWS - 1)) * 100}%`,
  }
}

function play(at?: number) {
  startAt.value = at ?? null
  armed.value = true
}

// An episode the window cannot open (avi, ts, an mkv of HEVC…) is stored and
// listed like any other — it simply has no surface here.
const playable = computed(() => props.chapter.playable !== false && !failed.value)
// where it was left, unless that was as far as counts as watched
const resumable = computed(() => props.chapter.position > 1
  && props.chapter.position < watchedAt(props.chapter.duration))

// Every write rewrites the title document on the very disk the episode is
// streaming from, so playback saves rarely and NEVER on a seek — the moments
// that matter (pause, end, leaving the surface) force one instead.
const SAVE_EVERY_SECONDS = 30
let lastSaved = 0
// The last position this surface SAW. Leaving the page takes the <video> with
// it — by the time the component is told it is going, the element (and its
// currentTime) can already be gone, and asking it then read 0 and stored
// nothing. So the number is kept here, where nothing can remove it.
let lastSeen = 0
function remember(seconds: number, force = false) {
  // ZERO is never a resume point. Tearing the element down resets it and fires
  // a last `pause` at 0 — writing that (forced, as a pause is) is exactly how
  // leaving the page erased the place you had got to.
  if (!Number.isFinite(seconds) || seconds <= 0) return
  lastSeen = seconds
  if (!force && Math.abs(seconds - lastSaved) < SAVE_EVERY_SECONDS) return
  lastSaved = seconds
  void setPosition(props.title, props.chapter.id, seconds)
}

// The episode's length: the player's when it knows one (a webm without the
// header says Infinity), else the one learned on an earlier play.
function lengthOf(): number {
  const d = el.value?.duration
  return d && Number.isFinite(d) ? d : props.chapter.duration
}

// What the episode counts as is set by playing it, wherever it plays — the
// reader or the title page: begun once it plays, watched once playing reaches
// its last minute (a jump there is not watching it). Each mark is asked for
// once an episode, so a write that fails is not sent four times a second, and
// one the human takes back is not put back by the next tick.
let asked: ReadState = 'unread'
// …and it is opened, for the history, once it plays
let seenFor = ''
function ask(state: ReadState): Promise<void> {
  if (READ_ORDER[state] <= READ_ORDER[asked]) return Promise.resolve()
  asked = state
  return markForward(props.title, props.chapter.id, state)
}
function onTime() {
  const v = el.value
  if (!v) return
  remember(v.currentTime)
  if (v.paused || v.seeking || !(v.currentTime > 0)) return
  if (seenFor !== props.chapter.id) {
    seenFor = props.chapter.id
    void markSeen(props.title, seenFor)
  }
  void ask(v.currentTime >= watchedAt(lengthOf()) ? 'read' : 'reading')
}

// Watched to the end: the resume point is dropped ON PURPOSE, which is the one
// zero that means something and the only one written. The mark goes first: its
// answer is the whole title, which would put the old resume point back.
async function finished() {
  lastSeen = 0
  lastSaved = 0
  await ask('read')
  void setPosition(props.title, props.chapter.id, 0)
  emit('ended')
}

// Sound over black, said instead — and the copy that plays asked for.
function noPicture() {
  failed.value = 'picture'
  void requestCopy(props.title.id, props.chapter.id)
}

function onError() {
  failed.value = 'open'
  // a file the vault said would play and the window refuses: the copy is the way out
  if (props.chapter.playable && !props.chapter.playableCopy) void requestCopy(props.title.id, props.chapter.id)
}

function onLoaded() {
  const v = el.value
  if (!v) return
  if (!v.videoWidth && props.chapter.codec) {
    noPicture()
    return
  }
  // a clicked cell wins over the resume point; otherwise carry on where the
  // human stopped, unless they got as far as counts as watched
  const at = startAt.value ?? props.chapter.position
  if (at > 0 && (startAt.value !== null || at < watchedAt(lengthOf()))) v.currentTime = at
  startAt.value = null
  if (!props.autoplay) void v.play().catch(() => { /* the sheet stays up */ })
  if (v.duration && Math.abs(v.duration - props.chapter.duration) > 0.5) {
    void api.setVideoMeta(props.title.id, props.chapter.id, v.duration)
  }
}

// switching episodes inside the reader keeps this component mounted: the one
// being left has to record where it got to before its player is repointed
// (an episode played to its end has had its place dropped already, on purpose)
const leftAt = () => (el.value?.ended ? 0 : el.value?.currentTime || lastSeen)
watch(() => props.chapter.id, (_next, previous) => {
  const at = leftAt()
  if (previous && at > 0) void setPosition(props.title, previous, at)
  lastSeen = 0
  failed.value = ''
  stalled.value = false
  dropping.value = false
  dropBase = null
  armed.value = props.autoplay
  startAt.value = null
  lastSaved = 0
  asked = 'unread'
})
// new bytes behind the same entry — its playable copy landed, or the file was
// replaced: whatever the window made of the last one says nothing about these.
// A copy that lands while the episode plays carries on from the same moment.
watch(() => props.chapter.v, () => {
  failed.value = ''
  dropping.value = false
  dropBase = null
  if (el.value?.currentTime) startAt.value = el.value.currentTime
})

// The sheet is cut on first sight of an episode and kept in the vault, so this
// asks once per chapter and never again. A surface that autoplays never needs
// one: it is already showing frames.
watch(() => [props.chapter.id, props.chapter.sheet, props.chapter.v, props.chapter.playable], () => {
  if (!props.autoplay && playable.value) ensureSheet(props.title, props.chapter)
}, { immediate: true })

// Arrows scrub the episode. A player is the one surface where the page-turn
// keys have nothing to turn, so wherever this component is running — the reader
// or the title page — they belong to it, and only while something is playing.
const SEEK_STEP = 5
const SEEK_COALESCE = 150 // ms — the fastest a seek is worth repeating

// A held arrow must not become a burst of seeks: every seek abandons the range
// request in flight and opens another, and the decoder replays from the previous
// keyframe each time. So presses are RATE-LIMITED, not debounced — the first one
// moves at once and everything pressed inside the window is added up and applied
// when the window closes, which then opens another while keys keep coming.
//
// (Debouncing it, as this first did, means a held key never moves at all: key
// repeat fires every ~30ms and each press pushed the deadline further away.)
let queued = 0
let window_: ReturnType<typeof setTimeout> | null = null
function seekTo(delta: number) {
  const v = el.value
  if (!v) return
  const at = v.currentTime + delta
  v.currentTime = Math.max(0, v.duration ? Math.min(at, v.duration - 0.1) : at)
}
function closeWindow() {
  window_ = null
  if (!queued) return
  seekTo(queued)
  queued = 0
  window_ = setTimeout(closeWindow, SEEK_COALESCE) // still being held: keep the pace
}
function seekBy(delta: number) {
  if (!el.value) return
  if (window_ !== null) { queued += delta; return }
  seekTo(delta)
  window_ = setTimeout(closeWindow, SEEK_COALESCE)
}

// CAPTURE: the player's own keyboard handling runs on the element, which is
// deeper than this listener would be on the way back up — by then it has
// already seeked its own five seconds, and both jumps land as one of ten.
function onKey(e: KeyboardEvent) {
  if (!el.value || !armed.value) return
  const tag = (e.target as HTMLElement | null)?.tagName
  if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return
  const back = matches('video.back', e)
  if (!back && !matches('video.fwd', e)) return
  e.preventDefault()
  seekBy(back ? -SEEK_STEP : SEEK_STEP)
}
// A click on the player's own controls — its bar, its full screen — leaves the
// keys with them, and they seek ten seconds of their own on each arrow whatever
// this listener prevented: two seeks a press, unpaced, which a vault on a share
// never catches up with. The page is told nothing of the click, nor of the focus
// it took — only of what it did: a seek, a play or a pause, the volume, full
// screen. On each the focus is given back.
function handBack() {
  requestAnimationFrame(() => { if (document.activeElement === el.value) el.value?.blur() })
}
onMounted(() => {
  document.addEventListener('keydown', onKey, true)
  document.addEventListener('fullscreenchange', handBack)
  dropTimer = setInterval(sampleDrops, 1000)
})

onBeforeUnmount(() => {
  document.removeEventListener('keydown', onKey, true)
  document.removeEventListener('fullscreenchange', handBack)
  if (window_ !== null) clearTimeout(window_)
  clearInterval(dropTimer)
  const at = leftAt()
  if (at > 0) void setPosition(props.title, props.chapter.id, at)
})


</script>

<template>
  <div class="vstage">
    <div class="vscreen">
      <video
        v-if="playable && armed"
        ref="el"
        class="vplayer"
        :src="src"
        controls
        :autoplay="autoplay"
        preload="auto"
        @loadedmetadata="onLoaded"
        @timeupdate="onTime"
        @pause="remember(el?.currentTime ?? 0, true); handBack()"
        @play="handBack"
        @volumechange="handBack"
        @seeking="restartDropWindow(); handBack()"
        @seeked="remember(el?.currentTime ?? 0)"
        @ended="finished"
        @waiting="stalled = true"
        @playing="stalled = false"
        @canplay="stalled = false"
        @error="onError"
      >
        <!-- the episode's subtitles: the player's own CC menu switches them -->
        <track v-for="s in chapter.subtitles ?? []" :key="s.id" kind="subtitles" :label="s.label"
               :srclang="s.lang || undefined" :src="api.subtitleSrc(title.id, chapter.id, s)" :default="s.default" />
      </video>

      <!-- what an episode looks like before anyone asks it to play -->
      <div v-else-if="playable" class="vpre">
        <div v-if="hasSheet" class="vcells" :style="gridStyle">
          <button v-for="(at, i) in cellTimes" :key="i" class="vcell" :style="cellStyle(i)"
                  :title="chapter.duration ? `Play from ${formatDuration(at)}` : 'Play'"
                  @click="play(chapter.duration ? at : undefined)">
            <span v-if="chapter.duration" class="vcellat mono">{{ formatDuration(at) }}</span>
          </button>
        </div>
        <img v-else-if="posterSrc" class="vstill" :src="posterSrc" alt="" />
        <button class="vplay" :title="resumable ? 'Carry on where you stopped' : 'Play from the start'"
                @click="play()">
          <span class="vplayring"><Icon name="play" :size="20" fill="currentColor" /></span>
          <span class="vplaylbl">{{ resumable ? `Resume ${formatDuration(chapter.position)}` : 'Play' }}</span>
        </button>
        <div v-if="isCutting(title, chapter)" class="hint vprenote">Cutting a preview from the episode…</div>
      </div>

      <!-- stored, listed, catalogued — and on its way to a copy the window can play -->
      <div v-else class="vunplayable">
        <Icon name="film" :size="20" />
        <div class="title">{{ copyJob
          ? (copyJob.state === 'failed' ? 'A playable copy could not be made' : 'Making a playable copy')
          : unsupportedTitle(chapter) }}</div>
        <div class="hint vhint">
          {{ chapter.num }}<template v-if="chapter.lang"> · {{ chapter.lang }}</template>
          <template v-if="chapter.duration"> · {{ formatDuration(chapter.duration) }}</template>
          — {{ copyJob ? copyNote(copyJob) : UNSUPPORTED_HINT }}
        </div>
        <div class="vacts">
          <button v-if="copyJob?.state === 'failed'" class="btn ghost" @click="retryCopy(copyJob.id)">Try again</button>
          <button v-else-if="!copyJob && copies.available" class="btn ghost"
                  @click="requestCopy(title.id, chapter.id)">Make a playable copy</button>
          <a class="btn ghost" :href="src" download>Save the file</a>
        </div>
      </div>

      <div v-if="playable && stalled" class="vstall">Buffering…</div>
    </div>

    <!-- said once, quietly, and only when the file explains itself — UNDER the
         picture, never over it: the player's own controls live on its bottom edge -->
    <div v-if="playable && caveat" class="vcaveat">
      <span class="vcavtext">{{ caveat }}</span>
      <button v-if="canSmooth" class="btn small" @click="requestCopy(title.id, chapter.id, true)">Make a smooth copy</button>
      <button v-else-if="smoothing?.state === 'failed'" class="btn small" @click="retryCopy(smoothing.id)">Try again</button>
    </div>
  </div>
</template>

<style scoped>
/* min-height: 0 is load-bearing, on the stage and on the screen in it. As a
   flex item in a column, each one's automatic minimum size is the min-content
   height of what it holds — and a <video> reports its own frame height, so
   without this the stage refuses to shrink below 1080px and the player hangs
   out past the pane with it. */
.vstage { flex: 1; min-width: 0; min-height: 0; display: flex; flex-direction: column; background: var(--letterbox); user-select: none; }
/* The screen is a fixed box — the same one whether an episode is previewing or
   playing — so what is drawn inside it fits itself to the box and never the
   other way round. */
.vscreen { position: relative; flex: 1; min-height: 0; display: flex; align-items: center; justify-content: center; }
.vplayer { width: 100%; height: 100%; object-fit: contain; background: var(--letterbox); }
/* the focus ring is dealt with globally — every <video> in the app, one rule
   set, in styles.css beside the other element-level resets */
.vunplayable {
  display: flex; flex-direction: column; align-items: center; gap: 10px;
  color: var(--tx2); padding: 40px 30px; text-align: center; background: var(--bg);
  width: 100%; height: 100%; justify-content: center;
}
.vcaveat {
  flex: none; display: flex; align-items: center; gap: var(--sp-4); padding: 8px 14px;
  font: 400 var(--fs-small)/1.4 var(--sans); color: var(--tx2); background: var(--bg); border-top: 1px solid var(--line);
}
.vcavtext { flex: 1; min-width: 0; }
.vstall {
  position: absolute; top: 12px; left: 50%; transform: translateX(-50%);
  padding: 5px 12px; border-radius: var(--r-pill); pointer-events: none;
  font: 500 var(--fs-ui)/1 var(--sans); color: var(--tx);
  background: color-mix(in srgb, var(--bg) 86%, transparent);
  border: 1px solid var(--line);
}
.vhint { max-width: 420px; }
.vacts { display: flex; gap: 8px; }

/* the pre-play surface: the sheet, its cells, and the one button that starts it */
.vpre { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; }
/* the cells are laid over the IMAGE, not the stage — a letterboxed sheet would
   otherwise put every timestamp beside the frame it belongs to */
/* The mosaic FILLS the stage — it is the picture, not something placed on top
   of one — so the preview is exactly the size of the box in every window. */
.vcells { position: absolute; inset: 0; display: grid; gap: 1px; background: var(--line); }
.vstill { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }
.vcell {
  border: none; background-color: var(--letterbox); background-repeat: no-repeat; cursor: pointer; padding: 0;
  display: flex; align-items: center; justify-content: center;
}
.vcell:hover { box-shadow: inset 0 0 0 2px var(--accent); }
.vcellat {
  opacity: 0; font: 600 var(--fs-meta)/1 var(--mono); color: var(--on-media);
  padding: 3px 6px; border-radius: var(--r-in); background: var(--shade);
}
.vcell:hover .vcellat { opacity: 1; }
/* Dead centre of the surface, where nothing can push it past an edge. */
.vplay {
  position: absolute; left: 50%; top: 50%; transform: translate(-50%, -50%); z-index: 2;
  display: flex; flex-direction: column; align-items: center; gap: 9px;
  border: none; background: none; padding: 0; cursor: pointer;
}
.vplayring {
  display: flex; align-items: center; justify-content: center; width: 62px; height: 62px;
  border-radius: var(--r-pill); color: var(--on-media); padding-left: 4px;
  background: var(--shade);
  border: 1.5px solid color-mix(in srgb, var(--on-media) 70%, transparent);
}
.vplaylbl {
  padding: 4px 11px; border-radius: var(--r-pill); font: 600 var(--fs-small)/1 var(--sans); color: var(--on-media);
  background: var(--shade);
}
.vplay:hover .vplayring { background: color-mix(in srgb, var(--accent) 78%, transparent); border-color: var(--on-media); }
.vprenote {
  position: absolute; top: 50%; left: 50%; transform: translate(-50%, -50%);
  text-align: center; padding: 0 20px;
}
</style>
