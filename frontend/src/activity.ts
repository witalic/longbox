// Activity (design/activity.md): what is running — a download, an import, a job
// over the library — as rows of one shape, and what is over, as the vault
// remembers it. What runs is followed by store.ts; this reads it.
import { computed, reactive, ref, watch } from 'vue'
import { api, type DownloadItem, type PastKind, type PastWhat } from './api'
import { bytes, hostOf, type ImportReport, type LooseFile, type PastDownload, type PastJob } from './data'
import { openSection } from './nav'
import { pageCapture } from './pagecapture'
import {
  cardById, copies, downloads, dropCopy, dropMedia, forgetPausedImport, holdPreviews, mediaJobs, passIcon, pauseDownload,
  pauseImport, pausedImports, previewPass, resumeDownload, resumeImport, retryCopy, retryMedia, stopDownload, stopVaultPass,
  store, titleById, vaultPass, type MediaJob,
} from './store'

// ---- the place ----
export type ActivitySection = 'now' | 'downloads' | 'imports' | 'jobs' | 'loose'
export const section = ref<ActivitySection>('now')
export function openActivity(at?: ActivitySection) {
  if (at) section.value = at
  openSection('activity')
}
// a folder handed to Import, whose view reads it
export const folderToImport = ref('')
export function importFolder(root: string) {
  folderToImport.value = root
  openSection('import')
}

// ---- what is running ----
interface LiveAct { icon: string; title: string; run: () => unknown; danger?: boolean; disabled?: boolean }
export interface LiveRow {
  id: string
  icon: string
  state: 'running' | 'paused' | 'waiting' | 'failed'
  name: string
  sub: string
  done: number
  total: number  // 0 — how much there is to do is not known
  note: string   // said where the bar would be
  amount: string
  speed: number  // bytes a second; 0 — not moving, or not counted in bytes
  left: number   // seconds; 0 — unknown
  acts: LiveAct[]
}

const GONE = 'a title that is gone'
export const entryName = (num: string): string => (/^\d/.test(num) ? `ch. ${num}` : num)
const joined = (...bits: (string | false | undefined)[]): string => bits.filter(Boolean).join(' · ')
export const capital = (s: string) => s.charAt(0).toUpperCase() + s.slice(1)
export const folderName = (root: string) => root.split(/[\\/]/).filter(Boolean).pop() || root

// How many units a second a job gets through, from where it was first seen. A
// transfer's own speed is the shell's to say.
const seen = new Map<string, { at: number; done: number }>()
watch(() => vaultPass.running, () => seen.clear())
function pace(id: string, done: number): number {
  const first = seen.get(id)
  if (!first || done < first.done) {
    seen.set(id, { at: Date.now(), done })
    return 0
  }
  const s = (Date.now() - first.at) / 1000
  return s >= 3 ? (done - first.done) / s : 0
}

const blank: Omit<LiveRow, 'id' | 'icon' | 'name'> = {
  state: 'running', sub: '', done: 0, total: 0, note: '', amount: '', speed: 0, left: 0, acts: [],
}

function downloadRow(i: DownloadItem): LiveRow {
  const running = i.state === 'downloading'
  const storing = running && i.total > 0 && i.received >= i.total
  const host = hostOf(i.pageUrl || i.fileUrl)
  const speed = running ? i.speed : 0
  return {
    ...blank, id: i.id, icon: 'download', state: running ? 'running' : 'paused',
    name: i.loose ? i.filename || 'a download' : cardById(i.titleId)?.title ?? GONE,
    sub: joined(...(i.loose ? ['to Unfiled'] : [entryName(i.num), i.lang, i.filename]), host && `from ${host}`),
    done: i.received, total: i.total, note: storing ? 'storing…' : '',
    amount: i.total ? `${bytes(i.received)} of ${bytes(i.total)}` : bytes(i.received),
    speed, left: speed && i.total ? (i.total - i.received) / speed : 0,
    acts: storing ? [] : [
      running
        ? { icon: 'pause', title: 'Pause — carry it on any time, after a restart too', run: () => pauseDownload(i.id) }
        : { icon: 'play', title: 'Carry on from where it stopped — if the site still allows it', run: () => resumeDownload(i.id) },
      { icon: 'x', title: running ? 'Stop' : 'Forget it', danger: true, run: () => stopDownload(i.id) },
    ],
  }
}

function captureRow(): LiveRow {
  const { titleId, chapterId, label, added, domain, error } = pageCapture
  const lang = titleById(titleId)?.chapters.find((c) => c.id === chapterId)?.lang
  return {
    ...blank, id: 'capture', icon: 'pages', name: cardById(titleId)?.title ?? GONE,
    sub: joined(entryName(label), lang, error || 'pages captured one by one', domain && `from ${domain}`),
    note: added ? `page ${added} so far` : 'no pages yet',
  }
}

function passRow(): LiveRow {
  const { key, op, detail, done, total, doneBytes, totalBytes } = vaultPass
  const [n, of] = totalBytes ? [doneBytes, totalBytes] : [done, total]
  const perSecond = of ? pace('pass', n) : 0 // an import still reading its folder has not begun
  const importing = key === 'import'
  return {
    ...blank, id: 'pass', icon: passIcon(key), name: capital(op) || 'A library job', sub: detail,
    done: n, total: of, note: of ? '' : 'starting…',
    amount: total ? `${done} of ${total}${importing ? ' files' : ''}` : '',
    speed: totalBytes ? perSecond : 0, left: perSecond ? (of - n) / perSecond : 0,
    acts: [
      ...(importing ? [{ icon: 'pause', title: 'Pause between two entries — carry it on any time, after a restart too', run: pauseImport }] : []),
      { icon: 'x', title: 'Stop', danger: true, run: stopVaultPass },
    ],
  }
}

// made behind everything else, so how fast it goes is the window's doing
const previewRow = (): LiveRow => ({
  ...blank, id: 'previews', icon: passIcon('previews'), state: previewPass.paused ? 'paused' : 'running', name: 'Previews',
  sub: 'one small picture an entry, made ahead; it waits while you watch or browse', done: previewPass.done, total: previewPass.total,
  amount: `${previewPass.done} of ${previewPass.total}`,
  acts: [previewPass.paused ? { icon: 'play', title: 'Carry on', run: () => holdPreviews(false) }
    : { icon: 'pause', title: 'Pause — until you carry it on, or the next launch', run: () => holdPreviews(true) }],
})

const importRows = computed<LiveRow[]>(() => [
  ...(vaultPass.running && vaultPass.key === 'import' ? [passRow()] : []),
  ...pausedImports.value.map((p): LiveRow => ({
    ...blank, id: p.id, icon: 'import', state: 'paused', name: folderName(p.root), sub: joined(p.profile.name, p.root),
    done: p.totalBytes ? p.doneBytes : p.done, total: p.totalBytes || p.total, amount: `${p.done} of ${p.total} files`,
    acts: [
      // carried on, it reads the folder again: what is stored already is skipped
      { icon: 'play', title: vaultPass.running ? 'Another library job is running' : 'Carry on from where it stopped',
        disabled: vaultPass.running, run: () => resumeImport(p.id) },
      { icon: 'x', title: 'Forget it — what it stored stays in the library', danger: true, run: () => forgetPausedImport(p.id) },
    ],
  })),
])

// what a queued job carries: the one file, or how many images
function mediaWhat(j: MediaJob): string {
  const total = bytes(j.files.reduce((n, f) => n + f.size, 0))
  return j.kind === 'archive' ? `${j.files[0]?.name ?? 'a file'} · ${total}` : `${j.files.length} images · ${total}`
}
// a job that waits for its turn, runs, or failed and may be tried again
function queued(j: { id: string; state: 'queued' | 'running' | 'failed'; error: string }, busy: string,
                retry: (id: string) => unknown, drop: (id: string) => unknown, stoppable: boolean) {
  const again: LiveAct = { icon: 'refresh', title: 'Try again', run: () => retry(j.id) }
  const off: LiveAct = { icon: 'x', title: j.state === 'failed' ? 'Dismiss' : j.state === 'running' ? 'Stop' : 'Cancel', danger: true, run: () => drop(j.id) }
  return {
    state: j.state === 'queued' ? 'waiting' as const : j.state,
    note: j.state === 'failed' ? j.error || 'failed' : j.state === 'queued' ? 'waiting for its turn' : busy,
    acts: [...(j.state === 'failed' ? [again] : []), ...(j.state === 'running' && !stoppable ? [] : [off])],
  }
}
const jobRows = computed<LiveRow[]>(() => [
  ...(vaultPass.running && vaultPass.key !== 'import' ? [passRow()] : []),
  ...copies.jobs.map((j): LiveRow => {
    const done = j.state === 'running' ? j.progress : 0
    const perSecond = done ? pace(j.id, done) : 0
    return {
      ...blank, ...queued(j, '', retryCopy, dropCopy, true), id: j.id, icon: 'film', name: j.title,
      sub: joined('a copy that plays here', j.label), done, total: j.state === 'running' ? 1 : 0,
      left: perSecond ? (1 - done) / perSecond : 0,
    }
  }),
  ...mediaJobs.map((j): LiveRow => ({
    ...blank, ...queued(j, 'adding…', retryMedia, dropMedia, false), id: j.id, icon: 'plus',
    name: cardById(j.titleId)?.title ?? GONE, sub: joined(entryName(j.entry.num), j.entry.lang, mediaWhat(j)),
  })),
  ...(previewPass.running && previewPass.total ? [previewRow()] : []),
])

const downloadRows = computed<LiveRow[]>(() => [
  ...downloads.items.filter((i) => i.state === 'downloading' || i.state === 'interrupted').map(downloadRow),
  ...(pageCapture.active ? [captureRow()] : []),
])

export const live = computed(() => ({ downloads: downloadRows.value, imports: importRows.value, jobs: jobRows.value }))
export const liveRows = computed(() => [...downloadRows.value, ...importRows.value, ...jobRows.value])
export const moving = (rows: LiveRow[]): number => rows.filter((r) => r.state === 'running').length
export const percent = (r: LiveRow): number => (r.total ? Math.min(100, Math.floor((r.done / r.total) * 100)) : 0)
// all the downloads together
export const speedNow = computed(() => downloadRows.value.reduce((n, r) => n + r.speed, 0))

// ---- what is over ----
export const past = reactive<{ downloads: PastDownload[]; imports: ImportReport[]; jobs: PastJob[] }>(
  { downloads: [], imports: [], jobs: [] })

export async function loadPast(kind: PastKind): Promise<void> {
  try {
    if (kind === 'downloads') past.downloads = await api.pastDownloads()
    else if (kind === 'imports') past.imports = await api.importRuns()
    else past.jobs = await api.pastJobs()
  } catch { /* the sidecar is busy or gone — keep what we have */ }
}
export async function clearPast(kind: PastKind, what: PastWhat): Promise<void> {
  try { await api.clearPast(kind, what) } catch (e) { store.error = e instanceof Error ? e.message : String(e) }
  await loadPast(kind)
}
export async function dropPast(id: string): Promise<void> {
  try { await api.forgetPast(id) } catch (e) { store.error = e instanceof Error ? e.message : String(e) }
  await loadPast('downloads')
}

// ---- the files of the library's downloads folder; the corner counts them ----
export const loose = ref<LooseFile[]>([])
export async function loadLoose(): Promise<void> {
  try { loose.value = await api.looseFiles() } catch { return /* keep what we have */ }
  store.loose = loose.value.length
}
