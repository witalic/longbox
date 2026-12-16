// Domain types shared across the UI. These mirror the backend's camelCase DTOs
// (backend/app/library/models.py, backend/app/scraper/models.py); the data
// itself is fetched via api.ts.

// type/status are OPEN vocabularies stored LOWERCASE (custom values can't fork
// on case); the UI capitalizes at display time. Capture maps known synonyms
// onto the canonical values first.
export type MediaType = string
export type Status = string
// Only STATUS gets a starting vocabulary. Type does not: a suggestion list of
// five words the library has never seen is how a vault ends up with `comic` and
// `comics` and one title under each — the type picker offers what is in the
// vault and nothing else.
export const DEFAULT_STATUSES = ['ongoing', 'completed', 'paused']
export type ReadState = 'read' | 'reading' | 'unread'
export type Origin = 'auto' | 'manual'

export interface Flags { adult: boolean; ai: boolean; censored: boolean }
// `flags` is the one field whose values are named switches rather than text.
export const FLAG_DEFS = [
  { key: 'adult', label: '18+', color: 'var(--adult)' },
  { key: 'ai', label: 'AI', color: 'var(--ai)' },
  { key: 'censored', label: 'Censored', color: 'var(--cens)' },
] as const
export type FlagKey = (typeof FLAG_DEFS)[number]['key']
// a flag as it is shown: by its label, not the name it is stored under
export const FLAG_LABEL: Record<string, string> = Object.fromEntries(FLAG_DEFS.map((f) => [f.key, f.label]))
export interface SourceRef { domain: string; url: string }

export interface FieldProvenance {
  origin: Origin
  url?: string
  recipeVersion?: number
}
export type Provenance = Record<string, FieldProvenance>

// One scraped chapter row — one row per translation. `id` is the dedup key for
// accumulative capture and the future on-disk file name; it is not editable.
export interface ChapterRow {
  id: string
  num: string
  title: string
  url: string
  lang: string
  group: string
  date: string
  // the part of the work it belongs to (a volume, a season, a year) — the title
  // page groups by it; it is never part of the entry's identity
  section: string
}
// The two stills an episode can carry — one frame for a tile, a grid of them
// for a preview. Both are cut in the same pass and kept in the vault.
export type FrameKind = 'poster' | 'sheet'

// One of an episode's subtitle tracks, stored as WebVTT beside it.
export interface Subtitle {
  id: string
  lang: string
  label: string
  default: boolean  // the track the player starts with
  origName: string  // the file it was made from
  format: string    // what that file was: srt / vtt / ass / ssa
  v: string         // what its URL is cached under
}

// A file in the library's downloads folder — what came with nothing armed.
export interface LooseFile {
  name: string
  kind: 'subtitle' | 'archive' | 'image' | 'video' | 'file' // 'file': kept, but no entry takes it
  size: number
  at: string        // when it arrived (ISO)
  fileUrl: string
  pageUrl: string
  lang: string      // a subtitle's language, read off its name
}

export interface Chapter extends ChapterRow {
  read: ReadState
  dl: boolean       // a downloaded archive exists in the vault
  pages: number     // image pages inside it (0 for non-zip archives)
  dlSource: string  // the page the DOWNLOAD came from (independent of meta.source), never the file's
  dlAt: string      // when it was downloaded (ISO, from the sidecar)
  v: string         // media version — page/video URLs are cached under it
  kind: 'pages' | 'video' // a zip of images, or the episode file itself
  duration: number  // seconds (video only), learned from the player
  playable: boolean // the window plays it: as stored, or through its playable copy
  playableCopy: boolean // a playable copy stands in for it (design/playable-copies.md)
  copyEncoded: boolean  // and its picture was made anew, not carried over
  container: string // mp4 / mkv / avi … — named in the list when it cannot play
  position: number  // where it was left: seconds into an episode, a chapter's page
  seen: string      // when it was last opened (ISO), '' for never
  codec: string     // h264 / hevc / av1 … — what the PLAYED file holds
  audio: string     // opus / aac / ac3 … — read from an mkv's tracks or a copy, '' elsewhere
  faststart: boolean // its index sits before the media, so playback starts at once
  poster: boolean   // the one frame a tile wears is cut and stored
  sheet: string     // the geometry of the stored contact grid, '' when none
  stills: string    // the version those two are cached under (NOT the media's)
  subtitles: Subtitle[] // an episode's subtitle tracks (design/subtitles.md)
  // The name the file ARRIVED under. The vault renames every stored file to the
  // chapter's id, so this is the only record of what it was called at its source.
  origName: string
}

// The metadata layer of a title — exactly what a draft edits and a commit writes.
export interface TitleMeta {
  title: string
  alt: string
  authors: string[]
  characters: string[]
  studio: string[]
  type: MediaType
  status: Status
  year: string
  genres: string[]
  tags: string[]
  flags: Flags
  desc: string
  coverSource: string
  source: SourceRef
  // chapter display order: 'auto' = smart by number; 'manual' = as arranged
  chapterOrder: string
  custom: Record<string, string | string[]>
}

// How many covers a title may store. The VAULT enforces it (it runs out of
// slots and says so); this is only so the strip can stop offering "add another"
// at the same number rather than after a refused request.
export const MAX_COVERS = 8

// What a list shows of a title — the library, a value page, a picker — and
// never its chapters: the library is listed as cards, a title opened whole. A
// Title IS a card, so every title the window receives refreshes its card.
export interface TitleCard {
  id: string
  title: string
  alt: string
  authors: string[]
  year: string
  type: MediaType
  status: Status
  genres: string[]
  tags: string[]
  flags: Flags
  source: SourceRef
  // What a tile SHOWS, in rotation order: the title's own covers, or — when it
  // has none — stand-ins the backend cut from its own media.
  covers: string[]
  cover: string      // the first of those; '' only when there is nothing at all
  ownCovers: string[] // the covers actually STORED; the editor manages exactly these
  fav: boolean
  rating: number
  unread: number
  chapterCount: number
  pageCount: number  // the pages of every downloaded chapter
  chapterLangs: string[]  // every language and group its chapters came in
  chapterGroups: string[]
  // what a tile with no cover of its own may wear: its first downloaded
  // entries — a page, or an episode whose frame is cut or can be
  standIns: Chapter[]
  // moves with every write of the title: what the window holds of it, whole,
  // is current while its rev is
  rev: number
}

// The flat wire DTO (meta + user layer + derived), as served by the backend.
export interface Title extends TitleMeta, TitleCard {
  // how the reader shows THIS title — empty until it was first adjusted. Read
  // field by field: it comes from a file a person may have edited by hand.
  reader: Partial<ReaderPrefs>
  provenance: Provenance
  chapters: Chapter[]
}

export interface ReaderPrefs {
  mode: 'pages' | 'strip'
  fit: 'height' | 'width' | 'custom'
  width: number   // px, for the custom fit
  margins: number // px around the page
}

// A stored number as one the app can use: anything that is not a number reads
// as the fallback, anything out of range as the nearest bound.
function boundedNumber(v: unknown, lo: number, hi: number, fallback: number): number {
  const n = Number(v)
  return Number.isFinite(n) ? Math.min(hi, Math.max(lo, n)) : fallback
}

// Reader settings from wherever they were kept, as the nearest thing the reader
// can draw — the same bounds the vault enforces on a write.
export function readerPrefsOf(p: Record<string, unknown>): ReaderPrefs {
  return {
    mode: p.mode === 'strip' ? 'strip' : 'pages',
    fit: p.fit === 'width' || p.fit === 'custom' ? p.fit : 'height',
    width: Math.round(boundedNumber(p.width ?? 720, 480, 1400, 720)),
    margins: Math.round(boundedNumber(p.margins ?? 0, 0, 200, 0)),
  }
}

// What page capture accepts as a PAGE among the images its selector matches: a
// selector wide enough to catch every page also catches the reader's icons and
// ads, so a match must be past an absolute floor and not much narrower than
// the widest match on the same view. Kept in the vault, beside the recipes.
export interface PageFilter {
  minPx: number      // an image smaller than this in either dimension is furniture
  widthRatio: number // …and it must be at least this share of the widest match
}
export const PAGE_FILTER_DEFAULTS: PageFilter = { minPx: 200, widthRatio: 0.5 }

export function pageFilterOf(p: Record<string, unknown>): PageFilter {
  return {
    minPx: Math.round(boundedNumber(p.minPx, 0, 2000, PAGE_FILTER_DEFAULTS.minPx)),
    widthRatio: boundedNumber(p.widthRatio, 0, 1, PAGE_FILTER_DEFAULTS.widthRatio),
  }
}

export interface DraftCommit {
  meta: TitleMeta
  provenance: Provenance
  chapters: ChapterRow[]
}

// ---- Watch (design/watch.md) ----
// One entry as a feed lists it: the entry as its title shows it, and whose it is.
export interface EntryCard extends Chapter {
  titleId: string
  order: number // its place in its title's order
}
// a card in a feed, and why it is there; `series` — it stands for its whole series
// `tiny`: the entry's picture in a few hundred bytes (base64 WebP), until its file is read
export interface WatchItem { entry: EntryCard; why?: string; series?: boolean; tiny?: string }
export interface WatchFeed {
  items: WatchItem[]
  titles: TitleCard[] // the titles the items belong to
  next: string        // where the next page starts; '' — there is none
  value?: { field: string; value: string; n: number } | null // a search's best-matching value
  works?: number   // a value's page, on its first: how many works hold it…
  entries?: number // …and how many entries they have
  of?: { field: string; value: string } | null // what its maker made: whose the list is
}
export interface WatchChips { types: { v: string; n: number }[]; values: { field: string; value: string }[] }
export interface WatchSuggest {
  values: { field: string; value: string; n: number }[]
  series: { id: string; title: string; type: string }[]
  recent: string[]
}
export type WatchKind = '' | 'video' | 'pages' | 'set'

export interface UserPatch {
  fav?: boolean
  rating?: number
  read?: Record<string, ReadState>
  position?: Record<string, number> // chapter id → seconds into an episode, a chapter's page
  seen?: string[]                   // the chapters opened now: the vault stamps the time
  reader?: ReaderPrefs
}

// How the title page lays out a title's entries (design/contents-views-mockup.html):
// rows, a column of cards beside the pane, cards across the whole width, or
// every page of every entry as one wall.
export type ContentsView = 'list' | 'tiles' | 'wall' | 'pages'

export interface AuthorWork { id: string; title: string; cover: string }

// ---- value pages (design/value-pages.md) ----

export interface PageLink { url: string; label: string }
export interface PageWork { id: string; title: string; cover: string; rating: number }
export interface PageNeighbour { field: string; value: string; n: number }
export interface PageRuleNote {
  id: string
  n: number
  kind: 'spelling' | 'renames' | 'removes' | 'moves' | 'implies' | 'impliedBy'
  field: string
  values: string[]
  target: string
  targetField: string
  domains: string[]
  enabled: boolean
}
export interface ValuePage {
  field: string
  vocab: string
  kind: string
  value: string
  key: string
  stored: boolean
  desc: string
  links: PageLink[]
  image: string
  titles: number
  chapters: number
  read: number
  rated: number
  rating: number
  works: PageWork[]
  groups: { label: string; items: PageNeighbour[] }[]
  sources: { source: string; typed: boolean; n: number }[]
  rules: PageRuleNote[]
  rulesError: string
  spellings: string[]
  held: Record<string, number>
  fav: boolean | null
  personId: string
}
export interface ValuePeek { field: string; kind: string; value: string; excerpt: string; titles: number; covers: string[] }
export interface StoredPage { key: string; value: string; excerpt: string; image: string; held: boolean }

// The sites a link names itself after: what a person is followed on, and where
// a word is looked up. Anything else shows its host.
const SITES: Record<string, { name: string; mark: string; color: string }> = {
  'x.com': { name: 'X', mark: 'X', color: '#111' },
  'twitter.com': { name: 'X', mark: 'X', color: '#111' },
  'pixiv.net': { name: 'pixiv', mark: 'P', color: '#0096fa' },
  'fanbox.cc': { name: 'FANBOX', mark: 'F', color: '#2f5ea8' },
  'patreon.com': { name: 'Patreon', mark: 'P', color: '#e85b46' },
  'ko-fi.com': { name: 'Ko-fi', mark: 'K', color: '#29abe0' },
  'booth.pm': { name: 'BOOTH', mark: 'B', color: '#fc4d50' },
  'skeb.jp': { name: 'Skeb', mark: 'S', color: '#28837f' },
  'instagram.com': { name: 'Instagram', mark: 'I', color: '#c13584' },
  'bsky.app': { name: 'Bluesky', mark: 'B', color: '#1185fe' },
  'tumblr.com': { name: 'Tumblr', mark: 't', color: '#36465d' },
  'deviantart.com': { name: 'DeviantArt', mark: 'D', color: '#05cc47' },
  'artstation.com': { name: 'ArtStation', mark: 'A', color: '#13aff0' },
  'youtube.com': { name: 'YouTube', mark: '▶', color: '#e62117' },
  'wikipedia.org': { name: 'Wikipedia', mark: 'W', color: '#5b5f69' },
  'tvtropes.org': { name: 'TV Tropes', mark: 'T', color: '#2f6fb6' },
  'mangaupdates.com': { name: 'MangaUpdates', mark: 'M', color: '#f78f1e' },
  'anilist.co': { name: 'AniList', mark: 'A', color: '#02a9ff' },
  'myanimelist.net': { name: 'MyAnimeList', mark: 'M', color: '#2e51a2' },
}
export function siteOf(url: string): { host: string; name: string; mark: string; color: string } {
  const host = hostOf(url)
  const known = Object.entries(SITES).find(([h]) => host === h || host.endsWith('.' + h))?.[1]
  return { host, name: known?.name ?? host, mark: known?.mark ?? (host[0] ?? '?').toUpperCase(),
           color: known?.color ?? '#5b5f69' }
}
// The label a pasted link starts with: an X account reads as its handle.
export function linkLabel(url: string): string {
  const s = siteOf(url)
  if (s.name === 'X') {
    try {
      const handle = new URL(url).pathname.split('/').filter(Boolean)[0]
      if (handle) return '@' + handle
    } catch { /* not a URL */ }
  }
  return s.name
}
// `added`: when it was saved (ISO) — stamped by the sidecar, '' for a link from before that was kept;
// `folder`: the folder of its site it is in, '' for none
export interface Bookmark { name: string; url: string; added?: string; folder?: string }
// a link on a value's page — `value` as the page was written — and the edits
// that put links on pages, take them off, or make them follow a saved link,
// each by the address the page holds
export interface PageLinkOn { field: string; value: string; url: string; label: string }
export interface PageLinkEdits {
  add?: PageLinkOn[]
  remove?: Omit<PageLinkOn, 'label'>[]
  relink?: (Omit<PageLinkOn, 'label'> & { to: PageLink })[]
}

// ---- metadata management (design/metadata-management.md) ----

// Which titles an operation may touch: exactly these ids, or what the library
// shows under its filters (the same query `api.library` takes).
export interface MetaScope {
  ids?: string[] | null
  search?: string
  progress?: string
  fav?: boolean
  min_rating?: number
  f?: string[]
  nf?: string[]
}
export type MetaShape = 'list' | 'single' | 'flags' | 'chapter'
export interface MetaField {
  id: string; label: string; kind: 'title' | 'chapter'; shape: MetaShape
  type: string; builtin: boolean; distinct: number
}
export interface MetaValue {
  value: string
  titles: number
  typed: number    // how many of those titles hold it because the owner typed it
  rule: number     // the position of the rule that already handles it (0 = none)
  ruleText: string // what that rule makes of it
  page: boolean    // something is written on its page
}
// What a selection holds, field by field: how many titles hold anything in the
// field, and each value with how many hold it.
export interface MetaHeld {
  inScope: number
  fields: Record<string, { titles: number; values: { value: string; titles: number }[] }>
}
export type MetaActionKind = 'rename' | 'remove' | 'move' | 'add' | 'set' | 'clear' | 'replace'
export interface MetaAction {
  kind: MetaActionKind
  field: string
  values?: string[]
  to?: string
  toField?: string
  find?: string
}
export interface MetaSample { titleId: string; title: string; field: string; before: string; after: string }
export interface MetaPreview {
  inScope: number
  titles: number        // titles that change
  manual: number        // changed values the owner typed
  auto: number          // changed values that came from capture
  conflicts: number     // titles where a move found its one slot taken
  shelfMoves: number
  shelfRename: string[] // [old, new] when a whole shelf is renamed at once
  chapterTwins: number
  untouched: number     // titles already holding the rename's target
  sample: MetaSample[]
}
export interface MetaRun {
  id: number; at: string; summary: string; scope: Record<string, unknown>
  titles: number; seconds: number; stopped: boolean; revertedAt: string
}
export type RuleAction = 'rename' | 'remove' | 'move' | 'add'
export interface Rule {
  id: string
  enabled: boolean
  field: string
  match: string[]
  action: RuleAction
  to: string
  toField: string
  domains: string[]
}
export interface RuleStats { fired: number; last: string }
export type FieldValues = Record<string, string | string[]>
export interface RuleApply { values: FieldValues; fired: { rule: string; n: number; field: string }[] }

// Titles grouped by ONE value of ONE list field. People are this plus the one
// thing only they have (a favourite mark) — not a separate shape.
export interface BrowseGroup {
  id: string
  field: string
  value: string
  works: AuthorWork[]
  titles: number
  chapters: number
  topTags: string[]
  fav: boolean
  // what the owner wrote on the value's page (design/value-pages.md)
  described: boolean
  excerpt: string
  image: string
}

export interface Source {
  id: string
  domain: string
  homepage: string
  titles: number
  hasRecipe: boolean
  recipeVer: number
  fields: string[] // recipe field names mapped for this domain
  group: string    // the user's grouping; '' = ungrouped
  bookmarks: Bookmark[]
  folders: string[] // the folders its links are kept in, in the user's order
  saveTo: string    // the folder a page was last saved into; '' = none
  frozen: boolean  // still listed here, kept out of the browser's rail
}
// What can be changed of a site: only what is sent changes, a list goes whole.
export type SitePrefs = Partial<Pick<Source, 'group' | 'bookmarks' | 'folders' | 'saveTo' | 'frozen' | 'homepage'>>
// Several sites, the groups and the order of sites, changed in one write.
export interface SourceLayer { sites?: Record<string, SitePrefs>; groups?: string[]; order?: string[] }

// A site's links as they are drawn everywhere: its folders in order, each with
// its links — an empty one too — then, under '', the ones in no folder.
export function linksByFolder(s: Source): { folder: string; links: Bookmark[] }[] {
  return [...s.folders, ''].map((folder) => ({ folder, links: s.bookmarks.filter((b) => (b.folder || '') === folder) }))
}

export interface FacetValue { v: string; n: number }
// What a metadata field is, as the backend describes it (library/fields.py).
// The UI renders from THIS — never from a list of field names of its own.
export interface FieldDef {
  id: string
  label: string
  type: 'text' | 'description' | 'number' | 'list' | 'date'
  // 'cover' and 'flags' are the two bespoke rows: they have a label, a body and
  // a place in the order like any field, but their body is not a value control
  control: 'line' | 'multiline' | 'vocab' | 'chips' | 'number' | 'date' | 'toggle'
    | 'cover' | 'flags'
  builtin: boolean
  required: boolean
  editable: boolean
  facet: boolean
  placeholder: string
  group: string // which block of the editor draws it
}

// An editor draws fields in BLOCKS, in the registry's order, because a flat run
// of fifteen fields is unreadable — you cannot tell where "who made it" ends and
// "what it is about" begins. Which block a field belongs to is the registry's
// answer (library/fields.py), not a list of names kept here.
const GROUP_LABEL: Record<string, string> = {
  identity: 'IDENTITY', about: 'WHAT IT IS', people: 'WHO MADE IT',
  topics: 'TOPICS', yours: 'YOUR FIELDS',
}
export interface FieldBlock { key: string; label: string; rows: FieldDef[] }
export function fieldBlocks(rows: FieldDef[]): FieldBlock[] {
  // Bucketed by GROUP, not by adjacency: where a field sits in the registry is
  // about capture order, and a field whose group differs from its neighbours
  // would otherwise split its block in two.
  const out: FieldBlock[] = []
  const byKey = new Map<string, FieldBlock>()
  for (const f of rows) {
    const key = f.group || 'yours'
    let block = byKey.get(key)
    if (!block) {
      block = { key, label: GROUP_LABEL[key] ?? key.toUpperCase(), rows: [] }
      byKey.set(key, block)
      out.push(block)
    }
    block.rows.push(f)
  }
  return out
}

// Facet counts keyed by field id.
export type Facets = Record<string, FacetValue[]>

// How a list of titles is ordered — the library's, and a value page's works
export const TITLE_SORTS: { v: string; l: string }[] = [
  { v: 'updated', l: 'Recently updated' }, { v: 'title', l: 'Title A–Z' },
  { v: 'rating', l: 'My rating' }, { v: 'unread', l: 'Unread count' },
]

export function emptyFacets(): Facets {
  return {}
}

export function faviconFor(domain: string): string {
  return `https://www.google.com/s2/favicons?domain=${encodeURIComponent(domain)}&sz=64`
}

// ---- recipe v2 (mirrors backend/app/scraper/models.py) ----
// A field's extractor is an ORDERED list of candidates tried against the
// rendered DOM: the picked CSS selector first, then generated fallbacks, then
// page metadata (og:/JSON-LD).
export type CandidateKind = 'css' | 'anchor' | 'meta'
export interface Candidate {
  kind: CandidateKind
  selector: string      // css → a selector; anchor → a row-label text whose
                        // sibling holds the value; meta → a metadata key ("og:title")
  attr?: string | null  // attribute to read (src/href/content); null → text
  note?: string         // "picked" | "label" | "structural" | "fallback"
}
export interface FieldRule {
  mode: 'single' | 'list'
  index?: number
  lower?: boolean
  stripCounts?: boolean
  join?: string // what separates several matches inside a one-value field
  candidates: Candidate[]
}
export interface ChapterRule {
  item: string
  id?: FieldRule | null
  num?: FieldRule | null
  title?: FieldRule | null
  url?: FieldRule | null
  lang?: FieldRule | null
  group?: FieldRule | null
  date?: FieldRule | null
}
export interface Recipe {
  domain: string
  version: number
  fields: Record<string, FieldRule>
  chapters?: ChapterRule | null
  // registry field ids this source does not offer (a fact about the SITE)
  hidden?: string[]
}

const STATUS_COLOR: Record<string, string> = {
  ongoing: 'var(--good)',
  completed: 'var(--accent)',
  paused: 'var(--warn)',
}
export function statusColor(status: string): string {
  return STATUS_COLOR[status.toLowerCase()] ?? 'var(--tx3)' // custom → neutral
}

// type/status start EMPTY on purpose: no built-in value is ever auto-substituted
// — a fresh draft gets only the remembered last choice (draft.ts), or nothing.
// An empty meta layer. The FIELDS come from the served registry, so one added
// there is carried without a change here; the spine is named, because it is not
// a field with a value but structure the app has logic for.
export function blankMeta(fields: FieldDef[]): TitleMeta {
  return { ...valuesOf({}, fields), ...SPINE() } as unknown as TitleMeta
}

function SPINE() {
  return {
    flags: { adult: false, ai: false, censored: false },
    coverSource: '', source: { domain: '', url: '' }, chapterOrder: 'auto', custom: {},
  }
}

// Field values copied off a bag, one entry per registry field, each an empty
// value of the right shape when the bag has none.
function valuesOf(bag: Record<string, unknown>, fields: FieldDef[]): Record<string, unknown> {
  const custom = (bag.custom ?? {}) as Record<string, unknown>
  const out: Record<string, unknown> = {}
  for (const f of fields) {
    if (!f.editable || f.control === 'cover' || f.control === 'flags') continue
    // A user-defined value is stored under `custom` but edited like any other:
    // the draft carries every field flat, and commit puts it back (draft.ts).
    const v = f.builtin ? bag[f.id] : custom[f.id]
    // Numbers and dates are edited and stored as text, exactly like `year`:
    // an unset number must stay unset, and 0 is a value somebody may mean.
    if (f.type === 'list') out[f.id] = Array.isArray(v) ? [...v] : []
    else out[f.id] = typeof v === 'string' ? v : ''
  }
  return out
}

/** What a title holds in one field, built-in or user-defined.
 *
 * A user-defined value lives under `custom` while a built-in is a property of
 * its own — every screen that shows a field needs the same two-line answer, so
 * it lives here rather than in whichever screen asked first. */
export function fieldValue(t: Title, f: FieldDef): string | string[] {
  const v = f.builtin
    ? (t as unknown as Record<string, unknown>)[f.id]
    : (t.custom ?? {})[f.id]
  if (Array.isArray(v)) return v.filter(Boolean) as string[]
  return typeof v === 'string' ? v : ''
}

// What a record IS, in one line after `lead` (its type, its year): where it was
// captured from and how much of it is already here.
export function recordLine(t: TitleCard, lead: string): string {
  const n = t.chapterCount
  return [lead, t.source.domain || 'no source', n ? `${n} ${n === 1 ? 'entry' : 'entries'}` : 'empty']
    .filter(Boolean).join(' · ')
}

export function hasValue(t: Title, f: FieldDef): boolean {
  const v = fieldValue(t, f)
  return Array.isArray(v) ? v.length > 0 : !!v.trim()
}

// ---- presentation helpers ----

const GRADS = [
  'linear-gradient(150deg,#20303a,#2b4150 55%,#1a2730)',
  'linear-gradient(150deg,#3a2530,#512b3a 55%,#331b24)',
  'linear-gradient(150deg,#233a2f,#2d5142 55%,#1a3327)',
  'linear-gradient(150deg,#2f2a3a,#433a58 55%,#241f31)',
  'linear-gradient(150deg,#3a341f,#524829 55%,#332d17)',
  'linear-gradient(150deg,#2b2140,#3a2b52 55%,#241b33)',
]

function hashOf(key: string): number {
  let h = 5381
  for (let i = 0; i < key.length; i++) h = ((h << 5) + h + key.charCodeAt(i)) | 0
  return Math.abs(h)
}

// Deterministic placeholder gradient for a mark with no picture of its own (a
// tab's title, a value's face) — presentation only, derived from its key (the
// vault stores no styling).
export function hueFor(key: string): string {
  return GRADS[hashOf(key) % GRADS.length]
}

// A person's colour: one per name, the same wherever the name is drawn (Avatar).
export function nameColor(name: string): string {
  return `hsl(${hashOf(name) % 360} 32% 40%)`
}

export function initials(name: string): string {
  return name.split(/\s+/).filter(Boolean).map((w) => w[0]).join('').slice(0, 2).toUpperCase() || '?'
}

// Smart chapter ordering: numeric numbers ascending ("2" < "10", "5.5" between
// 5 and 6), non-numeric ones ("Extra") after, alphabetically.
export function compareChapterNums(a: string, b: string): number {
  const ma = /^\s*(\d+(?:[.,]\d+)?)/.exec(a)
  const mb = /^\s*(\d+(?:[.,]\d+)?)/.exec(b)
  if (ma && mb) return parseFloat(ma[1].replace(',', '.')) - parseFloat(mb[1].replace(',', '.'))
  if (ma) return -1
  if (mb) return 1
  return a.trim().toLowerCase().localeCompare(b.trim().toLowerCase())
}

// A sized cover variant — the backend serves a cached LANCZOS downscale, so
// grids never decode (or blurrily GPU-scale) multi-MB originals. Pick w ≈ 2×
// the CSS width so DPR-2 screens stay crisp.
// ---- title matching -------------------------------------------------------
//
// Two records are the same work far more often than they are spelled the same:
// a page says "Onee-chan Gets Carried Away", the library holds it with a ♡ in
// the name and the romaji only in an alt. So a comparison drops what casing and
// punctuation can differ by, and scores the remainder by the words shared —
// with a containment pass, because a page title is usually the library title
// plus a subtitle ("… The Animation").
const NOT_WORD = /[^\p{L}\p{N}]+/gu

export function titleKey(s: string): string {
  return s.toLowerCase().normalize('NFKD').replace(NOT_WORD, ' ').trim()
}

export function altNames(alt: string): string[] {
  // alt titles are ONE field holding several names — the separator is whatever
  // the capture joined them with (see normalize.ts) or whatever a human typed
  return alt.split(/[|·/;]|\s{2,}/).map((s) => s.trim()).filter(Boolean)
}

export function titleSimilarity(a: string, b: string): number {
  const ka = titleKey(a)
  const kb = titleKey(b)
  if (!ka || !kb) return 0
  if (ka === kb) return 1
  const wa = new Set(ka.split(' ').filter((w) => w.length > 1))
  const wb = new Set(kb.split(' ').filter((w) => w.length > 1))
  if (!wa.size || !wb.size) return 0
  let shared = 0
  for (const w of wa) if (wb.has(w)) shared++
  const dice = (2 * shared) / (wa.size + wb.size) // shared words, both ways
  const inside = ka.includes(kb) || kb.includes(ka) ? 0.85 : 0
  return Math.max(dice, inside)
}

export interface TitleMatch { t: TitleCard; score: number }

/** The library records a name may already belong to — alts included. */
export function matchTitles(name: string, titles: TitleCard[], min = 0.5, limit = 6): TitleMatch[] {
  if (!name.trim()) return []
  const out: TitleMatch[] = []
  for (const t of titles) {
    let best = 0
    for (const n of [t.title, ...altNames(t.alt)]) {
      best = Math.max(best, titleSimilarity(name, n))
      if (best === 1) break
    }
    if (best >= min) out.push({ t, score: best })
  }
  return out.sort((a, b) => b.score - a.score || a.t.title.localeCompare(b.t.title)).slice(0, limit)
}

// A cover (or a value's image), downscaled to w, filling its box on the
// stand-in. Nothing at all when there is none: a .cover then shows its own
// stand-in, and a .cover.none says there is no art.
export function coverStyle(cover: string, w: number) {
  return cover ? { background: `var(--stand-in) url("${coverAt(cover, w)}") center / cover no-repeat` } : {}
}

// The site a URL belongs to, as a human names it. One of the two copies
// returned the whole URL when it could not be parsed, the other an empty
// string; a caller could not know which it had.
export function hostOf(url: string): string {
  try { return new URL(url).hostname.replace(/^www\./, '') } catch { return '' }
}

// An address as a person reads it, as Chrome's bar shows one: the letters of
// any alphabet in its path, query and anchor, not their %-escapes. What would
// change the address or hide a part of it stays escaped: every ASCII escape (a
// space, a slash, a %), what is invisible or turns the text's direction, and
// the lookalikes of / ? #. The host is left as the address has it, so a name
// made of lookalike letters is not dressed up as the one it imitates.
const KEPT_ESCAPED = /[\p{Cc}\p{Cf}\p{Co}\p{Cn}\p{Z}\p{Default_Ignorable_Code_Point}\u2044\u2215\u29F8\uFF03\uFF0F\uFF1F]/u
export function readableUrl(url: string): string {
  const at = /^[a-z][a-z\d+.-]*:\/\/[^/?#]*/i.exec(url)?.[0].length ?? 0
  return url.slice(0, at) + url.slice(at).replace(/(?:%[89a-f][\da-f])+/gi, (run) => {
    let text: string
    try { text = decodeURIComponent(run) } catch { return run } // not UTF-8: as it is
    return [...text].map((ch) => (KEPT_ESCAPED.test(ch) ? encodeURIComponent(ch) : ch)).join('')
  })
}

// What makes two addresses the same one, whatever the slash or the anchor — but
// a site that routes by its anchor (#/…) has a page at each.
export function addressKey(url: string): string {
  try {
    const u = new URL(url)
    const route = /^#!?\//.test(u.hash) ? u.hash : ''
    return `${u.protocol}//${u.host.toLowerCase()}${u.pathname.replace(/\/+$/, '')}${u.search}${route}`
  } catch { return url.trim() }
}

// An address as it is — host and port, `www.` kept: where a login was saved.
export function addressOf(url: string): string {
  try { return new URL(url).host } catch { return '' }
}

// A drag-and-drop reorder: the row at `from` lands where `to` currently is, and
// a `to` outside the list means the end. Written once because three views were
// each getting the "dragging downwards shifts the target" adjustment right (or
// not) on their own.
export function movedBefore<T>(rows: readonly T[], from: number, to: number): T[] {
  const out = [...rows]
  if (from < 0 || from >= out.length) return out
  const [moved] = out.splice(from, 1)
  const at = to < 0 || to > out.length ? out.length : to > from ? to - 1 : to
  out.splice(at, 0, moved)
  return out
}

export function coverAt(cover: string, w: number): string {
  return cover ? `${cover}${cover.includes('?') ? '&' : '?'}w=${w}` : ''
}

// Read-state dot colors — one palette for the title page and the reader.
export const READ_COLOR: Record<ReadState, string> = {
  read: 'var(--good)', reading: 'var(--warn)', unread: 'var(--tx3)',
}

// A chapter row's IDENTITY: label + language + group, compared the way the
// backend compares it. Every "does this entry already exist?" check goes
// through here so the answer can't differ between the dock and the title page.
export interface ChapterIdentity { num: string; lang: string; group: string }
export function sameChapter(a: ChapterIdentity, b: ChapterIdentity): boolean {
  const norm = (s: string) => (s || '').trim().toLowerCase()
  return norm(a.num) === norm(b.num) && norm(a.lang) === norm(b.lang) && norm(a.group) === norm(b.group)
}

// "two hours ago" answers the question a timestamp only implies. An ISO string
// or epoch milliseconds; '' when there is no time.
export function ago(when: string | number): string {
  const then = typeof when === 'number' ? when : Date.parse(when)
  if (!then) return ''
  const s = Math.max(0, (Date.now() - then) / 1000)
  if (s < 90) return 'just now'
  if (s < 5400) return `${Math.round(s / 60)} min ago`
  if (s < 172800) return `${Math.round(s / 3600)} h ago`
  return `${Math.round(s / 86400)} days ago`
}

// A day, whole: "7 Dec 2026" — or "earlier", for what was not dated.
export function dayOf(iso?: string): string {
  const d = new Date(iso || NaN)
  return Number.isNaN(d.getTime()) ? 'earlier'
    : d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
}

// A size, as a human reads it: GB, MB, or KB for anything smaller.
export function bytes(n: number): string {
  if (n >= 1073741824) return `${(n / 1073741824).toFixed(1)} GB`
  if (n >= 1048576) return `${(n / 1048576).toFixed(1)} MB`
  return `${Math.max(n > 0 ? 1 : 0, Math.round(n / 1024))} KB`
}

// How fast bytes go.
export const rate = (perSecond: number): string => `${bytes(perSecond)}/s`

// A stretch of time, in words: "9 s", "1 min 46 s", "2 h 5 min". `rough` leaves
// the seconds out past a minute — what is still to come is a guess anyway.
export function stretch(seconds: number, rough = false): string {
  const s = Math.max(1, Math.round(seconds))
  if (s < 60) return `${s} s`
  const m = Math.floor(s / 60)
  if (s < 3600) return rough ? `${Math.round(s / 60)} min` : `${m} min${s % 60 ? ` ${s % 60} s` : ''}`
  return `${Math.floor(m / 60)} h${m % 60 ? ` ${m % 60} min` : ''}`
}

// When something happened, for a list: the time alone today, the day with it before.
export function whenAt(iso: string): string {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  const now = new Date()
  const time = d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  if (d.toDateString() === now.toDateString()) return time
  const day = d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })
  return d.getFullYear() === now.getFullYear() ? `${day} ${time}` : `${day} ${d.getFullYear()}`
}

// Running time, as a human reads it.
export function formatDuration(seconds: number): string {
  if (!seconds || !Number.isFinite(seconds)) return ''
  const s = Math.floor(seconds % 60), m = Math.floor(seconds / 60) % 60, h = Math.floor(seconds / 3600)
  return h ? `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
    : `${m}:${String(s).padStart(2, '0')}`
}

// An episode counts as watched at its last minute, as a chapter counts at its
// last page (design/watch.md, D7). A short one has no minute to spare, so its
// tail is a tenth of it: a clip is not watched the moment it starts.
const WATCHED_TAIL_SECONDS = 60
export function watchedAt(duration: number): number {
  if (!(duration > 0) || !Number.isFinite(duration)) return Infinity
  return duration - Math.min(WATCHED_TAIL_SECONDS, duration / 10)
}

// What a chapter's media can be, as the file pickers and the drop handler see
// it. The vault decides by the same extensions (backend: media.VIDEO_EXTS),
// and refuses anything whose bytes disagree with its name.
export const ARCHIVE_RE = /\.(zip|cbz|rar|7z)$/i
export const IMAGE_RE = /\.(jpe?g|png|webp|gif|avif|bmp)$/i
export const VIDEO_RE = /\.(mp4|m4v|webm|mkv|mov|avi|ts)$/i
export const MEDIA_ACCEPT = '.zip,.cbz,.rar,.7z,.mp4,.m4v,.webm,.mkv,.mov,.avi,.ts,image/*'
export const FILE_ACCEPT = '.zip,.cbz,.rar,.7z,.mp4,.m4v,.webm,.mkv,.mov,.avi,.ts'

// Whether opening this row shows the human something. A page chapter needs
// pages; an episode needs only its file — asking for `pages` here is what made
// video rows unclickable while the vault held the episode all along.
export function isReadable(c: Chapter): boolean {
  return c.dl && (c.kind === 'video' || c.pages > 0)
}

// What a chapter row shows about its media. A title can hold both kinds, so the
// label has to say WHICH — "12 pg" and "23:41" are the same column.
export function mediaLabel(c: Chapter, empty = ''): string {
  if (!c.dl) return empty
  if (c.kind === 'video') {
    // an episode the app cannot open is named by what it IS: a duration it
    // never measured would be a blank where the reason belongs
    if (!c.playable) return (c.container || 'video').toUpperCase()
    return formatDuration(c.duration) || 'video'
  }
  return c.pages ? `${c.pages} pg` : 'file'
}

// What the media column can say about itself on hover: the name the file arrived
// under (the vault renamed it to the chapter id) and where it came from. Two
// facts, one per line, and nothing at all when it holds neither.
export function mediaTitle(c: Chapter): string {
  return [c.origName, c.dlSource].filter(Boolean).join('\n')
}

// The sites a title's entries were downloaded from, one per site, the one that
// gave the most first — with the page of its latest download, which is what
// naming the site opens. A download with no page of record counts for the site
// its entry links to; a file host is never one of them.
export interface DownloadSite { domain: string; count: number; url: string; at: string }
export function downloadSites(chapters: readonly Chapter[]): DownloadSite[] {
  const by = new Map<string, DownloadSite>()
  for (const c of chapters) {
    const url = c.dl ? c.dlSource || c.url : ''
    const domain = hostOf(url)
    if (!domain) continue
    const site = by.get(domain)
    if (!site) by.set(domain, { domain, count: 1, url, at: c.dlAt })
    else {
      site.count++
      if (c.dlAt > site.at) Object.assign(site, { url, at: c.dlAt })
    }
  }
  return [...by.values()].sort((a, b) => b.count - a.count)
}

// Stored, listed, catalogued — and not openable here. Asked in ONE place so the
// list and the pane can never disagree about it.
export function isUnsupported(c: Chapter): boolean {
  return c.dl && c.kind === 'video' && !c.playable
}

// Why a stored episode has no player — no playable copy has been made of it
// (design/playable-copies.md). Said once here, so the list and the pane cannot
// word it differently.
export function unsupportedTitle(c: Chapter): string {
  const holds = [c.codec, c.audio].filter(Boolean).join(' + ').toUpperCase()
  return `${(c.container || '').toUpperCase() || 'This format'}${holds ? ` with ${holds}` : ''} is not supported`
}
export const UNSUPPORTED_HINT =
  'The file is stored in your vault, but the app cannot play it. MP4, M4V and WebM play, '
  + 'and so does MKV with H.264, VP9 or AV1 video and AAC, Opus, Vorbis, MP3, FLAC or PCM sound.'
// A playable copy being made (design/playable-copies.md) — the sidecar's queue.
export interface CopyJob {
  id: string
  titleId: string
  chapterId: string
  title: string
  label: string // the entry: number · language · name
  state: 'queued' | 'running' | 'failed'
  progress: number // 0…1 while running
  error: string
  encode: boolean // the picture made anew: the window plays the file, but drops frames
}
// What the player says while an episode it cannot show waits for its copy.
export function copyNote(job: CopyJob): string {
  if (job.state === 'failed') return job.error || 'ffmpeg could not convert this file.'
  const what = 'The app cannot play this file as stored, so it is making a copy it can — kept beside '
    + 'the original, which stays as it is.'
  return job.state === 'running' ? `${Math.round(job.progress * 100)}% · ${what}` : `Waiting its turn. ${what}`
}
// What the player says under a picture that drops frames. A picture the window
// decodes can still stutter in it (a file plays as badly in Chrome), and the
// same picture encoded anew plays smoothly — so it is the file, not the machine,
// until the copy made anew is what stutters. `what`: codec and size, as played.
export function stutterNote(c: Pick<Chapter, 'copyEncoded'>, what: string, job: CopyJob | undefined,
  canCopy: boolean): string {
  if (job?.state === 'failed') return `A smooth copy could not be made: ${job.error || 'ffmpeg could not convert this file.'}`
  if (job?.state === 'running') {
    return `Making a smooth copy — ${Math.round(job.progress * 100)}%. It plays in place of this file once made; `
      + 'the file itself stays as it is.'
  }
  if (job) return 'Waiting to make a smooth copy.'
  const named = what || 'this video'
  if (c.copyEncoded) return `Frames are being dropped — this machine is not decoding ${named} fast enough; seeking will be slow too.`
  return `Frames are being dropped — this file's picture (${named}) does not play smoothly in the window`
    + (canCopy ? '; a copy with the picture encoded anew does.' : '.')
}
export function unsupportedNote(c: Chapter): string {
  return `${unsupportedTitle(c)} — ${UNSUPPORTED_HINT}`
}

// The chapter list in READING order: the title's own manual order when it has
// one, natural chapter order otherwise. The title page, the reader and the
// library grid all show the same shelf, so they read it from here.
export function orderedChaptersOf<T extends { num: string }>(
  chapters: T[] | undefined, chapterOrder: string | undefined): T[] {
  const rows = [...(chapters ?? [])]
  if (chapterOrder !== 'manual') rows.sort((a, b) => compareChapterNums(a.num, b.num))
  return rows
}

// The values actually present on a chapter list, as filter options.
export function filterOptions<T>(rows: T[], pick: (row: T) => string): { v: string; l: string }[] {
  return [{ v: 'all', l: 'All' },
    ...[...new Set(rows.map(pick).filter(Boolean))].map((v) => ({ v, l: v }))]
}

// Group chapter-like rows by their label (num), first-seen order kept — the
// shared tree grammar of the title page, the reader sidebar and the dock.
// `apart`: a row without a label is one of its own (Watch's playlist, whose
// unnumbered film is not one entry with every other extra).
export function groupByNum<T extends { num: string }>(rows: T[], apart = false): { num: string; rows: T[] }[] {
  const order: string[] = []
  const by = new Map<string, { num: string; rows: T[] }>()
  rows.forEach((r, i) => {
    const key = apart && !r.num ? `\0${i}` : r.num
    if (!by.has(key)) { by.set(key, { num: r.num, rows: [] }); order.push(key) }
    by.get(key)!.rows.push(r)
  })
  return order.map((key) => by.get(key)!)
}

// The translation of a label to go on in: the language and group of the one
// being read, else its language, else the label's first.
export function translationLike<T extends { lang: string; group: string }>(rows: T[], like?: { lang: string; group: string }): T | undefined {
  return rows.find((c) => c.lang === like?.lang && c.group === like?.group)
    ?? rows.find((c) => c.lang === like?.lang)
    ?? rows[0]
}

// A section heading opens wherever the part changes — in display order, so a
// hand-arranged list reads exactly as arranged; an entry with none sits in none.
export function opensSection(nodes: readonly { rows: readonly { section: string }[] }[], i: number): boolean {
  const here = nodes[i].rows[0].section
  return !!here && (i === 0 || nodes[i - 1].rows[0].section !== here)
}

// The meta layer of a title, copied — draft seeding and targeted commits build
// the SAME shape from one place, so a meta field can't be missed in either.
export function metaOf(t: Title, fields: FieldDef[]): TitleMeta {
  return {
    ...valuesOf(t as unknown as Record<string, unknown>, fields),
    ...SPINE(),
    flags: { ...t.flags },
    coverSource: t.coverSource,
    source: { ...t.source },
    chapterOrder: t.chapterOrder || 'auto',
  } as unknown as TitleMeta
}

// The draft edits EVERY field flat — that is what keeps one editor for both
// kinds. The document nests the user-defined ones, so the split happens once,
// here, on the way to the wire.
export function metaForWire(meta: TitleMeta, fields: FieldDef[]): TitleMeta {
  const out = { ...meta } as unknown as Record<string, unknown>
  const custom: Record<string, unknown> = {}
  for (const f of fields) {
    if (f.builtin || !f.editable) continue
    if (f.id in out) {
      custom[f.id] = out[f.id]
      delete out[f.id]
    }
  }
  out.custom = custom
  return out as unknown as TitleMeta
}

// The next label after this one, so finishing a chapter arms the following one
// with a single keystroke: "5" → "6", "5.5" → "6.5", "Extra" → "" (name it).
export function nextLabel(label: string): string {
  const m = /^(\D*?)(\d+(?:[.,]\d+)?)(\D*)$/.exec(label.trim())
  if (!m) return ''
  const [, head, num, tail] = m
  const dec = num.includes(',') ? ',' : '.'
  const parts = num.split(/[.,]/)
  const next = parts.length > 1
    ? `${Number(parts[0]) + 1}${dec}${parts[1]}`
    : String(Number(num) + 1)
  return `${head}${next}${tail}`
}

// The labels an entry form should OFFER: the next few, continuing from the
// highest numeric one this title already holds. A named label ("Extra") is not
// a position, so it does not set the sequence; an empty title starts at 1. They
// are suggestions — the field stays free text.
// Numbering runs PER TRANSLATION. A title can hold chapter 6 in EN from one
// group and chapter 2 in UA from another, and "the next one" is a different
// number in each — so the count is taken over the rows that share the language
// and group being filled in. An empty field is not a filter: until a language
// is chosen the scope is everything, which is what a single-track title wants.
export function chaptersInScope<T extends { lang: string; group: string }>(
  rows: T[], lang: string, group: string): T[] {
  const l = lang.trim().toLowerCase()
  const g = group.trim().toLowerCase()
  if (!l && !g) return rows
  return rows.filter((c) => (!l || (c.lang || '').trim().toLowerCase() === l)
    && (!g || (c.group || '').trim().toLowerCase() === g))
}

/** The last label used in this scope — the one an added version repeats. */
export function lastLabel(chapters: { num: string }[] = []): string {
  const numeric = chapters.map((c) => String(c.num))
    .filter((n) => /\d/.test(n))
    .sort(compareChapterNums)
  return numeric.length ? numeric[numeric.length - 1] : ''
}

/** What the LABEL dropdown offers: the last one used, then the next few.
 *
 * The previous label is there because the commonest exception is not a new
 * chapter at all — it is the SAME chapter in another language or from another
 * group, which carries the same number. */
export function labelChoices(chapters: { num: string }[] = [], count = 5): string[] {
  const last = lastLabel(chapters)
  const next = nextLabels(chapters, count)
  return last ? [last, ...next] : next
}

export function nextLabels(chapters: { num: string }[] = [], count = 5): string[] {
  let cur = lastLabel(chapters)
  const out: string[] = []
  for (let i = 0; i < count; i++) {
    cur = cur ? nextLabel(cur) : String(i + 1)
    if (!cur) break
    out.push(cur)
  }
  return out
}

// Strip derived fields (read/dl/pages/…) down to the committable rows.
export function chapterRowsOf(chapters: ChapterRow[]): ChapterRow[] {
  return chapters.map(({ id, num, title, url, lang, group, date, section }) =>
    ({ id, num, title, url, lang, group, date, section }))
}

// Stable chapter id when the site provides none: derived from the row's

// ---- importing a folder the owner already has (design/folder-import.md) ----
// The shapes the sidecar speaks (library/folder_import.py); the view edits a
// profile and this run's own choices, and shows the plan the server makes.

export type ImportRole = 'collection' | 'creator' | 'work'
export interface ImportLevel { role: ImportRole; pattern: string }
export type ImportValue = string | string[]
export interface ImportProfile {
  id: string
  name: string
  levels: ImportLevel[]          // L0 (the folder picked) first, down to the work
  anchor: 'level' | 'media'
  entryWorks: boolean            // every entry of a work's folder is a work of its own
  workTitle: string
  entryTitle: string
  remove: string[]               // cut out of work and entry titles; `*` is any text
  underscores: boolean
  numbering: 'order' | 'name' | 'none'
  orderBy: 'name' | 'date'
  numPattern: string
  creatorTo: string[]
  meta: Record<string, ImportValue>
  hidden: string[]               // fields this profile does not offer — and leaves alone
  language: string
  group: string
  entryDate: boolean
  files: 'copy' | 'move'
  workExists: 'add' | 'separate' | 'skip'
  entryExists: 'skip' | 'replace'
  cover: boolean
}
export interface ImportOverrides {
  off: string[]
  titles: Record<string, string>
  meta: Record<string, Record<string, ImportValue>>
}
export interface ImportScan {
  scanId: string
  root: string
  levels: { depth: number; folders: number; names: string[] }[]
  counts: Record<string, number>
  skipped: string[]
}
export type ImportEntryState = 'new' | 'exists' | 'replace' | 'conflict' | 'unreadable' | 'off' | 'skip'
export interface ImportEntry {
  path: string
  kind: 'video' | 'archive' | 'images'
  files: number
  num: string
  title: string
  section: string
  date: string
  lang: string
  group: string
  size: number
  state: ImportEntryState
  reason: string
}
export interface ImportWork {
  key: string
  folder: string
  title: string
  titleId: string
  action: 'new' | 'add' | 'separate' | 'skip' | 'conflict' | 'off'
  reason: string
  meta: Record<string, ImportValue>
  ruled: string[]
  own: boolean
  tokens: Record<string, string>
  cover: string
  entries: ImportEntry[]
  warnings: string[]
}
export interface ImportPlan {
  works: ImportWork[]
  ignored: { path: string; reason: string }[]
  ignoredCount: number
  warnings: string[]
  entries: number
  bytes: number
}
export interface ImportReport {
  root: string
  profile: string
  at: string
  files: 'copy' | 'move'
  imported: number
  replaced: number
  skipped: number
  failed: { path: string; reason: string }[]
  works: { titleId: string; title: string; created: boolean; added: number }[]
  kept: number
  // how a move's files came in: linked in place, or copied after all (the first reason why)
  inPlace: number
  copied: number
  copiedWhy: string
  later: number // episodes whose index is moved to the front after the import, in the background
  bytes: number // of what was stored
  seconds: number
  stopped: boolean
  paused: boolean // stopped to be carried on — it waits in Activity
}

// An import put down to be carried on (backend: routers/imports.py PausedImport).
export interface PausedImport {
  id: string
  root: string
  profile: ImportProfile
  at: string
  done: number
  total: number
  doneBytes: number
  totalBytes: number
}

// ---- what is over, as the vault remembers it (backend: library/history.py) ----
export type PastState = 'done' | 'failed' | 'stopped'
export interface PastDownload {
  id: string
  at: string
  state: PastState
  titleId: string // '' — nobody armed it: it went to the library's downloads folder
  title: string   // the title's name then, for one that is gone since
  num: string
  lang: string
  file: string
  pageUrl: string
  site: string
  size: number
  seconds: number // while it moved, pauses left out
  pages: number   // captured off a reader page one by one; 0 — a file
  why: string
}
export interface PastJob {
  id: string
  at: string
  state: PastState
  key: string // which kind: the pass's own key, 'copy' or 'media'
  op: string
  outcome: string
  seconds: number
}

export function blankImportProfile(): ImportProfile {
  return {
    id: '', name: '', levels: [{ role: 'work', pattern: '' }], anchor: 'level', entryWorks: false,
    workTitle: '{folder}', entryTitle: '{file}', remove: [], underscores: false,
    numbering: 'order', orderBy: 'name', numPattern: '', creatorTo: ['authors'], meta: {}, hidden: [],
    language: '', group: '', entryDate: true,
    files: 'copy', workExists: 'add', entryExists: 'skip', cover: true,
  }
}
