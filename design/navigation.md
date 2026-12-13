# longbox — navigation: places, tabs and the way back

Status: **built** — mockup `design/navigation-mockup.html`, approved by the owner (2026-10-29).
Builds on chrome 2b (one titlebar strip) and `design/value-pages.md`. Revised 2026-12-11: the
sections are screens of their own, in no strip (D4).

## 1. What goes wrong today

Only a TITLE can be come back to: it has a tab. Everything else is one screen that the next
click replaces.

- **A value page is lost the moment you leave it.** It is drawn inside the browse view; opening
  one of its works, clicking a shelf or another section closes it and drops its trail. Getting
  back means opening some title again and finding the person on it.
- **A list forgets.** Browse by's search, role filter and page, and everything in Metadata — the
  field, the values picked, an action half set up — start over on every visit.
- **The library has one selection.** A genre chip on a title page replaces the filters you had,
  with no way back to them.
- **The app's strip holds only titles.** A page, the library under its filters, Metadata,
  Import have no tab; Settings shows no strip at all.
- **One click, three destinations.** A value on a title page filters the library, a person on a
  library card opens Browse by with a search, a name in a browse list opens its page.
- **Two "Browse".** The rail's *Browse* is the web browser; *Browse by* is the library grouped by
  a field.
- **No Back.** Except the value page's own button, nothing goes back a step.

## 2. The model

A **place** is anything the app can show: the library under a selection (a shelf, filters,
search, a Browse by axis), a title, the reader at a page, a value's page, Metadata, Import,
Activity, Sources, Settings, a web page.

A **tab** holds one place — the library, a title or the reader, a page, a web page — and
remembers:

- how it got there — **Back / Forward**, per tab;
- what you did there — scroll, page, search, picked values, a half-set action;
- until you close it. Closing a tab is the only thing that forgets — Import alone keeps the
  folder it is reading for the run of the app, as it always has.

A **section** — Metadata, Import, Activity, Settings — is a screen of its own, reached from the
rail as a link is, the way Sources is: it opens no tab, and it keeps what was done in it for the
run of the app.

## 3. Where a click goes

One principle: **a click stays in the tab when it continues the same kind of thing; it opens a
tab when it reaches another record.** Middle-click (or Ctrl+click) always opens a new tab in
the background.

Where the new tab goes is Chrome's rule, in both strips (`tabstrip.ts`,
`design/tab-strip-mockup.html`): opened from the tab in front, it goes right after it — in the
background after the tabs that tab opened before, so they stay in order; switched to, right
after it as the start of a new run. Opened from outside any page — `+`, the rail, a restored
session — it goes at the end. Closing the tab in front brings up the first tab it opened, else the
next one its own page opened, else that page.

| You click | It goes |
|---|---|
| a title (card, row, work on a page) | its tab — switched to if already open (as today) |
| a value (person, tag, genre, character, studio, your list) on a title, a card, a list | its **page tab** — switched to if already open |
| a related value on a page (works with, appears beside) | the same page tab: Back returns |
| a shelf, a filter, the search, a Browse by axis | the library tab you are in; from any other tab, the Library tab — each change a step Back undoes |
| Read / a page tile | the title's tab, as the reader (Back → the title page) |
| Metadata, Import, Activity, Settings in the rail | its screen; no tab opens, the strip stays as it was with none of it in front, and a click on a tab goes back to it (D4) |
| Web, Sources in the rail | the web world, as today — its own strip, on the page you were on |
| Library in the rail, from the web | back to the app tab you left — whatever it holds |
| *Edit in Metadata* / *In Metadata* (with a selection or a value) | the Metadata screen, on exactly that; *Use the library's filters instead* goes back to the library's |
| *Show in library* (on a page, a peek card) | a new library tab, filtered to that value; the one already open keeps its filters (owner, 2026-12-09) |

Filtering by a value stays one click away: the hover card and the page both carry *Show in
library*.

## 4. The strips

The app and the web stay apart (D1): each has its own strip, as today, and a strip never holds
the other's tabs.

```
app  (library, a title, a page — and, with none of it in front, the sections)
     [Library] [▣ Lantern Witch] [● Mitsuki Arata] [# isekai] +
web  (Web, Sources)
     [M mangadex.org] [P pixiv.net] [G Google] +
```

- **Library** is the app strip's first tab and is always there: it is home. Its label says what
  it shows — *Library*, *Manga*, *Tags*, *Manga · 2 filters*. A second library tab is a real tab
  and can be closed: **+** or a middle-click on *Library* opens a fresh one; a middle-click on a
  shelf or a Browse by axis, a copy of the library tab in focus on that shelf or axis, behind
  (owner, 2026-12-13). A middle-click acts on the press: in a list that scrolls, the press
  starts the browser's autoscroll and no click follows.
- **Titles** keep their cover swatch, **pages** wear their face (a person's initials or image, a
  value's colour dot). The web strip is unchanged.
- The app strip's **+** opens a new library tab; the web strip's, a new web tab.
- A section shows the app strip with none of its tabs in front — no screen is left without a
  strip.
- Pin, drag to reorder and the all-tabs menu work as today, for every kind; the menu lists both
  worlds, and *Restore session* brings back every kind of tab.

## 5. Back and Forward

At the start of every view's head band — where the web view already has its own — `‹ ›`, plus
Alt+← / Alt+→ and the mouse's side buttons, for whatever tab is in front. A right-click on `‹`
lists the steps, as a browser does. A step is a place, not a keystroke: typing in the search box
is one step when you stop, not one per letter. A section has no trail: its band starts with its
name, and the keys do nothing there, as in Sources.

## 6. The rail

The rail is the way INTO places and shows where you are: the section on screen is lit, or else
Library for the app tab in front (a title, a page). Shelves and Browse by stay where they are and act on the library
tab. The web browser's item is renamed **Web** (D2), so *Browse by* means one thing.

## 7. How it is built

- `nav.ts` owns the app tabs: `{ id, place, back[], forward[],
  pinned, hold }`. `store.view`, `activeTitle`, `reader` and `library` are what the tab in front
  holds (`project`); a view drawn in a tab reads its own place through `useTab()`.
- A library tab owns ONE selection object for its life; `store.library` points at the one in
  focus (the last library tab in front), so the filter block and the results keep one source.
  Its steps are recorded as the selection settles (700 ms), and a step back is copied INTO that
  object rather than swapping it.
- Each library tab keeps its own listing (`store.ts`: the works, the selection they answer, the
  index's epoch then). A tab coming into focus shows its own at once — the skeleton, if it has
  none yet — never the last tab's while its own are fetched, and reloads only when its selection
  or the index has moved on (owner, 2026-12-13).
- `TabHost` draws a tab's screen and is kept alive (`<KeepAlive :max="8">`); it notes every box
  its view scrolled and scrolls it back. A view behind another tab gates its loads with
  `useShown()` — it catches up when it comes back. Titles and the reader are not kept: they
  redraw from the vault's copy, and the reader's spot rides in the tab's place.
- The sections are `sections` in `nav.ts`: one place each for the window's life, drawn by
  `TabHost` and kept alive as a tab's screen is, but never in `store.tabs` — so never in the strip,
  the tab list or a session. Metadata takes what it is sent (`editInMetadata`,
  `editValueInMetadata`) into its place, open or not.
- A tab holding unsaved work (a page being edited) sets `hold`: Back waits, closing asks.
- Sessions snapshot every tab's place (`sessions.ts`); the browser's tabs stay in `browser.ts`
  and keep their own strip.

## 8. Decisions (owner, 2026-10-29)

- **D1 — the strip.** *Decided (owner, 2026-10-29):* the app and the web keep separate strips;
  the app strip gains pages, library tabs and sections.
- **D2 — naming.** *Decided:* the web browser's rail item is **Web**.
- **D3 — a value's click.** *Decided:* it opens the value's page; filtering is *Show in library*
  on the page and the hover card.
- **D4 — sections.** *Decided (owner, 2026-12-11):* Metadata, Import, Activity and Settings are
  not tabs. They work as links do: a screen of its own in the same window, as Sources is.
