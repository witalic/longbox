# longbox — value pages: a page for a person, a tag, a character

Status: **built** — mockup `design/value-pages-mockup.html` approved with D1–D3 as proposed (§10);
drawn anew over the library's own grid, `design/value-grid-mockup.html` (owner, 2026-12-11), which
is how §6 now describes the page.
Companion to `design/metadata-management.md` (values, operations, rules) and
`design/metadata-model.md` (the field registry). The user layer of titles is untouched.

## 1. Why

A value is only a string titles share. Clicking it filters the library, and nothing can be
said about it. Two needs:

- **an unfamiliar tag** — what it means, where to read about it, and the works that carry it,
  seen at once;
- **a person** — who they are, where they publish (their socials, their shop, their site),
  and what of theirs is here.

Browse already groups the library by any list field. A page is the next step: the group gets
a face, and the owner gets a place to write.

## 2. What has a page

Every value of a **list** field — the set Browse can group by: authors, studio,
characters, genres, tags, and the owner's own list fields. Single fields (type, status, year)
and chapter values are vocabularies, not things, and get none.

**One page per value of one vocabulary** — a field's values are its vocabulary. Authors hold
everyone who made a work, whether they wrote it, drew it or both (one field since 2026-11-11,
when artists were folded into it), so a person has ONE page. Genres and tags are separate
vocabularies, so `romance` the genre and `romance` the tag are two pages, as they are two
facets.

A page is keyed by the value **case-folded**: `Romance` and `romance` are one page, as they are
one value to a rule. It shows the spelling most titles use.

Every value HAS a page from the start: it shows what the library already knows — the works,
the counts, the values it travels with, the rules about it. Only what the owner writes is
stored, so a value nobody wrote about costs nothing.

## 3. What a page holds

**Written by the owner (stored):**

- **Description** — plain text in paragraphs; a URL in it is a link (D3).
- **Links** — an ordered list of `{url, label}`. The label defaults to the site, and a known
  site names itself (X, pixiv, FANBOX, Patreon, Wikipedia…). A link opens in the embedded
  browser — the same place a source is captured from. A link whose address is a saved link's IS
  that saved link (§5a).
- **Image** — the page's face: a file the owner drops or pastes, or one of its works' covers
  picked as the face (stored as a copy, so it outlives the title). Without one, the page shows
  the covers of its works.

The favourite mark people already have (`authors.json`) is shown on a person's page, unchanged
(D2).

**Worked out every time (never stored):**

- **Works** — every title holding the value: the library's own query, with the value as a
  filter the page always carries. It is the library's own list (`TitleGrid`, `TitleControls`):
  covers, a dense table or detailed rows, in the view the page was reached from; rated,
  favourited, picked, edited and deleted as there; a page at a time, with its search, sort and
  filter block — its counts are the value's works', and the value shows among its chips, dashed,
  as what the page is rather than a filter to drop. The selection belongs to the page's tab: Back and
  Forward keep it, another page starts clean, the library's own filters are never touched;
  *Show in library* carries it along. A list the owner keeps out of the filter block still
  scopes its pages.
- **In your library** — titles, chapters, how many are read, the average of your ratings, and
  the sources that brought the value in (`mangadex.org 6 · typed 2`) — for an unknown tag, often
  the best clue to what it means.
- **Often together** — the values most often on the same titles: tags beside a tag;
  collaborators and studios beside a person; series and fellow characters beside a character.
  Each opens its own page.
- **Rules about it** (`rules.json`) — rename rules that land on this value are its **other
  spellings** ("also written as"); add rules that fire on it are what it **implies**; rules
  that remove it or move it elsewhere are shown as such. Adding another spelling on the page
  creates a rename rule: aliases ARE rules, not a second mechanism that could disagree with
  the one capture runs.

## 4. Where it lives

In the vault, so it travels with the library like recipes and rules:

```
<root>/.pages/<vocabulary>.json            authors.json (people), tags.json, characters.json, …
<root>/.pages/images/<vocabulary>/<value's safe_id>-<8 hex>.<ext>
```

```jsonc
{ "schema": 2,
  "pages": [
    { "value": "Kentaro Miura",                // its key is this, case-folded
      "desc": "…",
      "links": [{ "url": "https://example.com", "label": "Official site" }],
      "image": "kentaro-miura-3f9a1c2e.jpg",   // a name of its own per image ever written
      "updated": "2026-10-28T12:00:00Z" } ] }
```

- `.pages` is a name no shelf can take (`safe_id` never yields a leading dot); the vault scan
  skips it.
- One document per vocabulary, through `Vault.read_doc()` / `Vault.doc_transaction()` (the
  list read with `Vault.doc_items`) — absent is the only empty answer, an unreadable one
  refuses to be written over, a newer build's is never written. A page left with nothing
  written is not stored.
- An image is written atomically beside it under a name of its own (the value's `safe_id` and
  a random tail), never reused — so the name is the version its URL and its cached downscales
  are keyed by (`versions.page_image_version`). A replaced or removed image's file goes.
- Listings — Browse cards, the Metadata values list — need "is it described", a first line and
  the image: one document per vocabulary, kept in memory while its file's stamp holds, so a
  listing costs one stat, never a file per value.

## 5. A page follows its value

- **Rename / merge in the Metadata view.** When the old value is gone from the whole library
  after the run, its page moves to the new spelling. On a merge into a value that already has
  a page, that page keeps its description and image, gains the other's links, and the other's
  description is appended under its old name — nothing the owner wrote is dropped. The move is
  in the run's journal, so a revert puts the pages back.
- A value renamed in only part of the library keeps its page; the new spelling starts empty.
- A merge never deletes the image of the page merged in: the journal still names it, so a
  revert can put that page back whole.
- **A value no title holds any more keeps its page** — it is the owner's writing. The Metadata
  view lists such pages (*Pages without titles*), where one can be deleted, explicitly and with
  a confirm. A title that gets the value again brings the page back to life.
- Remove and clear operations never delete a page.

## 5a. Saved links on a page

Decided with the owner on 2026-12-12 (mockup [link-pages](link-pages-mockup.html)).

- **The tie is the address.** A page's link whose address (`addressKey`) is a saved link's in
  `sources.json` is that saved link: the page draws it under the saved link's name, with its star.
  Nothing else stores the relation, and nothing is copied that could disagree.
- **From the link.** On the Sources page a link's line says which pages it is on (the first, and
  how many more) and its tag button opens a panel: the pages it is on, ticked — a click unties —
  the values named in its name or address, and a search over every value that has a page. Links
  ticked in the band are tied to one value at once (**Tie to a page**). The star's panel has the
  pages it is on and the same search.
- **From the page.** In Edit, **From saved links** lists the saved links by site — those named for
  the value first, any other by a search; a tick ties, an untick unties, Save keeps it. An address
  pasted there that is saved already is tied, never on the page twice.
- **When the saved link changes.** Renamed or moved in Sources (or renamed in the star's panel),
  every page holding it follows (`POST /api/page-links`, `relink`). Deleted, its pages keep the
  address under the name it had, as a link of their own. Untying takes it off the page only.
- **When the value changes,** a rename or a merge in Metadata takes the page's links along (§5).
- `GET /api/page-links` lists every link of every page; `POST` adds, removes and relinks links,
  each named by the address the page holds — the window matches addresses, the sidecar does not.

## 6. Surfaces

1. **The page** — a tab of its own (design/navigation.md), opened from anywhere a value is
   shown; a neighbour followed from it continues in the same tab, and Back returns. It is the
   library with a head on it. **One band**, which stays while the page scrolls, holds what the
   library's does — search, order, view, filters — and its ⋯ menu *Select titles*, *Show in
   library* and *Rename or merge in Metadata*. **The head** scrolls away with the works: image,
   name and kind, **Edit** and a person's ★, the numbers, then the first two lines of the
   description, the links in one line and what it goes with in another. **More** (remembered)
   shows the head whole, as on a title's page: all of that, where the value came from and its
   rules. **Below it, the works**, over the whole width.
2. **Edit** — explicit, like a title: Save / Cancel in the band. Description; links (paste a
   URL and the site names itself; drag to order); image (drop or paste a file, or pick a cover
   of its works); other spellings as chips — each one a rename rule, offered to apply to the
   titles that still hold that spelling.
3. **Peek** — hovering a value's chip for a beat (the title page, Browse's tag chips) shows a
   small card: name, kind, the first lines of the description or "nothing written yet", the
   count and a few covers, *Open page* and *Show in library*. A click opens the page
   (design/navigation.md, D3). Not in the metadata editor: *Open page* would walk away from an unsaved draft.
4. **Browse** — a group's name opens its page; its card shows the image and the description's
   first line. A filter **Not described** lists the values with nothing written, most-used
   first — the queue for filling pages in.
5. **Metadata view** — a PAGE column (written / nothing), the filter *Not described*, *Open page*
   on a row, and *Pages without titles*.

## 7. The unknown value

The case this starts from: a tag nobody explained. Its page opens WITH the answer the library
already has — the works that carry it, the tags it travels with, the sites it came from — and a
description that says it is empty: *Nothing written about "iyashikei" yet*, with **Write what it
means** and **Look it up** (a web search for the value in the embedded browser — a button,
never automatic). *(Drawn anew: one line, "Nothing written yet", with the two buttons.)*

## 8. API (sketch)

```
GET    /api/pages/{field}/page?value=          the page: what is stored + works, counts, neighbours, rules
GET    /api/pages/{field}/peek?value=          the small card
PUT    /api/pages/{field}/page?value=          {desc, links, spellings} — spellings are rename rules
DELETE /api/pages/{field}/page?value=          only a page whose value no title holds (409 otherwise)
GET    /api/pages/{field}                      every page written in the vocabulary, and whether
                                               a title still holds its value
GET    /api/pages/{field}/image?value=&v=&w=   the image (`v` its file name; `w` a cached downscale)
PUT    /api/pages/{field}/image?value=         the bytes, typed by Content-Type
POST   /api/pages/{field}/image/from-title?value=   {titleId, slot} — a cover copied
DELETE /api/pages/{field}/image?value=
```

The value travels as a query parameter — values hold slashes. `{field}` is the field the value
was met in, and names its vocabulary. Works, counts and
neighbours are computed in one pass over the index. Browse groups carry `described`, `excerpt`
and `image`; Metadata values carry `page`.

## 9. Not now

- Capturing a person's links from a source's author page (a recipe field) — the natural next
  step once pages exist.
- Favourites for every kind of value (D2).
- A hierarchy of tags beyond what add rules already express ("implies").
- A global search across pages.

## 10. Decisions for the owner

- **D1 — a chip's click.** Keep filtering, peek on hover *(proposed)* / a click opens the page.
- **D2 — the favourite mark.** People only, as now *(proposed)* / every page.
- **D3 — the description.** Plain text with links *(proposed)* / Markdown.
