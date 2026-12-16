// Single backend client. URLs are relative to the origin: in production the
// FastAPI sidecar serves this UI at /app/ so /api is same-origin; in dev, Vite
// proxies /api to the sidecar (see vite.config.ts).
import type {
  BrowseGroup, DraftCommit, Facets, FieldDef, FieldValues, FrameKind, ImportOverrides,
  ImportPlan, ImportProfile, ImportReport, ImportScan, LooseFile, MetaAction, MetaField, MetaHeld, MetaPreview,
  MetaRun, MetaScope, MetaValue, PageFilter, PageLink, PageLinkEdits, PageLinkOn, PausedImport, Recipe, Rule, RuleApply, RuleStats, SitePrefs, Source, SourceLayer,
  CopyJob, PastDownload, PastJob,
  StoredPage, Subtitle, Title, TitleCard, UserPatch, ValuePage, ValuePeek, WatchChips, WatchFeed, WatchKind,
  WatchSuggest,
} from './data'

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message)
    this.name = 'ApiError'
  }
}

// A refusal says WHY when the sidecar did ("rename needs the value to rename
// into", "rules.json cannot be read") — a status code alone tells nobody what
// to do next.
async function failure(res: Response, method: string, path: string): Promise<ApiError> {
  let detail: unknown = null
  try { detail = (await res.json())?.detail } catch { /* no body to read */ }
  const said = typeof detail === 'string' ? detail
    : Array.isArray(detail) && typeof detail[0]?.msg === 'string' ? detail[0].msg : ''
  return new ApiError(res.status, said || `${method} ${path} → ${res.status}`)
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api${path}`, { credentials: 'same-origin', ...init })
  if (!res.ok) throw await failure(res, init?.method ?? 'GET', path)
  return res.json() as Promise<T>
}

async function reqVoid(path: string, init: RequestInit): Promise<void> {
  const res = await fetch(`/api${path}`, { credentials: 'same-origin', ...init })
  if (!res.ok) throw await failure(res, init.method ?? 'GET', path)
}

// What goes wrong in the window, into the app's log (backend/app/logs.py): an
// error that leaves the window blank is otherwise seen by nobody. A window that
// throws in a loop is worth its first lines, not a flood on the vault's drive.
let told = 0
export function logError(text: string): void {
  if (++told > 20) return
  void fetch('/api/log', {
    method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ source: 'window', lines: [{ at: Date.now(), level: 'error', text }] }),
  }).catch(() => { /* the sidecar is gone: so is its log */ })
}

function jsonBody(method: string, data: unknown): RequestInit {
  return { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) }
}

export interface LibraryQuery {
  search?: string
  progress?: string
  fav?: boolean
  min_rating?: number
  sort?: string
  // field filters as `<field id>:<value>` — include and exclude. One shape for
  // every field, so a field the client has never heard of filters like any other.
  f?: string[]
  nf?: string[]
}

// the pass that makes every entry's picture ahead (library/previews.py)
export interface PreviewPass { running: boolean; paused: boolean; done: number; total: number }

function qs(params: Record<string, string | number | boolean | string[] | undefined>): string {
  const p = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (Array.isArray(v)) for (const x of v) p.append(k, x)
    else if (v !== undefined && v !== '' && v !== false && v !== 'all') p.set(k, String(v))
  }
  const s = p.toString()
  return s ? `?${s}` : ''
}

// Cover bytes captured in the page's context (the mandatory path), or a URL for
// the server-side fallback fetch when no page context is available.
export interface CoverUpload {
  data?: string        // base64 image bytes
  contentType?: string
  sourceUrl?: string
  url?: string         // fallback: the backend fetches this
  referer?: string
  append?: boolean     // add another cover instead of replacing the first
}

// What was typed or picked goes as it is — "all" too, which qs() reads as no filter.
function asked(said: Record<string, string>, rest: Record<string, string | number | boolean | string[] | undefined>) {
  const more = qs(rest)
  return `?${new URLSearchParams(said).toString()}${more ? `&${more.slice(1)}` : ''}`
}

export const api = {
  // what a metadata field IS — served, not hardcoded, so a new one needs no
  // frontend change (design/metadata-model.md)
  fields: () => req<FieldDef[]>('/fields'),
  // titles holding a value per field, over the WHOLE library — the browser
  // only ever has the page it is showing
  fieldUsage: () => req<Record<string, number>>('/fields/usage'),
  // the cards of a selection; a title is opened whole (`title`, `titles`)
  library: (q: LibraryQuery = {}) => req<TitleCard[]>(`/library${qs({ ...q })}`),
  titles: (ids: string[]) => req<Title[]>(`/library/titles${qs({ ids })}`),
  // Watch's feeds (design/watch.md), a page at a time from `cursor`
  // `sel`: the library's filters, as the library is asked them
  watchHome: (chip: string, cursor = '', sel: LibraryQuery = {}) =>
    req<WatchFeed>(`/watch/home${qs({ ...sel, chip, cursor })}`),
  watchChips: () => req<WatchChips>('/watch/chips'),
  watchHistory: (kind: WatchKind, cursor = '') => req<WatchFeed>(`/watch/history${qs({ kind, cursor })}`),
  watchFollowing: (kind: WatchKind, cursor = '') => req<WatchFeed>(`/watch/following${qs({ kind, cursor })}`),
  watchFavourites: (kind: WatchKind, cursor = '') => req<WatchFeed>(`/watch/favourites${qs({ kind, cursor })}`),
  watchRelated: (title: string, entry: string, chip: string, sameType: boolean, cursor = '', sel: LibraryQuery = {}) =>
    req<WatchFeed>(`/watch/related${qs({ ...sel, title, entry, chip, same_type: sameType, cursor })}`),
  watchSearch: (q: string, o: { kind?: WatchKind; unseen?: boolean; recent?: boolean }, cursor = '', sel: LibraryQuery = {}) =>
    req<WatchFeed>(`/watch/search${asked({ q }, { ...sel, ...o, cursor })}`),
  watchMaker: (title: string, entry: string) => req<WatchFeed>(`/watch/maker${asked({ title, entry }, {})}`),
  watchValue: (field: string, value: string, kind: WatchKind, cursor = '') =>
    req<WatchFeed>(`/watch/value${asked({ field, value }, { kind, cursor })}`),
  watchSuggest: (q: string) => req<WatchSuggest>(`/watch/suggest${asked({ q }, {})}`),
  watchSearched: (q: string) => req<string[]>('/watch/searches', jsonBody('POST', { q })),
  watchLater: () => req<WatchFeed>('/watch/later'),
  putLater: (title: string, entry: string, put: boolean) =>
    req<WatchFeed>('/watch/later', jsonBody('POST', { title, entry, put })),
  // where these titles are now; one that is gone is not named
  revs: (ids: string[]) => req<Record<string, number>>('/library/revs', jsonBody('POST', { ids })),
  // the unfiltered size of the vault — never list titles just to count them
  // `epoch` moves with every change to the index: "has anything changed?" in one number
  libraryCount: () => req<{ total: number; epoch: number }>('/library/count'),
  facets: (q: LibraryQuery = {}) => req<Facets>(`/library/facets${qs({ ...q })}`),
  title: (id: string) => req<Title>(`/titles/${id}`),
  titleFolder: (id: string) => req<{ path: string }>(`/titles/${id}/folder`),
  setAuthorFav: (id: string, value: boolean) =>
    req<BrowseGroup[]>(`/authors/${id}/favorite?value=${value}`, { method: 'POST' }),
  browse: (field: string, q: LibraryQuery = {}) =>
    req<BrowseGroup[]>(`/browse/${field}${qs({ ...q })}`),
  // value pages (design/value-pages.md): the value travels as a query parameter
  page: (field: string, value: string) =>
    req<ValuePage>(`/pages/${field}/page?value=${encodeURIComponent(value)}`),
  peek: (field: string, value: string) =>
    req<ValuePeek>(`/pages/${field}/peek?value=${encodeURIComponent(value)}`),
  savePage: (field: string, value: string,
             body: { desc: string; links: PageLink[]; spellings?: string[] }) =>
    req<ValuePage>(`/pages/${field}/page?value=${encodeURIComponent(value)}`, jsonBody('PUT', body)),
  deletePage: (field: string, value: string) =>
    reqVoid(`/pages/${field}/page?value=${encodeURIComponent(value)}`, { method: 'DELETE' }),
  storedPages: (field: string) => req<StoredPage[]>(`/pages/${field}`),
  pageImage: (field: string, value: string, file: Blob) =>
    req<ValuePage>(`/pages/${field}/image?value=${encodeURIComponent(value)}`,
                   { method: 'PUT', headers: { 'Content-Type': file.type }, body: file }),
  pageImageFromTitle: (field: string, value: string, titleId: string, slot = 0) =>
    req<ValuePage>(`/pages/${field}/image/from-title?value=${encodeURIComponent(value)}`,
                   jsonBody('POST', { titleId, slot })),
  dropPageImage: (field: string, value: string) =>
    req<ValuePage>(`/pages/${field}/image?value=${encodeURIComponent(value)}`, { method: 'DELETE' }),
  pageLinks: () => req<PageLinkOn[]>('/page-links'),
  editPageLinks: (edits: PageLinkEdits) => req<PageLinkOn[]>('/page-links', jsonBody('POST', edits)),
  sources: () => req<Source[]>('/sources'),
  putSourcePrefs: (domain: string, body: SitePrefs) => req<Source[]>(`/sources/${domain}`, jsonBody('PUT', body)),
  putSourceLayer: (body: SourceLayer) => req<Source[]>('/source-layer', jsonBody('PUT', body)),
  removeSources: (domains: string[]) => req<Source[]>('/sources/remove', jsonBody('POST', { domains })),
  // a group renamed or deleted with every site in it, in one write
  renameSourceGroup: (name: string, to: string) =>
    req<Source[]>('/source-groups/rename', jsonBody('POST', { name, to })),
  deleteSourceGroup: (name: string) => req<Source[]>('/source-groups/delete', jsonBody('POST', { name })),
  sourceGroups: () => req<string[]>('/source-groups'),
  createTitle: (draft: DraftCommit) => req<Title>('/titles', jsonBody('POST', draft)),
  commitTitle: (id: string, draft: DraftCommit) => req<Title>(`/titles/${id}`, jsonBody('PUT', draft)),
  removeTitle: (id: string) => reqVoid(`/titles/${id}`, { method: 'DELETE' }),
  patchUser: (id: string, patch: UserPatch) => req<Title>(`/titles/${id}/user`, jsonBody('PATCH', patch)),
  setCover: (id: string, body: CoverUpload) => req<Title>(`/titles/${id}/cover`, jsonBody('POST', body)),
  // No index = every cover goes. The covers left close the gap, so a position
  // always means the same thing it does in `ownCovers`.
  deleteCover: (id: string, i?: number) =>
    req<Title>(`/titles/${id}/cover${i === undefined ? '' : `?i=${i}`}`, { method: 'DELETE' }),
  // `order` names the covers by their CURRENT positions
  reorderCovers: (id: string, order: number[]) =>
    req<Title>(`/titles/${id}/covers`, jsonBody('PUT', { order })),
  // `join` is what a list folds into text with when the TYPE changes, and what
  // a text splits back on — the backend converts the stored values with it
  putField: (id: string, body: {
    label: string; type: string; facet?: boolean; join?: string; placeholder?: string
  }) => req<FieldDef[]>(`/fields/${id}`, jsonBody('PUT', body)),
  // `values` takes the stored data with the definition — the default keeps it
  deleteField: (id: string, values = false) =>
    req<FieldDef[]>(`/fields/${id}${qs({ values })}`, { method: 'DELETE' }),
  recipe: (domain: string) => req<Recipe>(`/recipes/${domain}`),
  saveRecipe: (domain: string, recipe: Recipe) => req<Recipe>(`/recipes/${domain}`, jsonBody('PUT', recipe)),
  removeRecipe: (domain: string) => reqVoid(`/recipes/${domain}`, { method: 'DELETE' }),
  pageFilter: () => req<PageFilter>('/page-filter'),
  savePageFilter: (f: PageFilter) => req<PageFilter>('/page-filter', jsonBody('PUT', f)),
  // metadata: a scope travels in the body — a selection can be thousands of ids
  metaFields: (scope: MetaScope) =>
    req<{ inScope: number; fields: MetaField[] }>('/metadata/fields', jsonBody('POST', { scope })),
  metaValues: (field: string, scope: MetaScope) =>
    req<MetaValue[]>('/metadata/values', jsonBody('POST', { field, scope })),
  metaHeld: (fields: string[], scope: MetaScope) =>
    req<MetaHeld>('/metadata/held', jsonBody('POST', { fields, scope })),
  metaPreview: (actions: MetaAction[], scope: MetaScope) =>
    req<MetaPreview>('/metadata/preview', jsonBody('POST', { actions, scope })),
  // own: the owner's edit of these titles — what it changes becomes manual
  metaRun: (actions: MetaAction[], scope: MetaScope, remember: boolean, own = false) =>
    req<{ run: number; changed: number; failed: number; stopped: boolean; rules: Rule[] }>(
      '/metadata/run', jsonBody('POST', { actions, scope, remember, own })),
  metaRuns: () => req<MetaRun[]>('/metadata/runs'),
  metaRevert: (run: number) =>
    req<{ reverted: number; kept: number; failed: number; stopped: boolean }>(`/metadata/runs/${run}/revert`, { method: 'POST' }),
  rules: () => req<{ rules: Rule[]; stats: Record<string, RuleStats> }>('/metadata/rules'),
  saveRules: (rules: Rule[]) =>
    req<{ rules: Rule[]; stats: Record<string, RuleStats> }>('/metadata/rules', jsonBody('PUT', { rules })),
  // `trial`: rules to try instead of the stored ones (nothing is counted);
  // `context`: what the title already holds, for a rule to move or add into;
  // `locked`: fields nothing may write
  applyRules: (values: FieldValues, domain = '',
               opts: { trial?: Rule[]; context?: FieldValues; locked?: string[] } = {}) =>
    req<RuleApply>('/metadata/rules/apply', jsonBody('POST', {
      values, domain, rules: opts.trial ?? null, context: opts.context ?? {}, locked: opts.locked ?? [],
    })),
  rulePreview: (id: string, scope: MetaScope) =>
    req<MetaPreview>(`/metadata/rules/${id}/preview`, jsonBody('POST', { scope })),
  ruleRun: (id: string, scope: MetaScope) =>
    req<{ run: number; changed: number }>(`/metadata/rules/${id}/run`, jsonBody('POST', { scope })),
  // armed downloads: the arm is consumed when a download STARTS (its chapter
  // binding is claimed immediately), so downloads run in parallel
  armDownload: (body: ArmInfo) => req<DownloadsState>('/downloads/arm', jsonBody('POST', body)),
  // drop a download record (after the shell has stopped it, or to clear a
  // failed one). Stopping the transfer itself is the shell's — it owns it.
  forgetDownload: (id: string) => req<void>(`/downloads/${id}`, { method: 'DELETE' }),
  downloadsState: () => req<DownloadsState>('/downloads'),
  // what is over (design/activity.md); clearing it takes the list, never a file
  pastDownloads: () => req<PastDownload[]>('/history/downloads'),
  pastJobs: () => req<PastJob[]>('/history/jobs'),
  forgetPast: (id: string) => reqVoid(`/history/downloads/${id}`, { method: 'DELETE' }),
  clearPast: (kind: PastKind, what: PastWhat) => reqVoid(`/history/${kind}${qs({ what })}`, { method: 'DELETE' }),
  // pages captured off a reader, one sitting's worth
  recordCapture: (body: { titleId: string; chapterId: string; pages: number; size: number; pageUrl: string; seconds: number },
                  keepalive = false) =>
    reqVoid('/history/captures', { ...jsonBody('POST', body), keepalive }),
  disarmDownload: () => reqVoid('/downloads/arm', { method: 'DELETE' }),
  // the library's downloads folder: what came with nothing armed
  looseFiles: () => req<LooseFile[]>('/downloads/files'),
  looseCount: () => req<{ n: number }>('/downloads/files/count'),
  deleteLooseFile: (name: string) =>
    reqVoid(`/downloads/files?name=${encodeURIComponent(name)}`, { method: 'DELETE' }),
  looseFolder: () => req<{ path: string }>('/downloads/folder'),
  // an episode's subtitles (design/subtitles.md)
  addSubtitle: (tid: string, cid: string, file: File, lang: string, label: string, isDefault: boolean) => {
    const fd = new FormData()
    fd.append('file', file, file.name)
    fd.append('lang', lang)
    fd.append('label', label)
    fd.append('default', String(isDefault))
    return req<Title>(`/titles/${tid}/chapters/${cid}/subtitles`, { method: 'POST', body: fd })
  },
  subtitleFromDownloads: (tid: string, cid: string, body: { name: string; lang: string; label: string; default: boolean }) =>
    req<Title>(`/titles/${tid}/chapters/${cid}/subtitles/from-downloads`, jsonBody('POST', body)),
  updateSubtitle: (tid: string, cid: string, sid: string, body: { lang?: string; label?: string; default?: boolean }) =>
    req<Title>(`/titles/${tid}/chapters/${cid}/subtitles/${sid}`, jsonBody('PATCH', body)),
  deleteSubtitle: (tid: string, cid: string, sid: string) =>
    req<Title>(`/titles/${tid}/chapters/${cid}/subtitles/${sid}`, { method: 'DELETE' }),
  subtitleSrc: (tid: string, cid: string, s: Subtitle) =>
    `/api/titles/${tid}/chapters/${cid}/subtitles/${s.id}?v=${encodeURIComponent(s.v)}`,
  // chapter media
  chapterPages: (tid: string, cid: string) => req<{ count: number }>(`/titles/${tid}/chapters/${cid}/pages`),
  // `w` = downscaled cached preview; `cap` crops very tall (webtoon) pages to
  // width×cap from the top — previews only, the reader always loads originals
  chapterPageSrc: (tid: string, cid: string, index: number, v: number | string = 0, w = 0, cap = 0) =>
    `/api/titles/${tid}/chapters/${cid}/pages/${index}?v=${v}${w ? `&w=${w}` : ''}${cap ? `&cap=${cap}` : ''}`,
  // the episode file itself; the server answers Range, so the player seeks
  chapterVideoSrc: (tid: string, cid: string, v: string) =>
    `/api/titles/${tid}/chapters/${cid}/video?v=${encodeURIComponent(v)}`,
  // an episode's stored stills — `poster` is the one frame a tile wears, `sheet`
  // the contact grid a preview shows. The window cuts them (frames.ts), the
  // vault keeps them.
  // `v` here is the chapter's STILLS version — keying these by the media
  // version would re-point the <video> of a playing episode when a poster lands
  chapterFramesSrc: (tid: string, cid: string, kind: FrameKind, v: string, w = 0) =>
    `/api/titles/${tid}/chapters/${cid}/frames/${kind}`
    + `?v=${encodeURIComponent(v)}${w ? `&w=${w}` : ''}`,
  // the one picture a chapter's card wears, composed of its pages and made ahead
  entryPictureSrc: (tid: string, cid: string, v: string) =>
    `/api/titles/${tid}/chapters/${cid}/picture?v=${encodeURIComponent(v)}`,
  putChapterFrames: (tid: string, cid: string, kind: FrameKind, jpeg: Blob, grid = '') =>
    req<Title>(`/titles/${tid}/chapters/${cid}/frames/${kind}${grid ? `?grid=${grid}` : ''}`,
      { method: 'PUT', headers: { 'Content-Type': 'image/jpeg' }, body: jpeg }),
  // what only a player can measure without an ffprobe we do not ship
  setVideoMeta: (tid: string, cid: string, duration: number) =>
    req<Title>(`/titles/${tid}/chapters/${cid}/video/meta`, jsonBody('POST', { duration })),
  // playable copies of episodes the window cannot show (design/playable-copies.md)
  copies: () => req<{ available: boolean; jobs: CopyJob[]; landed: { seq: number; titleId: string }[] }>(
    '/copies'),
  // `encode`: the window plays it but drops frames — the picture is made anew
  requestCopy: (tid: string, cid: string, encode = false) =>
    req<CopyJob | { state: 'landed' }>(`/titles/${tid}/chapters/${cid}/copy${encode ? '?encode=true' : ''}`,
      { method: 'POST' }),
  retryCopy: (id: string) => reqVoid(`/copies/${id}/retry`, { method: 'POST' }),
  dropCopy: (id: string) => reqVoid(`/copies/${id}`, { method: 'DELETE' }),
  deleteChapterPages: (tid: string, cid: string, indices: number[]) =>
    req<Title>(`/titles/${tid}/chapters/${cid}/pages/delete`, jsonBody('POST', { indices })),
  // loose images (multi-select or a whole folder) appended to the entry's
  // archive — created on first add; non-images are skipped server-side
  addChapterPages: (tid: string, cid: string, files: File[]) => {
    const fd = new FormData()
    for (const f of files) fd.append('files', f, f.name)
    return req<Title>(`/titles/${tid}/chapters/${cid}/pages/add`, { method: 'POST', body: fd })
  },
  moveChapterPages: (tid: string, cid: string, to: string, indices: number[]) =>
    req<Title>(`/titles/${tid}/chapters/${cid}/pages/move`, jsonBody('POST', { to, indices })),
  reorderChapterPages: (tid: string, cid: string, order: number[]) =>
    req<Title>(`/titles/${tid}/chapters/${cid}/pages/reorder`, jsonBody('POST', { order })),
  deleteChapterMedia: (tid: string, cid: string) => req<Title>(`/titles/${tid}/chapters/${cid}/media`, { method: 'DELETE' }),
  deleteChapterRow: (tid: string, cid: string) => req<Title>(`/titles/${tid}/chapters/${cid}`, { method: 'DELETE' }),
  // attach an already-downloaded archive from disk (the local twin of arming);
  // chapterId pins it to an exact existing row, url records the source link
  importChapterArchive: (tid: string, ch: { num: string; lang: string; group: string; url?: string; section?: string; chapterId?: string }, file: File) =>
    req<Title>(`/titles/${tid}/chapters/import${qs({ num: ch.num, lang: ch.lang, group: ch.group, filename: file.name, url: ch.url, section: ch.section, chapter_id: ch.chapterId })}`,
      { method: 'POST', body: file }),
  settings: () => req<AppSettings>('/settings'),
  removeLibrary: (path: string) => req<AppSettings>('/settings/libraries', jsonBody('DELETE', { path })),
  rebuildIndex: () => req<AppSettings>('/settings/rebuild', { method: 'POST' }),
  // read while the library verifies itself against disk: a first open fills the index
  libraryStatus: () =>
    req<{ running: boolean; path: string; done: number; total: number; changed: number
          migrating: boolean; migrated: number; previews: PreviewPass }>(
      '/settings/library/status'),
  holdPreviews: (on: boolean) => req<PreviewPass>('/settings/previews/hold', jsonBody('POST', { on })),
  normalizeArchives: () => req<{ converted: number }>('/settings/normalize-archives', { method: 'POST' }),
  // one pass, three answers — duplicates and gaps ride along on the same walk
  checkVault: (deep: boolean, backfill: boolean) =>
    req<CheckReport>(`/settings/check${qs({ deep, backfill })}`, { method: 'POST' }),
  // what has been done to this library, and the last report it produced
  vaultHealth: () => req<VaultHealth>('/settings/health'),
  deleteLeftovers: () =>
    req<{ deleted: number; failed: number; bytes: number }>('/settings/leftovers', { method: 'POST' }),
  // one status for every vault pass — the UI polls this while one is working
  passStatus: () => req<PassState>('/settings/pass/status'),
  // ---- importing a folder (design/folder-import.md) ----
  importScan: (root: string) => req<ImportScan>('/import/scan', jsonBody('POST', { root })),
  importPlan: (scanId: string, profile: ImportProfile, overrides: ImportOverrides) =>
    req<ImportPlan>('/import/plan', jsonBody('POST', { scanId, profile, overrides })),
  importRun: (scanId: string, profile: ImportProfile, overrides: ImportOverrides) =>
    req<ImportReport>('/import/run', jsonBody('POST', { scanId, profile, overrides })),
  importRuns: () => req<ImportReport[]>('/import/runs'),
  // an import put down to be carried on — this library's, kept across restarts
  pauseImport: () => req<PassState>('/import/pause', { method: 'POST' }),
  pausedImports: () => req<PausedImport[]>('/import/paused'),
  resumeImport: (id: string) => req<ImportReport>(`/import/paused/${id}/resume`, { method: 'POST' }),
  forgetPausedImport: (id: string) => reqVoid(`/import/paused/${id}`, { method: 'DELETE' }),
  importProfiles: () => req<ImportProfile[]>('/import/profiles'),
  saveImportProfiles: (profiles: ImportProfile[]) =>
    req<ImportProfile[]>('/import/profiles', jsonBody('PUT', profiles)),
  stopPass: () => req<PassState>('/settings/pass/stop', { method: 'POST' }),
  refreshComicInfo: () =>
    req<{ written: number; stopped: boolean }>('/settings/comicinfo', { method: 'POST' }),
  // one title's own quiet line; the library-wide answer comes with a check
  gaps: (titleId: string) => req<Gap[]>(`/settings/gaps${qs({ title_id: titleId })}`),
  // page capture: ask what the armed entry already holds, then send only the rest
  knownPages: (titleId: string, chapterId: string, keys: string[]) =>
    req<string[]>(`/titles/${encodeURIComponent(titleId)}/chapters/${encodeURIComponent(chapterId)}/pages/known`,
      jsonBody('POST', { keys })),
  capturePages: (titleId: string, chapterId: string, pageUrl: string,
    images: { key: string; url: string; data: string; contentType: string }[]) =>
    req<Title>(`/titles/${encodeURIComponent(titleId)}/chapters/${encodeURIComponent(chapterId)}/pages/capture`,
      jsonBody('POST', { pageUrl, images })),
  setHomepage: (homepage: string) => req<AppSettings>('/settings/homepage', jsonBody('PUT', { homepage })),
  // the window's preferences, kept in the vault (local.ts)
  prefs: () => req<{ prefs: Record<string, string> }>('/settings/prefs'),
  changePrefs: (change: { put: Record<string, string>; drop: string[] }, keepalive = false) =>
    reqVoid('/settings/prefs', { ...jsonBody('PATCH', change), keepalive }),
}

export interface AppSettings {
  library_path: string
  title_count: number
  homepage: string
  libraries: string[]
  app: { name?: string; version?: string; updated?: string; description?: string }
}

/** How the one running vault pass is going; `running: false` when none is. */
export interface PassState {
  running: boolean
  op: string
  done: number
  total: number
  detail: string // what it is on right now — the file an import is storing; '' for most
  doneBytes: number // bytes, for a pass whose steps differ wildly in size (an import); 0 for the rest
  totalBytes: number
}

/** A title with something wrong, named by what happened to the FILE — one row
 *  per title and problem, so forty broken chapters read as one problem. */
export interface BrokenRow {
  titleId: string
  title: string
  what: string
  count: number
  num: string
  lang: string
  group: string
}

export interface LeftoverRow {
  titleId: string
  title: string
  name: string
  bytes: number
}

export interface DupCopy {
  titleId: string
  title: string
  num: string
  lang: string
  group: string
  detail: string
  size: number
}

export interface DupGroup {
  sha256: string
  size: number
  wasted: number
  copies: DupCopy[]
}

export interface GapRow {
  titleId: string
  title: string
  lang: string
  group: string
  missing: number[]
  what: string
}

/** Three answers from one pass. Every `rows` list is capped; the totals are not. */
export interface CheckReport {
  checked: number
  hashed: number
  total: number
  expected: number
  withDigest: number
  deep: boolean
  stopped: boolean
  systemic: boolean
  at: string
  broken: { total: number; titles: number; rows: BrokenRow[] }
  leftovers: { files: number; bytes: number; titles: number; rows: LeftoverRow[] }
  duplicates: { sets: number; bytes: number; groups: DupGroup[] }
  gaps: { titles: number; rows: GapRow[] }
}

/** One operation over the vault: when it ran, how long, and what came of it. */
export interface HistoryEntry {
  op: string
  at: string
  seconds: number
  outcome: string
  stopped: boolean
}

export interface VaultHealth {
  history: HistoryEntry[]
  lastCheck: CheckReport | null
}

export interface Gap {
  titleId: string
  title: string
  lang: string
  group: string
  missing: number[]
}

export type PastKind = 'downloads' | 'imports' | 'jobs'
// everything, what is older than a month, or what failed or was stopped
export type PastWhat = 'all' | 'old' | 'failed'

export interface ArmInfo {
  titleId: string
  num: string
  lang: string
  group: string
  // the entry is named after the file the download arrives as: beside `num`
  // (its title) when one is given, as the label itself when not
  fileName?: boolean
}

export interface DownloadItem {
  id: string
  titleId: string
  num: string
  lang: string
  group: string
  filename: string
  fileUrl: string
  pageUrl: string
  received: number
  total: number
  // interrupted = stopped with its place kept, and resumable
  state: 'downloading' | 'done' | 'failed' | 'interrupted'
  error: string
  loose: boolean // nobody armed it: it goes to the library's downloads folder
  speed: number  // bytes a second; 0 while it is not moving
  resume?: {
    path: string; urlChain: string[]; offset: number; total: number
    eTag: string; lastModified: string
  } | null
}

export interface DownloadsState {
  armed: ArmInfo | null
  items: DownloadItem[]
}
