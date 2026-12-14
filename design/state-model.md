# longbox — the capture / edit / storage state model

Status: **approved architecture**. Supersedes the tab-bound capture prototype (the old
`ScraperView` and everything that made the capture panel mirror "whatever page I'm on").
Answers `design/scraping-problem-and-requirements.md`, in particular the open questions in §7.
Every decision here exists so that one or more of the invariants I1–I8 holds **by
construction**, not by discipline in code; the invariant → mechanism map is at the end.

## 1. Diagnosis

Invariants I1–I4 read as four separate bug classes, but they are four symptoms of one
architectural disease: **the capture UI was bound directly to the live page in the embedded
browser**. While the live DOM is the source of truth for the capture form, navigation,
reloads and lazy-loading can always corrupt the user's work — such bugs can be patched
forever but never excluded.

The central decision of the whole model: **sever the link between the page and the user's
work**. Everything else in this document is a consequence.

## 2. Three state domains

Application state splits into three domains. Each has one owner and one lifetime (this is
I1 verbatim: no UI element represents two domains at once).

- **Browser** — the live webview with a persistent per-domain session. Its state belongs to
  the site; the app stores nothing in it, expects nothing from it, and never reads it
  directly into the UI. Login happens here, on the site itself; the app never sees
  passwords (I8) — it owns only the domain's session (cookies).
- **Draft** — the working copy of one record (a title and its chapter list) the user is
  building or editing right now. Lives in app state, outside the browser. It is a
  *universal* mechanism: a draft is not "capture state" but an editable copy of a record
  regardless of where it came from (§4).
- **Vault** — committed files on disk. The only source of truth for the library. The index
  is a secondary cache over it (§8).

Data flows one way: `Browser → Snapshot → Draft → Vault`, with an explicit boundary at
each arrow. There is no reverse edge (nothing in the vault or draft ever writes into a page).

## 3. The snapshot — the bridge between browser and draft

When the user initiates a capture, the app takes an **immutable snapshot** of the page:

- field values extracted by the Recipe (§5) from the **rendered** DOM — not the initial
  HTML, because dynamic sites paint content after XHR;
- cover bytes fetched **through the page's context** (its cookies and referer), taking the
  `currentSrc` of the already-rendered `<img>` after lazy-load has finished. This is the
  structural fix for the blank/placeholder-cover class of bugs: we capture what the human
  sees, not what an attribute says. This is mandatory, not an optimization — hotlink
  protection and gated images only work through the page session;
- origin metadata: URL, domain, recipe version, timestamp.

The snapshot is created instantly and never changes. The draft is built from the snapshot —
**never from the page**. Navigation, reloads, redirects and any site activity are therefore
physically unable to touch the draft: I2 holds through absence of a link, not through checks.

## 4. The draft — a universal working copy

A draft is seeded in one of two ways:

1. **from a snapshot** — capturing a new title off a page;
2. **from the vault** (`title.json`) — editing an already-saved title.

From then on the two scenarios are identical: same editor, same field widgets, same
preview, same explicit commit. "Editing a saved title" is not a separate screen with its
own logic — it is the same draft with a different seed. This gives I5 automatically: the
controls are identical for every field in every scenario because there is one screen.

**The field widget** is the same for every field: value + provenance badge
(`auto`/`manual`) + actions *[recapture] [edit] [clear]*. A chapter row in the list is the
same mini-record with the same controls.

**The preview** renders from the draft — i.e. from the same bytes and strings that will be
written on commit. A mismatch between shown and stored (an I4 violation) is impossible
because there is one source. Consequently all value normalization (status vocabulary, year
extraction, count-stripping, lowercasing) happens **in the draft, client-side** — the
backend only validates.

**Commit** is an explicit user action; an atomic write (`tmp → rename`). Until commit the
vault does not change; a draft closed without commit simply disappears without a trace.

**Where the editor lives.** One draft, one editor component, two hosts. The **title page** is
the record's home: *Edit metadata* seeds the draft from the title and renders `MetadataEditor`
in two columns; creating a title is that same editor with nothing to seed from and no record
yet, so **Add title never opens the browser** — *Capture from web* does, on purpose. The
**capture dock** is the second host: the same draft, the same component in one column, plus the
per-field pick buttons that only mean anything over a live page. On the title page, metadata
editing and contents editing are mutually exclusive — entering one leaves the other, so what a
commit applies to is never ambiguous.

## 5. Provenance — where each field came from

Every field carries an origin mark: `auto` (filled by capture) or `manual` (typed or
corrected by a human).

One rule: **automatic capture may write only into fields whose origin is `auto` or which
are empty; `manual` fields are untouchable.** That is the whole of I3 — not an `if` in the
right place, but a merge invariant.

The library's **rules** (design/metadata-management.md) do not bend it: a captured value
passes the rules BEFORE it reaches the draft, and what they make of it is still `auto` —
the next capture makes the same thing. A bulk operation changes values, never their origin —
except the library's bulk editor, which is the owner editing those titles: what it changes
becomes `manual` (design/bulk-edit.md).

Critically, **provenance is persisted in the vault**, inside `title.json`, not only in the
draft. Otherwise I3 would only hold within one session. The real scenario: the user
captures a title, hand-fixes a bad name, commits; a week later opens the same page and
recaptures to fill the empty fields. The new snapshot merges into a draft seeded from the
vault — and the week-old manual fix is protected exactly like a fresh one. Along with
origin, a field stores its source URL and recipe version — cheap and useful for diagnosis.

## 6. The recipe — teaching a site

"Teaching" is a **recipe per domain**: a map `field → extractor`, stored separately from
titles but IN THE VAULT (`recipes.json`), versioned. It is knowledge about the sites this
library was built from, so it travels with the library: a vault carried to another machine
arrives knowing its sites, and two libraries never share — or overwrite — each other's
recipes. One recipe covers a title page's
fields; a separate rule covers the chapter list (a "chapter row" selector + sub-rules
`id / num / title / url / lang / group / date` relative to the row). The same store keeps
the `pages` rule of page capture (§9) and `hidden` — the registry fields this source does
not offer, which is a fact about the site, not a user setting.

**Interaction:** teach-me mode — the user clicks an element on the page; the app
generalizes how to find it (the pick inspector: DOM path, match-on toggles, scope,
position, cleanup, live truthful preview). Teaching happens once per site and applies to
all of its titles; recipes live on disk, so they survive reload and restart.

**The owner's layer over the sources** — which group a site sits in and the groups' order,
the bookmarks kept on it and the folders they are in, whether it is frozen or removed — is not recipe material (a recipe
is what longbox LEARNED; a bookmark is where the owner likes to start), but it describes the
same library's sites, so it lives beside the recipes (`sources.json`). Everything else the app
keeps lives in the vault too (design/vault-home.md) — the window's settings, transfers, caches,
and the embedded browser's own profile, where the site's session (cookies) stays (§2). The app's
folder on the computer keeps only where the vaults are.

**Resilience** (§7.2 — "independent of any single technique"): a field's extractor is not
one rule but an **ordered list of candidates** — e.g. picked CSS selector → row-label
anchor (the value beside a label such as "Status", wherever that row moves) → structural
path → OpenGraph/JSON-LD fallback. Capture tries candidates in order and records which
one worked. When a site's markup changes, the field arrives in the draft *empty* — an
expected, normal state, not an app error. The user re-teaches one field; the recipe
updates; every title on that site benefits.

## 7. Capturing the chapter list on dynamic pages

Automatic pagination crawling is rejected on principle: it is brittle and conflicts with
I6. Instead — **accumulative capture**:

- the draft's chapter list is a set deduplicated by chapter id;
- the user pages through the site themselves (pagination, infinite scroll, "show all" —
  irrelevant); at each step the action **"add visible"** merges the currently visible rows
  into the draft; duplicates are ignored;
- a counter shows "N chapters collected"; commit happens when the user decides it's enough.

A human drives the pace → tight request loops are impossible by construction. The model is
identical for any pagination mechanism because it knows nothing about pagination — only
about "rows visible now".

## 8. Vault: shape on disk

```
library/
  index.db                  # rebuildable cache (never authoritative) + the bulk-run journal
  vault.json                # the vault's identity (id) + one-time migration markers
  fields.json               # this library's own metadata fields (registry additions)
  authors.json              # author favorites (user layer, vault-level)
  recipes.json              # what longbox learned per site (§6) + the page-capture filter
  sources.json              # the owner's layer over the sites: groups, site order, homepage, folders, bookmarks, frozen, removed
  rules.json                # what a value becomes on its way in (design/metadata-management.md)
  .pages/<vocabulary>.json  # what the owner wrote about values, + images/ (design/value-pages.md)
  downloads/               # what the browser downloaded with nothing armed (design/subtitles.md)
  health.json               # what was done to this library + the last check report
  settings.json             # the homepage + the window's preferences (design/vault-home.md)
  .longbox/                 # the app's working files: lock.json, browser/ (the embedded
                            #   browser's profile), state.json, partial-downloads/, adblock/,
                            #   cache/thumbs/
  <type-shelf>/             # one per type (manga/, image-set/, …); typeless → other/
    <title-id>/
      title.json            # layered: meta + provenance + chapters + user
      cover.<ext>           # the first cover; more as cover-2.<ext> … cover-8.<ext>
      chapters/
        <chapter-id>.zip          # page media — ALWAYS a plain zip; ComicInfo.xml inside
        <chapter-id>.<video-ext>  # an episode, stored as the file it arrived as
        <chapter-id>.json         # sidecar: provenance, digests, revision, page keys, video facts
        <chapter-id>.poster.jpg   # the frame a tile wears
        <chapter-id>.sheet.jpg    # the 3x3 contact sheet a preview shows
```

`title.json` (schema 6):

```jsonc
{
  "schema": 6,
  "meta": {                       // written ONLY via draft → commit
    "title": "…", "alt": "…", "authors": [], "characters": [], "studio": [],
    "type": "manga", "status": "ongoing", "year": "",   // type/status stored lowercase
    "genres": [], "tags": [], "flags": {"adult": false, "ai": false, "censored": false},
    "desc": "",
    "coverSource": "",            // URL the FIRST cover's bytes were captured from
    "source": {"domain": "", "url": ""},  // where this title is captured from
    "chapterOrder": "auto",       // "auto" = by number; "manual" = this array's order
    "custom": {"<field-id>": "…"} // user-defined fields (fields.json); text or list
  },
  "provenance": {                 // per meta-field origin
    "title": {"origin": "manual"},
    "desc":  {"origin": "auto", "url": "https://…", "recipeVersion": 3}
  },
  "chapters": [                   // scraped records; one row per translation
    {"id": "ch-93-1a2b3c4d", "num": "93", "title": "…", "url": "…",
     "lang": "EN", "group": "…", "date": "",
     "section": "Vol. 10"}          // the part of the work it belongs to; never its identity
  ],
  "user": {                       // written ONLY via instant write-through
    "fav": false, "rating": 0,
    "read": {"<chapter-id>": "read|reading|unread"},
    "position": {"<chapter-id>": 0.0},  // where it was left: an episode's second, a chapter's page
    "seen": {"<chapter-id>": "2026-12-14T18:40:12.345+00:00"},  // last opened; stamped by the vault
    "reader": {"mode": "pages", "fit": "height", "width": 720, "margins": 0}  // {} = never set
  }
}
```

**Two layers with different write semantics:** metadata (+ chapters) goes only through
draft → commit; the **user layer** (favorite, rating, read state, playback position, how the
reader shows the title) is
**instant write-through** with no draft — a star tap that demanded "commit your changes"
would be a mockery, and the reader writes progress in the background. The write code enforces the
consequence: a metadata commit merges *its* layer and never touches the user layer, and
both layers go through one serialized write point per title — otherwise editing a
description could roll back progress updated in parallel.

**The chapter id is special.** It is at once the dedup key (§7) and the stem of every file
the chapter owns. It therefore never changes: renumbering edits `num`, not `id`, and a new
row whose derived id is still held by a renumbered one gets a suffixed id instead.

**The index** is SQLite as a pure cache: updated incrementally after commit; a rebuild
command re-reads every title from disk and rewrites its row — each only while the row stands
as the rebuild found it, since the app is in use meanwhile and a newer write must win. A
corrupt index cannot lose content by construction (I7), because it never owned any.
It carries everything a listing needs — each title's **chapter media** (the sidecars) and its
**cover URLs** — plus the mtimes it saw them at, for one reason: **a listing must never touch
the filesystem**. On a vault that lives on a network share, one stat per title is the
difference between a screen that appears and a screen that arrives.

**A list is cards; a title is opened whole.** Listing a title whole means every chapter with
its media — tens of megabytes for a library of thousands, and a parse of every document. So
each row's **card** (`TitleCard`: what a grid, a value page or a picker shows — no chapters) is
written with the row, in `title_cards_v1`, and every value a filter or a facet asks about is a
row of `title_values_v1`: a listing is a join that sends stored JSON, a facet a `GROUP BY`, and
neither parses a document. Each entry that can be watched or read has its card too
(`entry_cards_v2`, design/watch.md), so Watch's feeds parse none either — nor does a browse axis, a hovered chip's peek or a value's spelling;
a value page reads the documents of the titles that hold the value, and no others. A whole title (`TitleOut`, which IS a card) is fetched when it is
opened, or for the detailed rows of the page on screen. The window keeps both: `store.cards`
(everything it has listed — what a picker or a name match searches) and `store.byId` (the titles
it has opened); every whole title it receives refreshes its card. Every card carries a `rev` that
moves with each write of its title: when the index has moved on (its `epoch`), the window asks
where the titles it holds whole are now and fetches again only the ones that moved — a whole
title is never patched from a card, so an edit is never seeded from a stale one. The side tables
are derived from `titles` alone: filled in place at the first read that needs them, and a row
written without them (by an older build) is found by its stamps — `touched`, `media_at`, `cover`,
read off an index of those columns, and for the entries the card's `rev` they were made at
(`entry_stamps_v1`) — never a document.

**The app is served from the index, and a launch checks only what the index cannot know.**
A launch opens the database and answers immediately. The index lives in the vault and every
write of longbox — from whichever computer opened it — updates it in the same breath, so what
it can miss is only what happened outside the app: a title folder added or removed by hand.
A background pass lists the shelves (one directory listing per shelf, no title opened), reads
the new titles and drops the gone ones — only the shelves whose folder moved since the last
settled session: a folder's time moves when an entry is added to it, removed or renamed, and the
session leaves each shelf's time in the index as it ends (`library/session.py`). On a network
vault that listing is the whole cost of a quiet launch: 2,600 title folders took eight seconds on
a cold NAS (owner, 2026-11-15), and the share answered nothing else meanwhile.

The whole vault is verified — one listing per title folder, re-reading only the titles whose
document, chapter directory or cover moved since they were indexed — when the index cannot
be trusted to be complete: it is empty (a first-ever open fills it there, which the UI shows
as progress), or the last session never settled. `.longbox/session.json` is written open at
launch and closed on the way out — with the index file's stamp, so an index another build
wrote since is not taken for the one left — and only when the launch's check finished, no index
write failed (`LibraryIndex.missed`), the vault never stopped answering and no write was cut
off. The shell's stop is a kill on Windows, which runs no shutdown, so before it the shell asks
the sidecar to close (`POST /api/close`): new requests are refused, the passes stop, the
writing requests on their way get a few seconds to land, and the library closes. A sidecar
stopped without that — a crash, a pass that would not stop — leaves the session open. An edit
made by hand INSIDE a title's folder waits for Settings → Maintenance → Rebuild.

Because the verification does NOT hold the title locks, its writes are guarded: a row built
from a document (or a chapter directory) older than the one already indexed is refused, so a
scan that started before a commit can never put the old state back on top of it.


**Why a plain zip:** atomic write of one file, and CBZ is the same container, so any
third-party reader opens it — the library outlives even longbox itself — and a simple
contract for our own reader.

## 9. Media download — the ARMED-DOWNLOAD handshake (landed)

Downloads follow the same principle as chapter capture: **the human drives the pace**
(I6 by construction — the user clicks the SITE'S OWN download button; the app never
fetches chapters itself):

1. In the capture panel's **Downloads tab** (a saved title only) the user fills the
   chapter identity (number, language, group) and **arms the next download**.
2. The Electron main process intercepts the next `will-download` from the embedded
   browser (so the file comes through the site's own session — I8), saves it to a temp
   path and hands it to the sidecar.
3. The sidecar attaches the archive to the matching chapter row (creating one when the
   captured list doesn't have it), recording the **download source per chapter**
   (`fileUrl` + `pageUrl`) — deliberately independent of the title's metadata source:
   different chapters and languages may come from different sites.
4. One arm = one download. A download nobody armed is kept in the library's `downloads/`
   when the library can use it, and refused otherwise (design/subtitles.md). Arms expire
   (15 minutes). The arm is consumed when the transfer STARTS, so the next chapter can be
   armed while one still streams.
5. A transfer paused, or interrupted by a quit, is remembered in the vault (`.longbox/state.json`) — the chapter
   it was claiming, its byte offset, URL chain and `ETag`/`Last-Modified` — and is resumed in its
   own record, which claimed its chapter when it first started; whether the range is honoured
   is the source's call.

Storage: page media is a **plain zip** (`chapters/<chapter-id>.zip` — CBZ is the same
thing, so any third-party reader opens it), converted at ingest when the site served
rar/7z and refused when nothing can read it; a single downloaded image is appended as the
chapter's next page; an episode is stored as the file it arrived as
(`<chapter-id>.<video-ext>`). Beside it, a sidecar (`<chapter-id>.json`): fileUrl, pageUrl,
filename, origName (the name the file arrived under — the vault renames every file to the
id), downloadedAt, kind, pages, size, rev, pageKeys, the digests below; for an episode also
container, playable, codec, audio (Matroska), profile (H.264/HEVC), faststart, duration, its
stills, and its playable copy — `copy` (what `<chapter-id>.play.mp4` holds) or `copyFailed`
(why there is none, against the bytes it was tried on); see design/playable-copies.md. Pages are the zip's image
entries in natural order; every page operation rewrites the archive atomically.

The sidecar also carries what the vault can PROVE about the file: `sha256` over every
byte (integrity), `content` over the ordered page images (the same chapter through a
repack or a renumbering, which is what duplicate detection compares), and `comicinfo`,
the mirror the archive last received. All three are stamped wherever the media is
written and never by a pass that only reads — a settled chapter is therefore skipped
without being opened at all. The one exception is explicit: a full check asked to
*baseline* records a first `sha256` (never `content`) for media stored before digests
existed, and reports it as exactly that.
Read state stays a separate axis in the user layer. An automated politeness queue is
deliberately NOT built — the armed handshake makes bulk fetching impossible.

**Page capture (the second lane, landed).** Sources that never serve a file are read the
same way, page by page: the user teaches once per domain which images on a reader page
are the pages (pick mode → the recipe's `pages` rule), arms ONE entry exactly as above,
and reads. Each page view is scanned; the vault is asked which page keys the armed entry
already holds and only the rest are fetched — with the browser session's cookies and the
reader page as referer, in the main process (a fetch from inside the page is bound by the
site's CORS). Keys are the images' **file names**, kept in the sidecar (`pageKeys`),
because CDN URLs carry rotating tokens; so re-reading a chapter downloads nothing. The
human still drives the pace — nothing is crawled ahead.

**Scanning and storing are decoupled**, because a reader flips faster than a page stores:
a scan reports as soon as the page's images have a size and again until the set holds
still, and everything it reports is QUEUED. Each queued page carries the entry it was
scanned for, so a queue outlives the chapter being finished and drains into the right
one; only a failed capture (the entry is gone) discards it. Nothing is skipped because a
previous page is still downloading — that is what left gaps.

**A document's shape is versioned.** `title.json` carries a `schema` number, and a build
that reads an older one upgrades it on the way IN (`library/migrations.py`), never on disk —
the next commit persists the new shape. A document from a NEWER build is left untouched: the
user may still open that library elsewhere. The vault outlives any single build, so changing
its shape is a migration step, not an edit.

**Everything cached is keyed by a version that cannot repeat.** Page images and covers are
served with a long cache lifetime and are cached again on disk as downscaled previews, so a
version that stays equal across an edit shows the user the file they just deleted — which
reads as the app losing their work. Page COUNT cannot serve as that version (delete two
pages, add two), nor can a file timestamp (a copy carries it over, a share rounds it, two
writes share a tick). A chapter is versioned by `revision.size.pages` from its sidecar, where
the revision is a counter every page operation bumps; a cover by `mtime.size.ext`, and a
cover write that would land on the previous stamp moves the timestamp itself; an episode's
stills by a version of their OWN, never the media revision — bumping that would re-point the
`<video>` of an episode that may be playing right then. That version is `stills.digest`: a
counter every cut bumps, plus a digest of the stills actually stored (`stillsSha`, one per
kind). The counter alone repeats — a re-ingest rebuilds the sidecar and a delete takes it
away, so the next cut is `1` again, and it need not be the same picture even from the same
file (a tile's poster and a sheet pass's poster are different frames). ONE version serves the
URL and the server-side cache, so the editor, the reader and the library grid can never
disagree about what a page is. All three live in `library/versions.py`, whose `cache_key`
REFUSES a key without a version — a new cached artifact cannot quietly opt out of the rule.

**A chapter id is assigned by the vault, never proposed by a client.** A commit can adopt an
existing row's id (§7), so an id derived on the client is a guess that the vault may not
share — and media addressed by that guess lands nowhere. The client sends the identity
(num + language + group) with an empty id; `Library.chapter_id_for` is the only derivation
in the app, and `_free_id` suffixes it when a renumbered row still holds the derived id.

## 10. The reader (landed)

The reader reads **only the vault** — opens the chapter zip, or streams the episode file by
range — and writes read state and playback position into the user layer write-through. The
network does not exist as a dependency in the reader, so "reading offline" is not a mode
but the only way it works (I7).

## 11. Automatic vs explicit

One rule: **ephemeral — automatic; persistent — explicit.**

| Action | Mode |
|---|---|
| Page snapshot, filling the draft via recipe | automatic (cheap, self-reverting) |
| Commit to the vault | explicit button |
| Binding a download (archive or page capture) to a chapter | explicit arm; one arm = one chapter |
| Grabbing the pages of a view once capture is armed | automatic (the human still turns the pages) |
| User layer (star, rating, progress) | instant, no confirmation |

## 12. API surface

The routers (`backend/app/routers/*.py`) are authoritative; this is the map of families.

```
GET    /health                    open, pre-guard: echoes sha256(token) for the shell's handshake

GET    /api/library?…             the cards of a selection (TitleCard: no chapters), kept by the index
GET    /api/library/titles?ids=…  whole titles, for the rows a list shows open
POST   /api/library/revs          {ids} → where each is now: the window refetches only what moved
GET    /api/library/count · /api/library/facets
GET    /api/browse/{field_id}     the library grouped along any list field
POST   /api/authors/{id}/favorite author favorites (user layer, vault-level)

GET    /api/titles/{id}           flat DTO + provenance map
POST   /api/titles                commit a NEW draft   {meta, chapters, provenance}
PUT    /api/titles/{id}           commit a draft into an existing title (meta layers only)
DELETE /api/titles/{id}
PATCH  /api/titles/{id}/user      write-through user layer {fav?, rating?, read?, position?, seen?, reader?}
                                  (reader, position and seen alone leave the "updated" order)
GET    /api/watch/history         Watch: what was opened, the last first {entries, titles, next};
                                  ?cursor= the next page, ?kind=video|pages|set
POST   /api/titles/{id}/cover     cover bytes captured in page context (base64 + source URL);
                                  or {url, referer} → server-side fetch, only for a window
                                  with no shell (in the app the shell fetches it and sends bytes).
                                  {append:true} stores one MORE instead of replacing the first
DELETE /api/titles/{id}/cover?i=  one cover by position; without `i`, every one of them
GET    /api/titles/{id}/cover?i=&w=  the stored bytes (`i` defaults to the first; `w` downscales)
PUT    /api/titles/{id}/covers    reorder {order:[…]} — the covers' CURRENT positions

…/titles/{id}/chapters/
POST   import                     attach a file from disk: by chapter id, or num/lang/group
POST   {cid}/pages/known|capture  page capture: which keys are held · append the rest
POST   {cid}/pages/add|move|reorder|delete    page operations (atomic archive rewrites)
GET    {cid}/pages · {cid}/pages/{index}      the page list · one page (`w` downscales)
GET    {cid}/video                episode bytes, Range-served in windows
POST   {cid}/video/meta           duration, as the window measured it
GET/PUT {cid}/frames/{kind}       an episode's poster / sheet, cut by the window
DELETE {cid}/media · {cid}        the media only · the entry with its media

GET/PUT/DELETE /api/fields…       the per-library registry (custom fields, usage, retype)
GET    /api/sources · PUT/DELETE /api/sources/{domain}   sources, in the owner's order, + their prefs
                                                       (group, homepage, folders, bookmarks, frozen)
PUT    /api/source-layer · POST /api/sources/remove     several sites, the groups and the order of sites
                                                       in one write · several sites removed
GET    /api/source-groups · POST …/rename · …/delete    group names, in the user's order
GET    /api/recipes · GET/PUT/DELETE /api/recipes/{domain}   versioned candidate-based recipes
GET/PUT /api/page-filter          what page capture accepts as a page
/api/metadata/…                   values across a scope, bulk operations (preview, run, history,
                                  revert) and rules — design/metadata-management.md §9

/api/downloads                    GET list · POST/DELETE /arm · POST /start ·
                                  POST /{id}/progress|complete|failed|interrupted|resumed · DELETE /{id}

GET    /api/settings · PUT /api/settings/homepage · DELETE /api/settings/libraries
GET    /api/settings/prefs · PATCH /api/settings/prefs   the window's preferences (settings.json)
GET    /api/settings/pass/status · POST /api/settings/pass/stop · GET /api/settings/library/status
POST   /api/settings/check|normalize-archives|comicinfo|leftovers|rebuild   the vault passes
GET    /api/settings/health · /api/settings/gaps
```

Gone: `/api/import` and the server-side HTML extraction engine. Extraction happens in the
page (rendered DOM, candidate order, lazy-load-resolved images); the backend stores and
validates. The wire DTO stays flat/camelCase so the library UI consumes it directly.

## 13. Module layout

One map, kept current: `ARCHITECTURE.md` § Module map.

## 14. Invariant → mechanism map

| Invariant | Guaranteed by |
|---|---|
| **I1** single-purpose state | three domains (§2): every piece of state has one owner and one lifetime |
| **I2** navigation is inert | the draft is built from a snapshot and holds no reference to the live page (§3) |
| **I3** no clobbering | per-field provenance persisted in the vault (§5); auto-merge cannot write into `manual` |
| **I4** truthful preview | the preview renders from the draft — the same bytes that get committed (§4); normalization lives client-side |
| **I5** consistent controls | one universal field widget; capture and edit are one screen with different seeds (§4) |
| **I6** good citizen | a human drives pagination (§7) and every download: one arm = one chapter through the site's own button, and page capture fetches only the pages the human opens (§9) — there is no crawler to throttle |
| **I7** offline & rebuildable | the vault is primary, the index a cache with rebuild (§8); the reader has no network dependency (§10) |
| **I8** trust boundary | login only on the site, the app owns only the session (§2); media through the browser session (§9); loopback-only API |

## 15. Phases

All three have landed.

1. **The refactor:** vault v2 + layered `title.json` + provenance; recipes v2; draft
   store + shared MetadataEditor; real browser + snapshot capture + pick inspector v2;
   accumulative chapter-list capture. No legacy migration — the prototype's data format is
   abandoned.
2. **Download:** the armed handshake and page capture (§9) into `chapters/<id>.zip` or the
   episode's own file, with sidecars. It landed without the politeness queue and the chapter
   state machine first planned: the human drives every download, and a chapter's state is
   derived from its media and the user layer.
3. **Reader:** vault-only, write-through progress (§10).

Since then the model has grown without changing shape: episodes as chapters, the field
registry (`design/metadata-model.md`), several covers per title, and the vault passes that
check it (`ARCHITECTURE.md` § Integrity).
