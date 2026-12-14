# Roadmap

Where longbox is going, release by release. Every larger item starts as a design note and, for
anything on screen, a mockup in [design/](design/) that the owner approves first; what has shipped
moves to the [changelog](CHANGELOG.md). What longbox will not do is at the end.

## Next

**Watch** ([design/watch.md](design/watch.md)): a level above the library, laid out as a media
host — its unit one episode or chapter, feeds that keep coming, a watch page with the series and
what comes next beside the stage, a page for every value, recommendations worked out from the
vault alone. In four phases, each a release:

1. the entries in the index, and a history of what was opened and where it stopped — in;
2. Watch for video: its world, strip and rail, Home, Following, History, Later, the watch page and
   the search — in, with chapters and sets read on the stage and a page for every author and tag;
3. Watch for pages: one page surface shared by the reader and the stage, spreads and fits on the
   stage; Theater;
4. following: the channel page proper, Explore, Not interested; Watch's tabs back at the next
   launch.

**Then**:

- **Polish, second pass**: the views of content — the grids and their variations — each from an
  approved mockup on the design system the first pass (3.7.0) built.
- **OPDS.** The vault served to readers on other devices — KOReader, Panels, Chunky and the rest —
  over the local network.
- **Saved filter sets.** A combination of filters kept under a name, a click away.

## Alongside, a step per release

- **Linters in CI**: ruff for the sidecar, eslint for the UI and the shell — first a rule set the
  code already passes, then tightened. `no-redeclare` replaces `shell/modules.test.js`.
- **A UI smoke test in CI**: the off-screen Electron run that takes the project page's screenshots
  (`tools/screenshots.py`) already drives the real app through thirteen scenes over a generated
  vault; it becomes a test that fails when a scene does. It also starts the real shell twice over
  the same app folder, as a user does: 3.5.0 to 3.6.1 opened no vault after the first start.
- **Unit tests for the window's logic** — landed in 3.7.0: Vitest, run in CI with the type-check,
  over the pure modules where a mistake costs most — `data.ts` (chapter order, title matching,
  addresses), `normalize.ts`, `tabstrip.ts`, `local.ts` (what a stored preference is accepted as)
  and `updates.ts`. From now on a change to one of them comes with its test, as the sidecar's do.
- **The monoliths, split by plan — one cut a release.** A file over 1,500 lines does not grow: new
  code for it goes into the module it is being split into. The first cut — the vault's health out
  of `library/service.py` into `library/health.py` — landed in 3.4.0. 3.5.0 took smaller ones out
  of `store.ts` (the confirmation dialog into `confirm.ts`, a restart's guards into `restart.ts`)
  and gave the shell its first tests, run in CI. 3.6.0 took navigation — places, tabs, Back and
  Forward, the openers — out of `store.ts` into `nav.ts` (1,610 → 1,140 lines). The rest, in order:
  1. `views/TitleView.vue` (1,700): the contents column — tree, edit mode, adding entries — into
     `TitleContents.vue`, and the pages pane into `PagesPane.vue`;
  2. `library/service.py` (2,060): chapter media — downloads, page capture, folder entries, the
     media sidecar's one writer — into `library/chapters.py`, and episodes' subtitles and stills
     into `library/episodes.py`;
  3. `library/vault.py` (1,600): the vault's documents (`read_doc`, `doc_transaction`, the
     library's own files) into `library/docs.py`;
  4. `store.ts`: the activity pollers (downloads, the vault pass, paused imports) into
     `activity.ts`, and the user layer's write-through into `userlayer.ts`.

  `views/BrowserView.vue` (1,250) and `shell/main.js` (1,250) are next in line once these land.
- **Accessibility**: a name for every icon-only button, visible keyboard focus.

## Later

- **Signed builds** — Windows through the SignPath Foundation's program for open-source projects or
  a Certum open-source certificate, macOS through the Apple Developer Program — and with them,
  updating in place.
- **Storage beyond a folder** (S3, WebDAV), behind the vault's own interface.

## Not planned

longbox ships no content and no code for any particular website: no built-in scrapers, source
catalogs, shared recipe packs, online metadata services or tracker sync. It is a vault, not a
media server — nothing streams to a TV or a phone beyond OPDS above. The interface stays in
English for now.
