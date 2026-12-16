# longbox — Watch: a media host over the vault

Status: **approved** (2026-12-14) with its mockup `design/watch-mockup.html` (third draft) and
the decisions in §10; built in four phases (§9).
Builds on `design/navigation.md` (places, tabs, Back and Forward) and `design/value-pages.md`
(a page for every value).

## 1. What the owner asked for (2026-12-13)

A level above the library, made for watching and reading rather than for keeping:

- its unit is not a work but **one episode or one chapter**;
- a **platform to watch on**, after YouTube, iwara and their kind, but as much for image sets,
  manga and comics as for video;
- **a section of its own, with its own tabs**: a tab is the home page or the page of a tag, an
  author, a collection — any field that has pages;
- **the home page** is the way into search, and recommendations;
- **a click on an episode or a chapter** opens the player, with recommendations and related works
  beside it or under it (YouTube's watch page);
- the section stands **above the library** in the rail.

**The drafts, and what they taught:**

- The first (2026-12-13) was raw: buttons scattered over the page, the search alone in the middle,
  recently watched above the recommendations, a rail with no clear logic.
- The second (2026-12-14) laid every screen out as the library's — a band with Back and Forward,
  counts, an order dropdown, densities and a Filters panel of its own, a pager in the foot. The
  owner: that drags the library's format into a media host.
- **So Watch is laid out as a media host**, not as the library. It takes its forms from the
  platforms it is after — a feed that keeps coming, chips over it, the watch page, the channel and
  the playlist pages — and draws them with the app's parts. It invents no format of its own.

## 2. What it lists

An **entry** is what a title holds: an episode, a chapter, a comic issue, an image set. It is the
platform's unit, as a video is YouTube's.

- A work of **one entry** — a film, a clip, a single image set — is shown as itself: its name is
  the work's, not "Episode 1".
- **A clip** (`.tile.clip`) is the card for an entry:
  - a 16:9 picture: the episode's poster, the chapter's first pages side by side, a set's first
    pictures;
  - its length in the corner (`23:41`, `24 pages`, `64 pictures`), how far you got along its foot,
    **New** while it is unseen and less than a week in the vault;
  - under it, the author's face (to their page) beside three lines: the name
    (*Moss Street Almanac — Chapter 32: Paper lanterns*, two lines kept), the people, and when
    (*Volume 4 · 3 days ago*, *stopped at page 10*, *watched yesterday*);
  - **⋯** on hover: why it is offered (on Home), Later, open in a new tab, go to the series or the
    author, Not interested, open in the library.
- **A series** not yet started is one card: the clip of its first entry with the others stacked
  behind, its count in the corner (*24 episodes*), and *View the whole series*. A click plays the
  first entry with the series beside it, as a playlist does.
- **Beside its text**, the same clip makes the rows of search, History, a series and what comes
  next on the watch page.

## 3. Where it lives, and how it is laid out

**Watch** is a world beside the library and the web: **the first rail item, above Library**, with
its own strip in the title bar, as the web has.

**Every Watch screen** has the search on top and the page under it:

- **The search** is the first thing at the top left, as wide as a search on such a site is, on
  every screen (§4).
- **Feeds keep coming.** A feed shows its first cards, and more come as you scroll; stand-in cards
  hold the place while they load. There are no pages, no pager, no counts in a band.
- **Filters are chips** over the feed, one line that the arrows scroll: what you see is what you
  pick. There is no Filters panel and no order dropdown; where an order matters, it is a chip
  (*Latest*, *Top rated*, *Oldest*).
- **Back and Forward** at the page's edge, beside the search — the app's own ‹ ›, a right-click on
  ‹ listing the steps; the mouse's side buttons and Alt+← / Alt+→ do the same. (The first build had
  no buttons, as drawn; without them there was no visible way back — the owner, 2026-12-16.) Back
  finds the page as it was left: the same feed as far as it had come, scrolled where it was.
- A page that has something of its own to do says it in its head: History's *Pause the history*
  and *Clear the history…*, Following's *Manage*.

**The rail** is Watch's guide:

- **Home**, **Following** (a dot when something came).
- **You**: **History**, **Later** (its count), **Favourites**.
- **Following**: every value you follow, with its face and a dot when something came;
  **All you follow**.
- **Explore**: **Authors**, **Tags**, **Studios**, **Characters** — the fields with pages, each a
  directory of faces.

**A click stays in the tab** (D2): a card opens the watch page in the same tab, a face its page, a
series its page; the mouse's back button returns. A middle-click (or Ctrl+click) opens the same
thing in a new tab behind, as everywhere in the app. **+** opens a new tab on Home. A tab's label
says what it shows: *Home*, *Noor Vance*, *Harbour of Small Ghosts · 7*, *“sea”*.

## 4. Home, and the search

- **Home is recommendations**, one feed of what you have not started — a series by its stacked
  card, a work of one entry by its clip (§7).
- **The chips over it**:
  - **All**;
  - **Continue** — what you stopped in, and the next entry of each series you are in;
  - **New to you** — what came in the last two weeks and is unseen;
  - the **kinds** the vault holds: *Anime*, *Manga*, *Manhwa*, *Comics*, *Videos*, *Films*,
    *Image sets*;
  - **your values** — the tags and people that weigh most in what you like.
- **Why a card is there** is in its ⋯: *By Noor Vance, whom you follow and rate highly*.
- **The search**:
  - focused and empty, it offers your recent searches;
  - as you type, it offers the search itself, then the values and the series whose names match —
    a value or a series opens its page at once;
  - Enter opens the results in the tab: a matching value first (its face, counts and **Follow**),
    then matching series (stacked rows), then the entries, as rows with their description.
  - Chips over the results: *All*, *Videos*, *Chapters*, *Image sets*, *Not seen*,
    *Recently added*.

## 5. The watch page

- **The stage**, top left: the player for an episode, the reader for a chapter, the pictures with
  a filmstrip for a set.
  - A video's stage is 16:9 at the column's width.
  - A chapter's is as tall as the window allows; it reads a page, a spread or a strip, as the
    reader does now.
  - Its controls are the player's: play, next, volume, time, **Autoplay** (a switch: the next entry
    starts at the end, or the last page leads on), subtitles, settings, **Theater** (T: the whole
    width), full screen (F).
- **Under the stage** (redrawn 2026-12-16, `design/watch-page-mockup.html`: the first build had
  a favourite and tags of its own drawing, the language put where there was room, and half of the
  record; a draft that copied the library's title card in said the name and the author twice and
  stood the buttons on two levels):
  - the entry's name, large;
  - **one row**: who made it at the left — its authors, or its studio when it names none, each to
    their page; the place stays empty when it names neither — and at the right every button of the
    page: your **rating**, **Mark watched** / **Mark read**, **Favourite** (★, the library's own
    mark), **Later**, **Reader** (not for an episode), **Library**, and at the edge the
    **translation** on the stage, as a list. Every button has its word, or — where the row would
    not hold them — none has. The row keeps its shape: the translation's list stands on every entry
    of a series that has one anywhere, and the mark's two words share their room;
  - **one box**: everything the record holds, said once — type, year, status, flags, section, when
    it came; the description; genres and tags as chips; then a cell a field: studio, cast, other
    names, **your own fields**, the source, long texts last. It is the title page's record
    (`facts.ts`; a field hidden there is hidden here), and each value opens its page in Watch.
- **At the right** (under it all in a narrow window), `SideList` — one list of two, switched between
  in its head (2026-12-16); a switch with nothing behind it stays, disabled, so the head does not move:
  - **the entries of the work on the stage**, as a playlist: its name (to its page), *7 / 12* — or
    *12 episodes* where the entries have names instead of numbers, and then no number leads a row;
    in order, the open one marked. The page starts with it when there are several;
  - **what its maker made**, every work of theirs, the one that got something last first and each
    work's entries in their order, this one among them: the first author with anything else, then the
    studio (`watch.by_maker`). A work of one entry starts with it.
  - *Autoplay* goes on down the list shown, from an episode to an episode.
  - **An entry picked from it changes the stage alone** (`stepBeside`): the list and what comes next
    were made for the entry the page was opened with (the place's `side`) and stand. Only what is
    opened from elsewhere — a recommendation among them — makes the column anew.
  - **chips**: *All*, *From Rin Aoyama*, the work's tags, *Not seen*;
  - **what comes next**: a feed of clips beside their text, close to this work, that keeps
    coming.

## 6. The other places

- **A value's page** is a channel. It is the page the library already has — picture, description,
  links — written once and shown in both.
  - Its banner (the value's picture, or a wash of its works' colours; a tag has none), its face,
    its name, *Author · 3 series · 71 entries · 33 seen*, a line of the description with *…more*,
    **Follow** and ⋯ (its page in the library, edit the page, not interested).
  - Tabs: **Entries** and **Series**; chips: *Latest*, *Top rated*, *Oldest*; the feed.
- **A series** is a playlist:
  - at the left, a head in the cover's colours: the cover, the name, the author (to their page),
    ★ and ⋯, *Manga · 48 chapters · 31 read · updated 3 days ago*, **Continue · Chapter 32** (or
    **Start**) and **Shuffle**, the description;
  - at the right, its entries in the work's order, under their volumes or seasons, the one you are
    at marked.
- **Later** is a playlist too: **Play all**, **Shuffle**, the entries in the order put by, dragged
  to reorder.
- **History**: its head with **Pause the history** and **Clear the history…** (asks first; the
  read and watched marks stay); chips by kind; rows by day — *Today*, *Yesterday*, *This week*… —
  each with where you stopped, and ✕ to take one out. Paused, the page says so.
- **Following**: what came from what you follow and from your favourite works, newest first, by
  *Today*, *This week*, *This month*, *Older*; chips by kind; **Manage** opens *All you follow*.
- **Favourites**: your favourite works (★), here and in the library.
- **Explore**: a field's values as faces, with their counts and **Follow**; chips for the order.

## 7. Recommendations

Everything is worked out in the sidecar from the vault's own index. Nothing leaves the computer,
and nothing is fetched (the scope rule).

- **What you like** is a weight on every value — person, tag, genre, studio, character, your own
  list fields. It comes from the titles you:
  - rated (above three counts for, below against);
  - marked favourite;
  - finished;
  - saw lately (fading over about a month);
  - and it comes from the values you follow.
- **A rare value counts more** than a common one: a value on 3 works says more than one on 300.
- **A work you have not started** scores what its values weigh, plus a lift for what is new.
  - A series stands for itself by its first entry.
  - **Not interested** takes a series out for good, until Settings › Watch gives it back.
- **The feed keeps variety**:
  - one card a series;
  - no more than two of eight from the same person;
  - a few unseen works from outside what you like, so the feed is not a mirror.
- **Its reason** is the value or the title that lifted it most, in the card's ⋯.
- **With nothing yet to go on** — no marks, no history — Home is the newest of each kind.
- **Settings › Watch**: *Not interested…* (to give back), *Start over…* (forgets what was learned,
  keeps your marks and history), the history's pause.

## 8. What the vault keeps, new

What is new is written the way the user layer already is: instant, in the title's own document,
never by a meta commit.

- **Per entry, in the user layer**:
  - when it was last opened (`seen`);
  - where you stopped: a video's second (`position`, as now) and now a chapter's page too.

  It is written on leaving and every half minute, never on each page turn. Like the reader's
  preferences, it does not move the title in "Recently updated".
- **Follow** is the favourite mark people already have (`authors.json`), given to every value
  with a page.
- **Later**, **Not interested**, **the history's pause** and **the recent searches** live in one
  vault document, `watch.json`. What Watch offered lately — on Home, beside the stage — is a tuning signal, not the user's: the
  index keeps it (`offered_v1`, beside the journal, kept across a rebuild), so scrolling Home never
  rewrites the document that holds Later.
- **The index** gains an entry's card beside its title's (`entry_cards_v2`): kind, number, name,
  section, language, added, length, read state, position, last seen, and the stills' version. It
  is written with the title's row, as every card is, so a feed never opens a document.

## 9. How it is built

**Backend:**

- `library/watch.py`: the feeds, related, search and suggestions over entries, the scoring;
- `routers/watch.py`: `/api/watch/home`, `/following`, `/history`, `/later`, `/search`,
  `/suggest`, `/related`, `/maker` — each a feed that takes a cursor and returns the next cards;
- the entry cards in `index.py`.

**Window:**

- `watch.ts` holds the Watch tabs and their places — a third strip beside `nav.ts`'s and
  `browser.ts`'s.
- `views/WatchView.vue`, with `WatchHome`, `WatchPage`, `WatchChannel`, `WatchPlaylist`,
  `WatchHistory`; `WatchFeed` loads the next cards when its last ones come into sight.
- `ClipTile.vue` draws the card, from what `EntryPreview` draws now.
- **The card's picture** (2026-12-16): one 800×450 file an entry, composed by the sidecar
  (`library/pictures.py`) and made ahead; a feed's items carry its 32×18 stand-in (`tiny`), so a
  card looks like something before its file is read. A chapter's card used to ask for four pages at
  sizes of its own, each a read of the archive — 28 files opened for one card at its first look,
  and a vault on an HDD paid that for every card Home drew.
- **The parts grow variants** in `styles.css`, not local copies: `.tile.clip` (with `.beside` and
  its sizes), `.chip.big` (a chip as tall as a control, for the line over a feed), `.av.s120` and
  `.av.sq` (a value's face on its page; a tag's is square).

**The stage:**

- `VideoSurface` is already embeddable.
- The page reader is not. Today it is the whole-window `ReaderView`, which reads global state,
  so it is split first: `PageSurface.vue` (a chapter's pages: page, spread, strip, the keys) and
  the reader's own chrome around it.

No file over 1,500 lines grows: `TitleView.vue` and `library/service.py` are not touched.

**Phases**, each a release the owner can use:

1. **The entries in the index, and the history** — done 2026-12-14.
   - Entry cards (with the rev they were made at, so an older build's leftovers are found),
     `seen` and a chapter's page in the user layer.
   - The episode that was marked watched when opened (§11) — fixed first.
   - The history's feed, `/api/watch/history`, with its tests. The other feeds come with the
     screens that list them.
2. **Watch, for video** — done 2026-12-14.
   - The world, its strip and its rail; Home, Following, History, Later, Favourites, and their
     feeds. A ranking is worked out on its first page and kept under the cursor's token, so the
     next pages are slices of one order and an entry opened meanwhile shifts nothing.
   - The watch page with the player and the series; the search.
   - As the owner used it (2026-12-14), it changed:
     - **the unit is the entry everywhere** — Home and what comes next rank episodes and chapters,
       a work's in its order, each a step (`SERIES_STEP`) below the one before; the translations
       of one label are one card, in the language last opened (`entry_cards_v2` holds `num` and
       `lang`); the playlist is one row a label, with the language picked under the stage;
     - **Home is drawn, not sorted**: a work's worth, measured against how far apart the works
       are, is how likely it comes early (a Gumbel lot each, drawn anew for each Home), and a work
       Home offered and you did not open since sinks — the index keeps what Home offered
       (`offered_v1`: a count fading by half in three days, let go after two weeks without an
       offer, started over once the work is opened). A sorted Home showed the same cards every
       time;
     - **what comes next** has plain rules: the same kind first, then the work's people, then its
       rarer values, then what you like — the closer the likelier to come early, drawn anew for
       each work opened, with what was offered and passed by sinking, as on Home (2026-12-16: sorted,
       it was the same few beside every work). It keeps to the type of the work open (2026-12-16) until
       the *Type: manga* button beside the filters is let go; a type picked in the filters takes
       its place. Chips and the library's **Filters** narrow it, as they do
       Home (the filters are the library's own block, kept with the tab: beside the stage they, the
       chip and the type hold from entry to entry, and a tab opened from this one starts with a
       copy);
     - **a click stays in the tab** (D2), from every list alike — for two days a card opened a tab
       of its own, as there was no visible way back; Home, the author and the tag pages now step
       like the rest, and a middle-click opens a tab behind. Back brings a list back as it was
       left, so Home is drawn anew only when it is asked for again (the rail's Home, where it
       stands or from elsewhere). Another entry of the same work keeps the page (`screenKey`): the
       playlist and the scroll stay;
     - **a chapter, a strip or a set reads on the stage** (`PageStage`: a page at a time or one
       strip, the left third back, the reader's keys) — pulled in from phase 3;
     - **an author's or a tag's page** in Watch — its counts and its entries, newest first, by
       kind — pulled in from phase 4; the search finds works by a value they hold, and a value
       it offers opens its page;
     - the search sits in the middle of the top, as a media site's does; cards are wider.
   - Not yet: Theater, the rail's *Following* list and Explore, *Follow* on the watch page, the
     history's pause and clear, Watch's tabs coming back at the next launch.
3. **Watch, for pages.**
   - `PageSurface` out of the reader, shared by the reader and the stage (the stage has its own
     for now); spreads and the reader's fits on the stage.
   - Theater and full screen for a video.
4. **Values' pages and following.**
   - The channel page proper (its picture, description, Follow), Explore, Follow on every value.
   - Not interested, Start over, the history's pause and clear.

## 10. Decisions (approved 2026-12-14)

- **D1 — Its name and place.** **Watch**, the first rail item, above Library, with
  its own strip.
- **D2 — Where a click goes.** Inside Watch, a click stays in the tab, as on YouTube;
  the mouse's back button returns, a middle-click opens a new tab. The library keeps its own rule:
  there a value opens its own tab.
- **D3 — The unit.** An entry — episode, chapter, issue, set. A work of one entry is
  shown as the work; a series not started, as one stacked card.
- **D4 — The layout.** A media host's — the search on top, feeds that keep coming,
  chips for filters and order, the rail as the site's guide (Home, Following, You, what you
  follow, Explore). No band, counts or pager. (Back and Forward, and the library's Filters, were
  added as it was used — §3, §9.)
- **D5 — Recommendations.** Only from what is in the vault and what you have marked
  and seen; Home shows what you have not started, *Continue* and *New to you* are chips; why a
  card is there is in its ⋯; **Not interested** takes a series out.
- **D6 — A history.** When each entry was opened and where you stopped, kept in the
  vault, with a pause and a clear that keeps the read marks.
- **D7 — When an episode counts as watched.** When playing reaches its last minute (its last
  tenth, under ten minutes), as a chapter counts at its last page; it is begun once it plays,
  wherever it plays. A resume point inside that minute is not one: the episode opens from the
  start. (Until 2026-12-14 an episode opened in the reader was marked watched at once, §11.)
- **D8 — Follow.** The favourite mark people have, given to every value with a page;
  what came of them is the Following feed.
- **D9 — A chapter on the watch page.** Read in a stage the window's height, with
  what it is under it and the series beside it; Theater and full screen as for video.
- **"A collection".** Collection is not a field today. Your own list field (Settings › Fields)
  gets a page like any other value, and a series is a page of its own. If a collection is meant
  to be something else — works put together by hand — it would be a playlist of its own, as Later
  is.

## 11. Found on the way

An episode opened in the reader is marked **watched** at once. `ReaderView` marks an entry read
when its page reaches the last one, and an episode has no pages (`page >= pages - 1` holds at
0). Watching to the end only zeroes the position, and playing on the title page changes nothing.
Fixed with D7 (2026-12-14), as the first piece of phase 1 — with the reader's Space, which
finished an episode and opened the next as it turns a page.
