# Architecture

The canonical capture / edit / storage model — the three state domains, the snapshot, per-field
provenance, recipes and the invariant map — lives in **`design/state-model.md`**. This file covers
the process shape, transport/auth, the vault layout as implemented, and what each module owns.

## Shape

```
┌─ Electron shell ──────────────────────────────────────────────┐
│  • main UI  (Vue, served by the backend at /app/)             │
│  • embedded browser <webview> — source sites + pick/snapshot  │
│  • will-download interception → armed-download ingest         │
│  • browser keys, page context menu, fullscreen (Esc ends it)  │
│  • transport: local (loopback) | remote (TLS + token)         │
└──────────────┬────────────────────────────────────────────────┘
               │ HTTP (localhost, or remote host)
┌──────────────▼─ FastAPI sidecar (Python) ─────────────────────┐
│  routers/   library · downloads · recipes · settings · import │
│  library/   layered vault docs · chapter media (zip/episode)  │
│             · SQLite index (rebuildable)                      │
│  scraper/   recipe storage (client extracts; server stores)   │
└───────────────────────────────────────────────────────────────┘
```

State splits into three domains with one-way flow (`state-model.md` §2):

- **Browser** — the live webview; belongs to the site. The app reads it only via explicit
  snapshots, never directly into UI state.
- **Draft** — the working copy being built/edited (`frontend/src/draft.ts`); independent of
  navigation; merges snapshots under the provenance rule (auto never overwrites manual).
- **Vault** — committed files on disk; the only source of truth. SQLite is a rebuildable cache.

Extraction runs **client-side against the rendered DOM** (the webview preload): recipes are
ordered candidate lists (picked CSS selector → structural fallback → og/JSON-LD metadata), and
cover bytes are fetched **through the page's context** (its cookies + referer) so gated and
hotlink-protected images capture exactly what the user sees. The backend stores, validates and
serves; it never scrapes HTML itself (the only server-side fetch is the cover-URL fallback).

## Two transport modes (decided up front)

| Mode     | Bind        | Credential                        | Transport |
|----------|-------------|-----------------------------------|-----------|
| `local`  | 127.0.0.1   | per-launch cookie secret          | plain HTTP on loopback |
| `remote` | host:port   | persistent bearer token (keychain)| **TLS required** |

The backend guard accepts the matching credential and rejects non-loopback `Host` in `local` mode
(anti DNS-rebinding). The shell verifies it reached *its own* sidecar via the `/health` token-hash
echo before loading the UI. **Never send the library or a token over a non-TLS remote connection.**
`local` is what runs today; `remote` lands with the remote phase.

## The vault on disk (full schema in state-model.md §8)

```
library/
  index.db                   rebuildable cache — plus the journal of bulk metadata runs, the
                             rules' fired counts, what Watch's Home offered lately, and each
                             entry's tiny picture with the version its picture was made for,
                             which a rebuild leaves alone
  vault.json                 the vault's identity (`id`) + one-time migration markers
                             (zipNormalized, videoFaststart); a folder without one is not a vault
  fields.json                the library's own metadata fields (registry additions)
  authors.json               author favorites (user layer, vault-level)
  recipes.json               per-site recipes (versioned per domain) + the page-capture filter
  sources.json               the owner's layer over the sites: group order, site order, per-site
                             group, homepage, folders, bookmarks (when saved, in which folder),
                             the folder last saved into, frozen; sites removed (design/sources.md)
  rules.json                 what a value becomes on its way into a title (ordered)
  import-profiles.json       how folders already on disk are read into works (no paths)
  .pages/                    what the owner wrote about values (design/value-pages.md): one
    <vocabulary>.json        document per vocabulary (the field's own id) + images/;
                             a dot name, so no type shelf can ever take it
  downloads/                 what the browser downloaded with nothing armed (design/subtitles.md),
                             and nothing else. One of the vault's own folders — never a shelf (a
                             type called "downloads" gets downloads-shelf/)
  health.json                what was done to this library + the last check report — its
                             own file, so startup never parses it
  settings.json              what the human set: the browser's homepage, the window's
                             preferences (every `lb.*` key local.ts keeps)
  watch.json                 Watch's own (design/watch.md): what was put by for Later, in
                             its order, and the last searches
  .longbox/                  the app's own working files (design/vault-home.md):
    lock.json                who has the vault open — one app per vault
    longbox.log              the app's log (app/logs.py), however it was started: the
                             sidecar's, the shell's (sent to the sidecar, or appended once
                             there is none) and the window's errors — each launch step, why
                             a launch checked the whole vault and why a close left the session
                             open, every background job with its time, slow requests. A
                             launch opens with `----- run <id> -----` and each of its lines
                             names the run; three files of 1 MB (`.1`, `.2` the older)
    session.json             whether the last session settled (closed through `POST /api/close`
                             before the shell stops the sidecar); one that did not makes the
                             next launch verify the whole vault
    browser.json             where the browser's profile lives: in the vault, or on each
                             computer (design/sign-ins.md); none yet, and the launch asks
    browser/                 the embedded browser's profile (sign-ins, site storage, caches),
                             when the vault keeps it — else on each computer, in the app's
                             folder under browsers/<vault id>/
    state.json               interrupted transfers, paused imports, import reports
    history.json             the downloads that ended and the jobs that ran, until the owner
                             clears them (library/history.py; design/activity.md)
    partial-downloads/       transfers being written
    adblock/                 the ad blocker's switch, paused sites and compiled lists
    secrets.json             the logins of the password manager: encrypted under the master
                             password (scrypt, AES-256-GCM; design/password-manager.md)
    secrets.prev.json        a second copy of the logins file, written just after it: what a
                             file that does not read falls back to
    cache/thumbs/            downscaled previews (a tile's and each chapter's card picture made at
                             every write — library/previews.py)
  <type-shelf>/              one directory per TYPE (manga/, image-set/, …; typeless → other/)
    <title-id>/
      title.json             schema-versioned, layered:
                               meta        — written ONLY via draft → commit
                               provenance  — per-field origin (auto|manual) + source URL
                               chapters[]  — one row per translation; id = dedup key + file stem
                               user        — fav/rating/read/position; instant write-through
      cover.<ext>            cover bytes; further covers as cover-2.<ext> … cover-8.<ext>
      chapters/
        <chapter-id>.zip     page media — ALWAYS a plain zip (see below)
        <chapter-id>.<video-ext>  episode media (mp4 m4v webm mkv mov avi ts) — stored
                             as the file it arrived as
        <chapter-id>.json    download provenance sidecar (source, the name the file
                             ARRIVED under, pages, size, revision, page keys, sha256 of
                             the file + content digest of the pages, the ComicInfo stamp,
                             and for an episode: container, playable, codec, audio
                             (mkv/webm), profile (HEVC), faststart, duration, stills,
                             copy / copyFailed (its playable copy, or why there is none))
        <chapter-id>.poster.jpg  the one frame a tile wears
        <chapter-id>.sheet.jpg   the 3x3 contact sheet a preview shows
        <chapter-id>.play.mp4    an episode's playable copy, when the window cannot play it
                                 as stored (design/playable-copies.md)
```

- **The vault is home** (design/vault-home.md). Everything the app keeps lives in the vault it
  serves — recipes, the source layer, fields, author favorites, how the reader shows each title,
  the window's preferences, the homepage, the embedded browser's profile, transfers, paused
  imports, the preview cache — so a library moved to another machine arrives whole, and two
  vaults keep two of everything. Every path the vault stores is relative to it, resolved against
  the vault open now (`PARTIAL_DIR` records in `routers/downloads.py`), so a moved vault, or one
  opened under another drive letter, works as it is. The app's folder on this computer keeps `config.json` —
  the registered vaults and the one opened last — and, for a vault that keeps its sign-ins on each
  computer, that vault's browser profile (`browsers/<vault id>/`, design/sign-ins.md) and its marker
  (`browsers/<vault id>.json`: the vault it was last used for, and a change of place this computer
  owes it until it next opens the vault): the one exception, and the user's choice. Chromium's own default profile
  and crash dumps are pointed at the system's temporary folder. What an older build kept in the
  app's folder moves once into the first vault this build opens: the shell copies the browser
  profile, the ad blocker and partial transfers (`vaults.legacyPlan`), hands the window's old
  preferences over in `.longbox/legacy-window.json`, and only then drops the old folder's known
  names; the sidecar takes in the config's keys, recipes and the handed-over preferences
  (`legacy_config.py`). Old previews are a cache and are made again.
- **A vault is made on purpose, never by opening a path.** The launch window creates one (an
  empty folder, its `vault.json` with a fresh `id`); `Vault` refuses a root that is not there,
  and every folder it makes goes through `Vault.make_dir`, which refuses a root that no longer
  holds its `vault.json` — an emptied mount point or another share under the same letter.
- **Bulk metadata changes** (`design/metadata-management.md`) cost the titles that CHANGE, not
  the library: the change is worked out from the index (that is the preview), each changed
  title is read once and written once (`Vault.rewrite_in_place`, its stamp stepped by two
  seconds so the "updated" order holds), and the index refreshes in batches without reading a
  chapter directory (`LibraryIndex.apply_meta`, guarded by the stamp so it never overwrites a
  newer row). A type renamed for a whole shelf into a new one is one directory rename. Every
  run is journaled in `index.db` and revertible; the rules that change values on their way in
  live in `rules.json` and run in the sidecar, for capture, typing and new chapters alike.
- **Vault-level documents** (`recipes.json`, `sources.json`, `rules.json`,
  `import-profiles.json`, `.pages/<vocabulary>.json`, `.longbox/downloads.json`) go through
  `Vault.read_doc()` and `Vault.doc_transaction()`: one lock per document PATH (two Vault objects over one directory
  still take turns), atomic write. "There is none" is the only empty answer a read gives: a
  client told "nothing saved" builds its next write on it, and that write replaces what is
  there. So a file that cannot be parsed answers 409 to reads and writes alike, a read that
  failed (a share that blinked) raises as itself, and a document from a newer build is read
  but never written. The client refuses the same way: a recipe or a whole-list write
  (bookmarks, group order) is built only on what was actually read.
- **How the reader shows a title** lives in its `user` layer, but a write of only that moves
  the document's mtime — the library's "updated" order — by two seconds instead of to "now":
  a zoom tweak never lifts a title to the top of the shelf, yet the file still reads as
  changed to backups, mirrors and other indexes (two seconds outlast FAT's and a share's
  rounding).
- **Covers are a list, and its order is the file names.** A title may store up to eight; the first
  keeps the name every older vault already writes, so nothing has to be migrated and a rebuilt
  index reconstructs the order from the directory alone. A title that stores NONE shows
  stand-ins cut from its own media — the first page of each downloaded chapter, or an episode's
  stored poster, up to six — composed from the sidecars the index already carries, so a
  coverless title costs no disk. `covers` is what a tile shows; `ownCovers` is what somebody actually gave it,
  which is the question the editor asks.
- **A pass re-indexes what it touched.** The one-time vault passes (the zip sweep, the episode
  pass) return the title ids they rewrote, and those rows are refreshed directly. They do NOT
  fall back on `sync()`: sync finds changes nobody announced, and it finds them by comparing
  directory timestamps — which a filesystem records at the resolution of a clock tick, so a
  pass writing inside the same tick as the row it replaces is invisible to it. A pass knows
  what it changed; there is nothing to detect.
- **Type shelves.** A title lives on the shelf its `type` dictates; changing the type physically
  moves the directory (and sweeps the emptied shelf). Legacy flat layouts migrate on open.
- **The zip invariant.** Every stored chapter archive is a plain zip: cbz keeps its bytes under
  the `.zip` name, rar/7z are repacked at ingest, single downloaded images append as pages into
  the chapter's zip, and an unreadable file is rejected — never stored opaque. So every page
  operation (add / delete / move / reorder) works on every stored chapter. An episode is held to
  the same rule by its first bytes (`media.video_ext_of`), and stored under the name of the
  container they show — an mkv that arrived as `.mp4` is kept as `.mkv`. Because ingest enforces
  this, the whole-vault sweep is a **migration, not a startup chore**: it runs once per vault
  (marked by `zipNormalized` in `vault.json`), on a background thread, and Settings can re-run it
  for content dropped into the folder by hand. Its sibling, the episode pass (`videoFaststart`),
  moves an older mp4's index to the front once per vault, the way ingest does for new ones (an
  import leaves it to `library/faststart.py`, after the run), and
  re-describes stored episodes through the same probe ingest uses (`media.probe_video`: mp4
  boxes, or a Matroska file's track list — an mkv plays when its first video and audio tracks
  are web codecs). It takes the episodes from the index's carried sidecars and opens only those
  whose description could have moved on; only an empty index makes it walk the vault. The
  library status reports a running pass (`migrating`), and the window re-reads what it rewrote.
- **Episode stills.** The app ships no video decoder, so a frame cannot be cut on the backend —
  but the WINDOW decodes these files to play them. Episodes on screen get their stills one at a
  time, once each: a tile needs only a poster (three spots, the liveliest wins); a preview asks
  for the sheet — nine spots composed 3x3, which has exactly the aspect ratio of one frame, so
  the preview and the player share a box — and that job supplies the poster too if none is
  stored. Both go to the vault. They carry a version of their OWN (the `stills` counter plus a
  digest of the stored stills), never the media revision: bumping that re-points the `<video>`
  of an episode that may be playing right then.
- **No-orphan commits.** A meta commit reconciles chapters: a re-captured row adopts the old row's
  id (by URL, else by num+lang+group), and media-backed rows missing from a stale draft are
  restored — downloaded chapters are removed only by the explicit delete endpoints. A row keeps
  its id for life, so a new row whose derived id is still held by a renumbered one gets a
  suffixed id (`_free_id`) rather than being dropped as its twin.

## Concurrency & durability

Endpoints run sync on FastAPI's threadpool, so races are real and handled structurally:

- Every write path is atomic (`tmp → rename`, unique temp names) and serialized by a per-title
  **reentrant lock keyed by the normalized id**; service-level load→mutate→commit sequences take
  the same lock end-to-end (`Vault.title_lock`) — **including the index write**, so a doc read in
  a critical section can never be indexed after a newer writer's.
- The meta layers and the user layer merge in the vault, so a commit can never roll back a star
  or read progress.
- The SQLite index is one connection shared by the threadpool, so every statement goes through
  one lock: a reader can't observe a rebuild half-written, and no other writer can commit it. A
  rebuild runs while the app is in use, so it rewrites a row only while the row stands as it did
  when the rebuild began (its card's `rev`): a title written, made or deleted meanwhile keeps
  what that write left. `sort=updated` reads the document's own mtime, so a rebuilt cache keeps
  the shelf order.
- App config uses `config_transaction()` (one process-wide lock + atomic save); the armed-download
  slot is consumed atomically; index rebuild and the archive sweep are each single-flight.
- **One app per vault, one vault per run.** The shell checks a vault answers, is one, and is not
  in use (`.longbox/lock.json`, refreshed every 30 s) before any sidecar exists; opening another
  is a restart into it.
- **A vault that drops while the app is open** (`app/vault_watch.py`): the sidecar asks
  `vault.json` every 5 s with a deadline; two failed answers in a row and every `/api` request is
  refused at once (503), background work stops, the shell covers the window, unloads the
  browser's pages and stops transfers; two good answers and the shell restarts the app into the
  vault — the handles to its index and browser profile are not trusted after a drop.
- A corrupt index cannot lose content — it never owned any; rebuild rescans the files, skipping
  documents it cannot parse rather than aborting.
- **One vault pass at a time** (`backend/app/passes.py`). Checking the vault, converting
  archives, rewriting metadata, sweeping leftovers, retyping or clearing a field, rebuilding
  the index, and a bulk metadata run or its revert all walk the same library, so they share one slot, one progress record and one stop
  event. (The one-time startup migrations run outside it, single-flight on their own thread.)
  The SERVER names the running pass and
  which row started it, so leaving the settings page — or reloading it — cannot lose the progress
  of something still running. Every pass reports its size before its first slow step and says
  whether it was put down early; a report that covered part of the library never claims to have
  covered it.

## Integrity, and the passes that check it

- **Two digests, two jobs.** `sha256` covers every byte of the stored file: that is what
  integrity means, and the revision pass compares it. `content` covers only the ordered page
  images, so it survives a repack, a renumbering and the per-entry `ComicInfo.xml`; duplicate
  detection uses that one. Both are stamped wherever media is written (ingest, page ops, the zip
  sweep) and never by a pass that only reads — except a full check asked to *baseline*, which
  records a first `sha256` (never `content`) for media stored before digests existed. Writing
  the metadata mirror restamps `sha256` and `size` but never `rev` — the pages did not change,
  so no cached page may miss.
- **One check, three answers**: is anything broken, is anything wasting space, is anything
  missing. Duplicates and numbering gaps read the index, so they cost nothing on top of the walk.
  The composition from mechanism (`orphan`, `stray`, `noDigest`) to what a person is told lives in
  one pure function, which is what lets the mechanism keep its own vocabulary and its own tests.
- **At scale the report stays a report**: the row unit is (title × problem), lists are capped with
  the totals stated in full, and a library that fails all at once is named as a folder that moved
  rather than three thousand damaged files.
- **`health.json`** (its own file, so startup never parses it) records what has been done to this
  library — when, how long, and the outcome in one sentence — plus the last report in full, so a
  full check that took an hour survives closing the app.
- **`ComicInfo.xml` is a mirror**, written where the archive is being rewritten anyway; the
  sidecar records which one it last got, so a settled chapter is skipped without opening it. A
  metadata edit does not rewrite archives — `refresh_comicinfo()` is the explicit half, and it
  narrows to the titles whose stored mirror no longer matches. It is read back only when an
  import names no number, and only into entry fields the caller left empty — a typed label is
  a decision and outranks a file.
- **`Vault.chapter_files()`** reads a title's chapter directory ONCE. Asking per chapter costs up
  to ten filesystem round trips each, which is the difference between seconds and minutes on a
  network vault; anything walking the library uses the listing.

## Media & downloads

- Covers, chapter pages and episode stills are served with LANCZOS downscales (`?w=`), cached in
  the vault (`.longbox/cache/thumbs/`) under the version from `library/versions.py` (a chapter's
  `rev.size.pages`, a cover's `mtime.size.ext`, an episode's `stills.digest`) — never by page
  count or a bare mtime, so an edit misses the cache by construction. Tall webtoon pages crop in previews only, never in the reader.
- Downloads come in two lanes, chosen in the capture dock's Downloads tab:
  - **Archive** — the **armed flow** (`state-model.md` §9): the user arms ONE next download for a
    specific chapter; the shell intercepts `will-download`, streams progress, and hands the
    finished temp file to the sidecar for ingest (conversion to zip + sidecar provenance + row
    binding). A download nobody armed lands in the library's `downloads/` when the library
    can use it (subtitles, archives, images, videos) and is refused otherwise; a subtitle file
    armed for an episode becomes its subtitles (`design/subtitles.md`).
  - **Page capture** — for sources that only render pages. The same explicit binding: the user
    names ONE entry and arms it, then reads; finishing the chapter is explicit and steps the label
    forward. The page-image selector is taught once per domain (pick mode → the recipe's `pages`
    rule). Each page view is scanned, the vault is asked what the armed entry already holds
    (`pages/known`), and only the rest are fetched — by the shell's main process, with the
    session's cookies and the reader page as referer (the page context is only the fallback, for
    `blob:`/`data:` or refused images) — and appended (`pages/capture`). Dedup is by the image's **file name**, recorded in the sidecar
    (`pageKeys`) — CDN URLs carry rotating tokens, names don't — so flipping back re-downloads
    nothing; unreadable media is distrusted and re-captured. `pageKeys` runs parallel to the
    pages, so deleting, moving or reordering pages carries their keys with them. Stored format is
    decided by the BYTES (a CDN's content-type is routinely wrong).
- **Episodes stream, they do not copy.** The chapter's own file is served with Range support; an
  open-ended `bytes=N-` is answered with an 8MB WINDOW rather than the whole tail, because the
  player abandons the rest and reconnects per fragment (measured: 0.29x playback with 83 buffer
  fragments against 0.97x with 8). Deleting or replacing a file something still streams is a
  Windows `PermissionError`, so the media goes first and a refusal leaves the chapter untouched,
  answered as 409 with what to close.
- **Interrupted transfers outlive the run.** Pausing one, or stopping everything for a quit, keeps
  each transfer's partial file (in the vault, `.longbox/partial-downloads/` — never the system
  temp folder; given a second name first, since cancelling a transfer deletes its file) and records — in the vault's `.longbox/state.json`, not in memory — the chapter it was claiming, the
  byte offset, the URL chain and the `ETag`/`Last-Modified` it would have to match. Resuming asks
  the session to re-open the file at that offset, and the transfer carries on in its OWN record
  (`/{id}/resumed`, no arm consumed); whether the range is honoured is the source's call, and the
  row is cleared to start over when it is not. A forgotten one's partial file goes with it; a
  launch sweeps those no record names.
- **A paused import outlives the run too.** Pause stops an import between two entries, as Stop
  does, and keeps the folder, the profile and the run's own choices in the app config, with the
  library it was going into. Carrying it on reads the folder again and runs the same plan: what
  is stored already is skipped, so nothing is imported twice.
- **The app never handles passwords.** The user signs in on the site inside the embedded browser;
  only the resulting session cookies persist (Electron session), per domain, revocable from the UI.
- Remote/S3/WebDAV storage stays a roadmap item; the seam would be a storage adapter behind `Vault`.

## Module map

```
backend/app/
  main.py (the vault gate: refuses /api while the vault is gone) security.py
  settings.py (the vault the sidecar serves is named, never assumed) ·
  config_store.py (this computer's config: where the vaults are, and nothing else)
  legacy_config.py (moves what an older build kept in the app's folder into the vault, once)
  passes.py (the one vault pass at a time: progress, stop, who is running)
  logs.py (the app's one log, in the vault: a step's start and end, the shell's and the
           window's lines, slow requests)
  vault_watch.py (does the vault still answer: lost / back, and what stops when it is lost)
  library/  operations.py (bulk metadata: apply, preview from the index, run, revert) ·
            health.py (the vault's health: the record of what was done, the check and its
            three answers, sweeping leftovers — `Library.health`) ·
            rules.py (what a value becomes on its way in; rules.json) ·
            pages.py (value pages: what is written about a person, a tag…, worked out
            alongside the library's own answer; follows a rename) ·
            subtitles.py (an episode's subtitles: SRT/VTT/ASS → WebVTT, a language off a name) ·
            copies.py (playable copies: what needs one, the background queue, landing it) ·
            faststart.py (stored episodes: an mp4's index moved after an import, out of the
            title lock; the one-time episode pass) ·
            previews.py (tiles' and entries' pictures: made one at a time, ahead of the first look, once per vault for older content, aside while the window reads) ·
            pictures.py (the one picture a chapter's card wears, and its tiny stand-in) ·
            transcode.py (ffmpeg: finding it, reading streams, remux or H.264 encode) ·
            loose.py (the library's downloads folder: what came with nothing armed) ·
            app_docs.py (the app's own documents: settings.json, .longbox/state.json) ·
            history.py (the downloads that ended and the jobs that ran: what Activity lists) ·
            folder_import.py (a folder already on disk: profiles, scan, plan, run) ·
            models.py (layers + flat DTO + the card a list shows) ·
            cards.py (a title on the wire: the whole DTO and its card, stand-in covers) ·
            vault.py (shelves, locks, media ingest, covers,
            the vault/fields/authors/health files) · media.py (zip ops, conversion, thumbnails,
            mp4/Matroska probe + faststart, digests) ·
            index.py (rows, cards, filter values and entry cards; selections and facets in SQL) · service.py ·
            watch.py (Watch's feeds, a page at a time) ·
            migrations.py (title.json schema steps) · versions.py (versions + cache keys) ·
            fields.py (the metadata registry: builtin + per-library custom) ·
            comicinfo.py (the ComicInfo.xml mirror: build, parse, write into an archive)
  scraper/  models.py (recipe v2, page filter) · recipes.py (recipes.json) ·
            sources.py (sources.json) · covers.py (fallback fetch)
  routers/  library.py · downloads.py · history.py · recipes.py · settings.py · metadata.py · imports.py ·
            watch.py
frontend/src/
  App.vue (the frame: views, tabs, the activity corner) · styles.css (the design tokens)
  store.ts (app state: library data, facets, user layer, downloads) ·
  nav.ts (navigation: the app tabs and their places, Back and Forward, the openers; the sections) ·
  pagelinks.ts (saved links on value pages: which pages a link is on, the saved link an address is) ·
  fitpages.ts (a reader's pages at the window's height: each site's settings; the page's part is in
  shell/pick-preload.js) ·
  draft.ts (THE draft) · browser.ts (the web's tabs)
  api.ts (the sidecar client) · local.ts (the window's preferences, kept in the vault) ·
  data.ts (domain helpers)
  sessions.ts (tab-session restore) · keys.ts (physical-key bindings) · normalize.ts
  activity.ts (what is running, as rows of one shape, and what is over: Activity's) ·
  pagecapture.ts (the page-capture activity) · frames.ts (episode stills, cut in the window) ·
  moment.ts (a state that lapses: "Saved" on the button that saved) ·
  focus.ts (v-focus: a field that appears on a click gets the focus)
  sources.ts (the sites, their groups and links, as the window changes them: one write at a time,
  each one able to be taken back — design/sources.md)
  updates.ts (whether a newer release is out: the user's answer, the daily check — design/update-check.md)
  tabstrip.ts (Chrome's tab strip, for both strips: where a new tab opens, which tab comes to
  the front when one closes, how wide tabs are — design/tab-strip-mockup.html)
  striptabs.ts (the tabs of both strips in one shape, and what can be done to one) ·
  tabsleep.ts (which background tabs' pages leave the memory, and when)
  views/      LibraryView · AuthorsView (browse by any axis) · TitleView · ReaderView ·
              BrowserView · SourcesView (every saved link, by site and folder; ManageSites and
              SiteSettings are its windows) · MetadataView (values, rules, history) ·
              ImportView (a folder on disk: structure, metadata, preview, run) ·
              ActivityView (what runs and what has run, a section a kind) · SettingsView
  components/ MetadataEditor (the one editor) · ImportMeta (its fields over an import's values) ·
              BulkEdit (the library's editor for many picked titles) ·
              ValuePage + ValuePeek (a value's page, and its hover card) ·
              TiePanel, SavedPicker, ValueMark (saved links tied to value pages) ·
              FitPanel (the browser's pages-at-the-window's-height button) ·
              TitleGrid + TitleControls (a list of titles and what narrows and picks it — the
              library's and a value page's; listing.ts pages and picks) ·
              SubtitleForm (an episode's tracks, in the contents' edit mode) ·
              TabHost (an app tab's or a section's screen, kept alive) · HistoryNav (‹ › and the steps) ·
              TabStrip (the titlebar's tabs: docked, scrolled, dragged, a tab's menu —
              design/tab-strip-many-mockup.html) + TabCard, TabIcon, TabFace ·
              TabList (every open tab, found as you type) ·
              CapturePanel (draft + downloads dock) ·
              TargetPicker (the draft's edit target: under Edit existing, and as the switch menu) ·
              PassButton + ProgressBar (run/progress/stop, one grammar everywhere) ·
              Settings* (one component per settings section) ·
              VideoSurface (preview + player, one per app) · PickInspector ·
              Activity* (Activity's sections; ActivityLive — what runs, in one table; ActivityPast —
              the downloads that are over; ActivityQuick — the corner's quick look) ·
              ClearHistory · CloseAsk (the window closing on a download) ·
              CoverArt (covers, rotating on hover) · EntryPreview (an entry card's 16:9 picture:
              poster, a wide first page, or three seeded pages) · EntryFields · FilterBlock · FieldVisibility ·
              MenuButton · RailSection · SearchBox · Pager · Combo · Dropdown ·
              Dialog (under ConfirmModal and MasterDialog) · Toast · EmptyState ·
              Stars · Icon · VaultLost (the cover while the vault does not answer) ·
              UpdateAsk + UpdatePanel (the question asked once, and a release that is out)
  launcher/   LauncherApp (the launch window: a second page of the build, loaded from disk)
shell/
  main.js (boot: the vault, the one-time move, then the sidecar on a free port + /health
           handshake; the vault's browser session for pages, an in-memory one for the window;
           the vault watch and the restart into a vault; auth cookie, frameless chrome,
           will-download + resume, page-image fetches, browser keys, page context menu,
           close guard, browsing data, session hardening)
  adblock.js (ad blocking in guest pages: the lists fetched from their makers, the engine
              called from the shell's own webRequest listeners, cosmetic filters, per-site
              pause; its switch, paused sites and the compiled lists in the vault's
              .longbox/adblock/) and filterlists.js (the lines of the lists its engine would
              misread, left out; an engine tried on ordinary addresses before it is used)
  launcher.js (the launch window: which vault opens, what to say when it cannot, creating one,
               the one-time move with its progress)
  log.js (the shell's lines in the app's log: held until the sidecar answers, appended to the
          file once there is none; the launch's steps, its pages for a while, transfers)
  tabs-asleep.js (what a sleeping tab's page was, kept in memory and given back to it) ·
  tabs-seen.js (the tabs shown at least once: what one plays before that is held back)
  updates.js (one request to GitHub for the latest release, when the window asks)
  netguard.js (whether an address is on the public internet — what an image fetched for a page
               may reach)
  profile.js (where a vault's browser profile lives — in the vault or on each computer — and the
              move between them: design/sign-ins.md)
  secrets.js (the password manager's store: the vault's logins encrypted under the master
              password, the previous passwords, the generator) and passwords.js (the logins held
              unlocked in the main process: the window's questions, filling a page, the clipboard,
              a page's sign-in held for the save bar — design/password-manager.md); these, updates,
              netguard, profile and vaults tested with node:test (*.test.js)
  after-pack.js + adhoc-sign.js (build hooks: Electron's fuses off, then the macOS ad-hoc signature)
  vaults.js (config.json, does a vault answer, is it one, its lock, making one, the move of
             what an older build kept on this computer)
  app-preload.js (folder picker, vaults, titlebar, browsing data, download control, close guard,
                  page-image fetch, page keys, ad blocking)
  launcher-preload.js (the launch window's state and choices)
  pick-preload.js (pick/snapshot, page scan, page-context fetch fallback, background-tab links,
                   a reader's pages fitted to the window)
```
