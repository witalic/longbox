---
paths:
  - "backend/**"
---

# Backend (FastAPI sidecar)

The vault is the source of truth; the SQLite index is a rebuildable cache (it may never own
content). Full model: `design/state-model.md`; layout: `ARCHITECTURE.md`.

- **Locking.** Endpoints run sync on a threadpool — races are real. Every vault write is atomic
  (`tmp → rename`, unique temp names) under the per-title reentrant lock, keyed by `safe_id`.
  Any service-level load→mutate→commit sequence takes `Vault.title_lock(title_id)` end-to-end.
  App-config read-modify-write goes through `config_transaction()` only.
- **The vault is home** (design/vault-home.md). EVERYTHING the app keeps lives in the vault it
  serves — recipes, the source layer, fields, per-title prefs, the window's settings and the
  homepage (`settings.json`), interrupted transfers, paused imports and import reports
  (`.longbox/state.json`), caches (`.longbox/cache/`); the app config keeps only where the vaults
  are (`libraries`, `library_path`). Nothing creates a vault by opening a path: `Vault` refuses a
  missing root, and every folder under it is made through `Vault.make_dir` (refuses a root without
  its `vault.json`). **Every path a vault document stores is relative to the vault** (posix, e.g.
  `.longbox/partial-downloads/<file>` — `PARTIAL_DIR`), written relative and resolved against
  `lib.vault.root` when read, never the vault's own absolute path; a reader of an older record that
  holds a whole path re-points it by what it names (the interrupted-transfer records in
  `routers/downloads.py` are the pattern). Absolute paths are kept only for places outside the
  vault (an import's source folder). `recipes.json`,
  `sources.json`, `rules.json`, `import-profiles.json`, `.pages/<vocabulary>.json`,
  `settings.json`, `watch.json`, `.longbox/state.json`, `.longbox/session.json` and `.longbox/downloads.json` go through
  `Vault.read_doc()` / `Vault.doc_transaction()` (a list in one is read with `Vault.doc_items`):
  "absent" is the only empty answer — an unparseable file raises (409), a failed read raises as
  itself, and a newer build's document is never written. `read_doc` keeps the bytes it read against
  the file's stamp (mtime, size, file id), under the document's lock, and each caller parses its
  own copy: a document is read off the disk again only when its file changed — but
  `doc_transaction` always reads the file itself, so a write never builds on a kept copy — so ANY change to the shape of one of
  them bumps ITS `SCHEMA` (the constant beside its store, passed to `doc_transaction`), or an older
  build will silently drop what it does not know. One number per document: a change to one never
  locks an older build out of the others.
  (`fields.json` and `authors.json` predate this and still read a broken file as empty;
  `.longbox/downloads.json` only says where a file came from, so a broken one leaves the folder
  listed without it, and is never written over.)
- **Bulk metadata writes go through `library/operations.py`.** One `apply()` decides what an
  operation does — the preview runs it over index docs, the run over docs read under the lock —
  and the run writes through `Vault.rewrite_in_place` + batched `LibraryIndex.apply_meta`, never
  a `save_meta_value` + `_index` loop (that re-reads every chapter sidecar per title). The
  journal, the rule stats, what Watch's Home offered (`offered_v1`) and which entries' pictures
  are made and still owed (`entry_looks_v1`, `looks_owed_v1`) in `index.db` are versioned by table name and survive a rebuild.
- **Zip invariant.** Every stored chapter archive is a plain zip (`chapters/<id>.zip`). Ingest
  converts (cbz → rename, rar/7z → repack, single image → append as next page) and REJECTS what
  it can't read (`UnsupportedArchiveError` → 409/422) — never store opaque files, never let a
  page op rewrite a non-zip. Non-image entries (ComicInfo.xml, …) survive every rewrite.
- **Startup does the minimum.** Anything expensive that ingest already guarantees is a one-time
  migration keyed by a marker in `vault.json`, run on a background thread — never work repeated
  on every launch (that is what once made the sidecar miss the shell's health timeout). A launch
  serves from the index and checks on a BACKGROUND pass (`sync_in_background`); nothing
  user-facing waits for the disk. Every write updates the index, so a launch only lists the
  shelves for titles added or removed by hand (`quick_sync`) — and of those only the ones whose
  folder time moved since the last settled session (`library/session.py`); the whole vault is verified
  (`sync`) only for an empty index or a session that never settled (`.longbox/session.json`).
  A write path that can leave the vault ahead of the index must fail loudly (a failed index
  write sets `LibraryIndex.missed`), never silently. The shell stops the sidecar with a kill,
  so shutdown work belongs in `POST /api/close` (main.py), never only in the lifespan. The verification holds no title locks, so
  its bulk write is guarded on both stamps — it may never overwrite a newer row.
- **A listing touches no files and parses no document.** The index row carries the title's
  chapter sidecars, its cover URL and the mtimes they were read at; each write also stores the
  title's card (`title_cards_v1`, composed in `cards.py`) and its filter values
  (`title_values_v1`, from `fields.stored_values`), so `/library` is a join sending stored JSON
  and a facet is a `GROUP BY`. Anything a list shows goes into the card, anything a filter asks
  into the values — written at write time (`Library._index`), never fetched per title. Every
  index write path (`upsert`, `upsert_many`, `apply_meta`, `rebuild`, `remove`) keeps the side
  tables with the row — the card, the values, and the entries' cards Watch lists
  (`entry_cards_v2`, with the rev they were made at in `entry_stamps_v1`); a card of another
  shape, or made by other rules (what a stand-in is, what counts as unread), is a new `_vN` table.
- **A card costs one file.** What a list shows of an entry is ONE small picture made ahead
  (`library/pictures.py`, `Previews.offer` at every write, `backfill` once per vault), with a tiny
  one the index carries in the feed; nothing on the way to a card opens an archive that a made
  picture covers. A new size a card asks for is made ahead too, or it is read from the archive at
  every first look — on an HDD that is the wait. Background work that reads the vault waits its
  turn (`Previews.aside`) and lets go of a title's files before they change (`Library._let_go`). Nothing of the vault is cached on the computer, not even for speed.
- **One scan, not three stats per title.** `Vault.scan()` reads the whole vault through
  `os.scandir`, whose entries already carry their stat data; per-title `is_file()` probing (six
  extensions for a cover, say) is what made opening a shared drive take twenty seconds.
- **Versions and cache keys come from `library/versions.py`.** `cache_key` raises rather than
  build a key without a version; a new cached artifact adds its version function there.
- **A `title.json` shape change is a migration step** in `library/migrations.py` (upgrade on
  read, persist on the next commit), never an in-place rewrite of the user's files.
- **Chapter ids are assigned server-side** (`Library.chapter_id_for`); a client sends the
  identity with an empty id and reads the assigned one back from the response.
- **A cache key must be unable to repeat.** Pages and covers are cached in the browser (by URL)
  and on disk (downscaled previews) under ONE version: `revision.size.pages` for a chapter,
  `mtime.size.ext` for a cover, `stills.digest` for an episode's stills (the counter alone
  restarts with its sidecar). Never version by page count (delete two, add two) or by a bare
  timestamp (copies carry it, shares round it) — a repeated version serves a deleted page back.
- **Layer separation.** A meta commit merges layers in the vault and never touches the user layer
  (fav/rating/read). `_reconcile_chapters` guards the no-orphan rule: re-captured rows adopt old
  ids (URL first, then num+lang+group; an adopted id leaves BOTH lookup maps), media-backed rows
  missing from a stale draft are restored (a bare archive without a sidecar still counts).
- **Type shelves.** `<root>/<type-shelf>/<title-id>/`; a type change physically relocates the
  directory under the title lock; empty shelves are swept; legacy layouts migrate on open and
  migration failures must never block startup.
- Sidecar `pages`/`size` are stamped from the file actually stored — routers never precompute
  them, and every page op writes the sidecar through `Library._write_media_sidecar` so `pageKeys`
  stays parallel to the pages (a key that outlives its page breaks capture dedup).
- The index write belongs INSIDE the title lock (`Library._index`), and all index statements go
  through the index's own lock — one shared SQLite connection means one transaction context.
- A write answers with `Library._indexed` — the title composed from the sidecars and covers its
  index write just read, never read again for the answer (`media=False` for a write that touches
  no sidecar, such as a meta commit). A path that changed nothing answers from what the index holds
  (`_out_held`). Anything walking a title's chapters lists the chapters folder once
  (`Vault.chapter_files`), never `chapter_media_path` per row.
