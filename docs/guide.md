# longbox user guide

Everything longbox does, screen by screen. For installing it, see
[Get started](https://witalic.github.io/longbox/#start) on the project page; for what changed in
each release, the [changelog](https://github.com/witalic/longbox/blob/main/CHANGELOG.md).

longbox keeps what you collect — manga, manhwa and comics, image sets, video — in a vault: a
folder you own, which it organizes, searches, reads and plays, with a browser built in for
bringing things home.

- [The vault](#the-vault)
- [Watch](#watch)
- [Library](#library)
- [Capture browser](#capture-browser)
- [Sources](#sources)
- [Downloads and page capture](#downloads-and-page-capture)
- [Import](#import)
- [Activity](#activity)
- [Titles and their contents](#titles-and-their-contents)
- [Reader](#reader)
- [Episodes (video)](#episodes-video)
- [Metadata](#metadata)
- [Value pages](#value-pages)
- [Fields you define](#fields-you-define)
- [Keeping the vault honest](#keeping-the-vault-honest)
- [Settings](#settings)

## The vault

The library is a folder — the **vault** — that you choose: on this disk, another one, or a
network drive. Nothing is created unasked: the first launch asks where to make a vault or which
one to open, and a folder that holds anything else is never taken for one.

Inside it, every title is one folder on a shelf named after its type (`manga/`, `comic/`, …):
its `title.json` holds the metadata, its chapters are ordinary zip archives (each carrying a
`ComicInfo.xml`, so Komga, Kavita and other readers understand them too), and its episodes are
the video files they arrived as. A SQLite index next to them makes the app fast; it is a cache —
deleting it never loses anything, and it is rebuilt from the folders.

**Everything the app keeps lives in the vault**: recipes, sources with their groups and links,
your fields, how the reader shows each title, the window's settings, unfinished transfers,
previews — and the embedded browser's sign-ins and cache, unless you keep those on each computer
(below). Every path stored inside it is relative, so copying the folder to another machine — or
opening it from a different drive letter — moves the whole library, and two vaults never share a
thing. The app's own folder keeps where your vaults are. Several vaults can be registered; one is
open at a time.

**Where the sign-ins live** is each vault's own choice, asked once when longbox opens a vault that
has not answered — a new one, or one from before 3.5.0:

- **In the vault** — they travel with it to every computer that opens it, and whoever can read the
  vault's folder (a network share, a backup, a synced copy) can use them.
- **On this computer** — they live in longbox's folder on the computer that opened the vault; the
  vault holds none of them, and another computer signs in on its own.

Settings → Browser changes it either way. The move happens the next time this computer opens the
vault, before the browser opens: the sign-ins and site data are copied to the new place, the
vault's answer changes only once they are there, and then the old profile is removed — all of it;
the cache is deleted, not moved, and refills. Until then a computer that opens the vault keeps to
its answer as it was, and if one changes the answer meanwhile, the latest answer stands. Choosing
**In the vault** brings this computer's sign-ins into the vault, and another computer that kept its
own for the vault removes them the next time it opens it. Choosing **On this computer** takes them
out of the vault from then on; copies made before — backups, snapshots, a synced folder's history —
still hold them, and signing out of a site ends those sessions. Forgetting a vault in Settings →
Storage removes this computer's sign-ins for it too.

A vault folder copied to start a second vault carries the first one's identity. A computer never
lets one of the two take or remove the other's sign-ins: a copy that keeps them in the vault is
given an identity of its own, and two that both keep them on each computer share this computer's
(Settings → Browser says so).

**Opening a vault is quick.** The app is served from the index at once and checks behind the
window only what the index cannot know: title folders added or removed by hand. The whole vault
is read again only when the index is empty or the last session never closed properly. A change
made by hand *inside* a title's folder is picked up by **Settings → Maintenance → Rebuild**.

**One app per vault.** When the last vault answers at once the app opens straight into it; when it
does not — a network drive still waking up, or gone — a small window says which and keeps trying,
opening the vault the moment it answers, with the other vaults one click away. A vault open on
another computer is reported rather than shared: two apps writing into one vault would damage its
index and the browser data in it.

If the vault drops while the app is open, the app stops using it: nothing is read from it and
nothing is written anywhere until it is back, the browser's pages and running transfers are
stopped, and the window says what stopped. When the vault answers again the app restarts into it
and reopens your tabs.

## Watch

Watch is the vault as a place to watch and read, first in the sidebar, above the library. Its
unit is one episode or one chapter — a film or a single set is shown as itself — and it is laid
out as a video site: the search on top, feeds of cards that keep coming as you scroll, chips over
them for what they show.

- **Home** recommends episodes and chapters you have not seen — a work's in its order, each a step
  below the one before, so a series does not fill the feed; the translations of one chapter are
  one card, in the language you last read it in. It is worked out on this computer from the vault
  alone — what you rated (below three counts against), made a favourite, finished and opened lately,
  and your favourite authors — with rare tags and people counting more than common
  ones, no more than two cards of eight from one person, and one in eight from outside what you
  like. It is drawn anew each time you ask for it: what is closest to what you like is likelier to
  come early, never sure to, and what Home offered before and you passed by sinks for a few days
  (until you open it). Each card says why it is offered. The chips narrow it: **Continue** (what
  you are in, by its next entry), **New to you** (what came in the last two weeks), the kinds the
  vault holds and the values you like most; **Filters** opens the library's own filters on it.
- **Following** lists what came from your favourite authors and works, newest first; **History**,
  what you opened, by day, with where you stopped; **Favourites**, your favourite works (the ★ they
  wear in the library); **Later**, what you put by from a card's ⋯ or the watch page, with *Play all* and
  *Shuffle*.
- **The watch page** — a click on a card (middle-click: in a new tab behind). The stage plays an
  episode, or shows a chapter or a set a page at a time or as one strip (click the left third to go
  back, the rest to go on; the reader's keys turn the pages, **Home** and **End** go to the first
  and the last), counting it read at its last page and keeping where you stopped. Its bar goes to
  the page you press, and the page number is a field: type one and press Enter. Under the stage: its
  name; who made it (their page; the studio when no author is named) and the buttons in one row —
  your rating, *Mark watched*, *Favourite*, *Later*, *Reader* for a chapter or a set, *Library* for
  its title page, and at the edge the language, for a series held in more than one; then everything
  its record holds: the description, genres and tags, studio, cast, your own fields, the source —
  each value opens its page, and a field you hid on title pages is hidden here too.
- **Beside the stage** stands a list that switches between the **episodes** (or chapters) of the
  series, one row each, and everything its **author** (or studio) made; a film or a single set
  starts with the author's. An entry picked from it changes the stage alone, and *Autoplay* goes on
  down it — in the same language, from an episode to an episode. Under it is what comes next: the
  same kind first (an episode beside an episode), and the closer to the work you opened — its
  people, its rarer tags — the likelier to come early. It is drawn anew for each work you open, and
  what it offered and you passed by sinks for a few days, as on Home. It keeps to the type of the
  work — manga beside manga; the **Type** button next to the filters, on at first, lets every type
  in when it is let go. Chips and the library's **Filters** narrow it further; all three hold as you
  go from one work to the next, and in a tab opened from this one. Played from *Later*, it goes on
  through Later.
- **A person's or a tag's page** — a click on an author or a tag, anywhere in Watch: its name,
  how many works and entries hold it, and their episodes and chapters, the newest first, by kind.
  *Its page in the library* opens the full page, with its picture and description.
- **A series** opens as a playlist: its picture, *Continue* or *Start*, *Shuffle*, and its
  entries in order under their volumes or seasons, one row a chapter, in the language you pick.
- **The search**, in the middle of the top, offers your last searches, then — as you type — the
  values (each to its page) and the works whose names hold what you typed. Enter lists the works by
  name, by people or by a tag they hold, and the entries by their own name, the matching value
  first; chips narrow them to a kind, to what you have not seen, or put the newest first. Asked on a
  tag's or a person's page, or on Home under its filters, it looks only there: the field says so
  before you type, *everywhere* is the line under the first, and the answer shows what it keeps to,
  each with an × to let it go.
- **Tabs** — Watch has its own strip. A click opens the place in the tab in front, a middle-click in
  a new tab behind; **+** opens Home. **Watch** in the sidebar takes you back to the Watch tab you
  left; clicked while in Watch, it shows Home with nothing picked — the tab that stands on it, or a
  new one — and what is playing stays in its own. **‹ ›** beside the
  search go back and forward (so do the mouse's side buttons and Alt+← / Alt+→; a right-click on ‹
  lists the steps): a list is there as you left it, scrolled where it was. Clicking **Home** again
  draws another one.

## Library

- **Views** — a cover grid, a dense list, or detailed rows that preview each title's first pages
  or episodes. Covers, ratings, favorites, reading progress and footer pagination.
- **Linked faceted filters** — type, status, genres, tags, languages, flags, authors, characters,
  studio and any field of your own. Each value can be **included or excluded**; the counts
  beside every value follow the rest of the selection. Search covers titles and alternate names.
- **Shelves** narrow the library by type; **Browse by** groups it along any list field (authors,
  studios, characters, tags…), and each shelf keeps its own list of axes. Middle-click a shelf or
  an axis for a copy of the library tab you are in (or were last in) — its search and filters
  kept — on that shelf or axis, behind the current tab.
- **Covers** — a title may wear several; the grid fades through them while you hover it. One you
  never gave a cover shows what it actually holds: the first page of each downloaded chapter, or
  an episode's own preview frame.
- **Select mode** — pick titles to delete them, or to **edit them at once**: a panel shows every
  value the picked titles hold and how many hold it — add a tag to all, take a character from all,
  give a value some have to the rest, set a status — and one Apply writes it, undoable. What you
  change there becomes yours: capture will not overwrite it.
- **Tabs** — every place is a tab with its own Back and Forward: a library under its filters, a
  title, the reader, a value page. Metadata, Import, Activity and Settings are not: like Sources,
  each is a screen of its own that a click in the sidebar shows, as you left it, and a click on a
  tab leaves. Middle-click opens one behind the current tab; the tabs come back with the next
  launch, and the last sessions can be reopened from the tab list. With more tabs than the strip
  holds, it scrolls: each edge says how many tabs are past it, and the pinned ones stay at the left.
  Closing tabs one after another needs no aiming: the next one's × comes under the pointer.
  Right-click a tab for everything it can do — a pinned tab, which has no buttons of its own, says
  so when you point at it; the **tab list**, at the end of the strip, finds any open tab as you type.

## Capture browser

A real browser inside the app: tabs (pinning, reordering, background tabs, per-tab zoom and audio
mute; the tab list groups them by site, closes a site's at once, and closes pages open twice), a
floating find bar, a page context menu (copy or save an image, open a link in a
background tab), and the shortcuts a browser is expected to have — `F5`, `Ctrl+R` (`Shift`
bypasses the cache), `Ctrl+F`, `Ctrl+L`, `Ctrl+T`/`W`/`Shift+T`, `Alt+←/→`, `Ctrl+0/±`,
`Ctrl+1…9` — working over the page itself, not only over the app's own chrome. Its sign-ins and
cache are the vault's own — in the vault, or on each computer, as the vault chose (above).

The address bar, as Chrome's does, shows an address in its own letters — `/tags/горничные`, not
`/tags/%D0%B3…` — and so do the saved links and a title's source. Copied whole, the address goes out
as the page has it, so it stays one link wherever it is pasted. What could make one address pass
for another stays escaped: a space, a slash, an invisible mark, a lookalike of `/`.

**Pages at the window's height.** On a site whose reader shows its pages as images, the button
beside the shield fits them to the window: **Pick a page on the screen**, click one page, and every
image like it on that site is drawn a window high under the site's own bar (its height detected or
typed), the scroll stopping at each page and the reader's keys — → and Space forward, ← back, or
whatever Settings → Keyboard sets — going a page; the rest is dimmed around the page in front. It
follows a reader that turns pages without loading a new address. The panel keeps each site's
settings — narrower images left out, the bar, the switches — turns it off for a site, or forgets it.

A tab left alone for half an hour **goes to sleep**: its page gives its memory back, its icon dims,
and the page is there again — scrolled where it was, Back and all — when you open the tab. The
tabs of a reopened session wait asleep too, so only the ones you open load. Pinned and playing
tabs stay awake, and so does a page with text typed into it and not sent. Settings → Browser sets
how long, or never; a tab's right-click menu does it now.

**Visual capture.** A page is captured into an explicit **draft**. Auto-fill it from the site's
recipe, or pick any element on the page and refine its selector in the inspector (scope, position,
cleanup, and the separator a list picked into a one-value field is joined with). Per-field
provenance guarantees that an automatic capture never overwrites a manual edit; list fields can be
**merged** across pages for works whose tags are spread over several. Filling a new draft over a
page the library may already hold asks first, showing what each candidate record *is*; the dock's
**Edit existing** picker finds a title by name, alternate name, author, type or any field, and
opens it in the library if that is what you meant.

**Per-site recipes.** Taught once per domain — by clicking the elements that hold the title,
authors, tags or cover — and stored versioned with ordered fallbacks (the picked selector, a
structural fallback, the page's own metadata), then reused for every next title on that site.
Each site decides which metadata fields it offers. Recipes are yours: longbox ships none.

**Ad blocking** with Adblock Plus's lists (EasyList, EasyPrivacy) and uBlock Origin's filters,
fetched from where they are made and refreshed every four days: ads, trackers, badware and miners
are blocked and ad slots hidden. The toolbar's shield turns green with a count of what it blocked
on the page; a click opens its popover, which switches it off everywhere, pauses it on this site
(subdomains included) or lifts a pause, hides cookie banners and pop-ups too if asked, and says how
fresh the lists are. New lists are tried before they are used: ones that would block sites' ordinary
files are not taken, the ones before stay, and the popover says *not updated* and why.

### Passwords

longbox keeps the logins of the sites you capture from — encrypted in the vault, under a master
password of yours, and filled when you click, never by themselves.

- **The master password.** Set the first time something needs the logins, given once each time the
  app starts, and again once they lock: with **Lock**, when the computer sleeps or its screen is
  locked, and after 15 minutes with no use of the computer (Settings → **Passwords** → *Lock when
  idle*: 5, 15, 30 minutes, an hour, or never). It opens the vault's logins on any computer the
  vault is opened from; it is never stored, and forgotten, it cannot be recovered — the logins are
  lost with it. Settings → **Passwords** changes it.
- **The key.** Beside the star and the shield in the browser's toolbar: quiet on a page with no
  sign-in form, there on one, lit with a count when logins are saved for the site. Its popover
  lists the site's logins — **Fill** puts the username and password into the page's form, the two
  buttons beside it copy the username or the password — and its pencil edits a login right there.
  A sign-in that asks for the username first, and the password after, takes one **Fill** too: the
  username now, the password as soon as its step shows. A login belongs to its site: one saved on mail.proton.me is offered on
  account.proton.me too (its row says where it was saved; the first fill there asks, naming both
  addresses, until the logins lock), and signing in there updates it rather than saving another. An http and an https address, another port, or a name many people own (each
  github.io page is its own site) are other sites; the page is filled only while it is still on
  the login's site.
- **In the form.** Click into a site's sign-in field and its logins show right under it — one
  more click fills the sign-in. The list is longbox's, drawn over the page; it shows nothing while
  the logins are locked, and Settings → **Passwords** → *Suggest in sign-in forms* turns it off.
- **After a sign-in**, a bar under the toolbar offers to **Save** the login — or to **Update** the
  saved one, when you signed in with another password. **Never for this site** stops it asking
  there. The bar waits with its tab until you answer it.
- **Editing.** A new password — typed, or generated (20 characters by default, nothing that reads
  alike) — keeps the one it replaces: up to three previous passwords per login, each shown, copied,
  **used again** or forgotten; the editor shows which one would be dropped before you save.
  Changing a password here changes it in longbox only — change it on the site too. **Delete** asks
  first and has no bin. A copied password leaves the clipboard after 30 seconds, or when the logins
  are locked — but Windows' clipboard history (Win+V), if it is on, keeps its own copy.
- **A site's settings**, in [Sources](#sources), list all of its logins, add one for any of its
  addresses, and let a site you said **Never** to be offered again.

The logins file (`.longbox/secrets.json`) holds nothing readable: a copy of the vault — a backup, a
synced folder — protects them only as well as the master password does, so make it a long one.
Changing the master password re-encrypts every login, so an older copy, opened with the old one,
opens nothing saved since. Beside it, `secrets.prev.json` is a second copy of the file, written
just after it: if the file ever does not read, longbox opens the copy instead and says so. The copy
is always the file as it is now, so a deleted login, or the old master password, does not live on
in it.

## Sources

**Saving a page.** The star in the browser's toolbar saves the page you are on, at once, under its
site. The panel that opens under it is where the page is given another name, put in a **folder**,
or taken back out. Folders belong to the site, and the site remembers the one you chose: its next
page is saved there. In the rail beside the browser a site unfolds into its folders, and a folder
into its links.

The **Sources** page is the list of all those links, in the order the rail draws them: your groups
of sites, the sites in each, a site's folders, the links in each, then the links in no folder.

- **Finding one** — choose a site in the dropdown, a folder in the next one (on every site, the
  folder of that name — or the links in none), type in the search, or fold a site or a folder by
  clicking its line; the button beside the dropdowns folds every site and folder at once, and
  unfolds them all again. A double click opens a link in a browser tab behind.
- **On the pages of values** — a link's line says which author's, tag's or other value's pages it
  is on; its tag button puts it on more or takes it off, with the values named in it offered first.
  Ticked links go on one page together with **Tie to a page**, and the star's panel does the same
  for the page you saved.
- **Many at once** — tick links (`Shift` ticks everything in between; a folder's or a site's box
  ticks all it holds), then **Move to folder** or **Delete** them. A click on **New folder**, in a
  site's line, makes one; **Move to folder** makes one too, by its name.
- **The same folders on another site** — the copy button on a site's line gives its folders, empty,
  to the sites you tick, listed in your groups (a group's box ticks all of it): each gets those it
  has not got, after its own, and no link moves.
- **Order** — drag links and folders into place, or a link onto a folder. Moving, deleting and
  reordering can each be undone from the message that says it is done.
- **Saved twice** — when the same address is saved more than once, a link at the foot of the page
  lists those, and **Select the extra copies** ticks all but one of each.

**Manage sites** opens the sites themselves: drag them into groups and into order, or tick several
and group, show, hide, clear or remove them together. A site becomes a source the moment you save a
page on it or teach it a recipe. A site's **Settings** — there, or the gear on its line — hold its
homepage, its group, whether the browser's rail shows it, its recipe, its logins, and what it left
in the browser: how many cookies, and clearing them alone or together with its storage and cached
pages, for the site and every subdomain.

A site you are done with can be hidden from the browser: it keeps its recipe and its links. One you
remove is forgotten, recipe and all — but its saved links wait, and come back if you save another
page there.

## Downloads and page capture

**Armed downloads.** Arm the next download for a chapter, then download the file in the built-in
browser as you would anywhere: longbox intercepts it and files it into that chapter. Archives
(zip, cbz, 7z, rar) are normalized to zip, single images accumulate into the chapter page by page,
a video is stored as itself (by what its bytes hold, whatever the site called it), and a subtitle
file for a downloaded episode becomes its subtitles. A file the library cannot store — a PDF, a web
page a site answered with — is not thrown away: it waits in the library's downloads, and
[Activity](#activity) says what the file is, so it can be converted and filed by hand.
Tick **Name after the downloaded file** to let the file name the entry — beside the number you
typed (**With a number**), or as its whole label.

The vault renames every stored file to its chapter's id, so the name it arrived under is recorded
with it and shown on the entry. [Activity](#activity) lists every transfer with its title, chapter,
speed and the time left. Any one can be paused, and closing the window with transfers running asks
first: each keeps what has come and is picked up later in its own row — after a restart too — if
the site allows it; one that does not has it start over.

**Downloads nobody armed** are kept, whatever the file: they land in the vault's own `downloads/`
folder. The activity corner counts what waits there, and Activity lists it under **Unfiled**, with
where it came from.

**Page capture** — for sites that never serve a file. Teach once which images on a reader page are
the pages, arm a chapter, and read: every page you open is fetched with the browser's own session
and filed into that chapter. Pages already stored are never fetched again, so flipping back costs
nothing.

## Import

Bring in what is already on disk, sorted the way you sorted it. Say what each level of a folder
tree means — a collection, a creator, a work — and how names become titles, entries and fields: a
pattern reads `vidhub @kumo Kumo Works` as site, handle and creator, a template makes
`Kumo Works 2025.1` the work's title, entries are numbered in order, from their names, or not at
all (the file's name is the label), and folders below a work become the **sections** its entries
are grouped by. Videos become episodes, archives and folders of images become chapters, and the
metadata editor fills in every work at once (or one work on its own). **Every file is a work of its
own** turns a folder of loose clips into a title per clip, named after its file, its cover the image
of the same name beside it. **Cut from names** takes text out of every title it makes — a prefix,
`[tags]`, `(1080p)` — with `*` standing for any text, and the common brackets a click away.

The preview shows exactly what will be created before anything is written; the run copies or
moves, keeps what you typed by hand, and skips what an earlier run already stored. A move onto the
library's own drive copies nothing: a file comes in where it is, and its checksum is left to
Health. An mp4 whose index sits at the end is stored as it is, and the index is moved to the front
afterwards, in the background, one episode at a time — the import does not wait for it, the title
stays open to edits meanwhile, and closing the app picks it up again at the next launch. The report
says how many files came in that way, how many had to be copied and why, and how many episodes are
left to that background pass. Profiles keep the answer and travel with the library.

The library's own **downloads** — what the browser saved with nothing armed — can be imported too:
*or the library's downloads* under *Choose a folder…*. An entry made from one keeps the page it was
downloaded from.

## Activity

What longbox is doing, and what it has done: a screen of its own — **Activity** in the sidebar,
which counts what is running — with a section for each kind of work. A download says so the moment
it begins, and again when it is done, in a message that pops up and goes by itself after a few
seconds (the pointer on it holds it); its **Show** opens it here.

- **Now** — everything that runs or is paused, and the last few downloads that ended.
- **Downloads** — every transfer, with its speed and the time left; pause, carry on or stop one, or
  all of them at once. Under them is the history, by day: what was stored, what failed and why,
  what you stopped, the pages you captured off a reader. Search it by title, file or site. A click
  on a row opens the title, and on the site's name the page the file came from.
- **Imports** — the one under way, or paused to be carried on, and each one before it: how much it
  stored, how long it took, and — opened — which works it filled and which files it could not take.
- **Library jobs** — checks, conversions, metadata runs, playable copies, media added by hand, and
  the one pass that makes a small picture for every chapter and episode stored before.
- **Unfiled** — the files downloaded with nothing armed. Import them into works, or delete them.

The history is the vault's, so it outlives a restart and moves with the library; the newest 2,000
downloads are kept. **Clear…** takes the list — all of it, what is older than a month, or only what
failed or was stopped — and never the files.

While something runs, the corner at the foot of the sidebar shows how far it is. Click it for a
quick look without leaving the page you are on.

## Titles and their contents

A title page shows its metadata, its covers and its entries — as a list, as tiles beside the open
one, as a wall of cards, or as every page of every entry — chosen per type.

- **Metadata editor** — every field in the order the registry gives it, with suggestions from the
  library's own vocabulary. Covers can be added from a file, from the page being captured, or by
  typing an image's address.
- **Contents editor** — entries with free-form labels, translation rows (language and group per
  row), sections (a volume, a season, a year) the page groups entries by, numbering that follows
  the translation it belongs to, drag-to-reorder, attach or replace archives, add loose images or
  whole folders, move pages between entries, reorder pages by hand.

## Reader

Page and strip modes, fit controls, a hideable rail of page thumbnails, chapter navigation that
keeps your current translation, per-title remembered settings, and rebindable hotkeys that work
whatever the keyboard layout. Reading progress is written as you read.

## Episodes (video)

An episode is a chapter whose media is a video file. Everything a chapter has — the free-form
label, the language and group of a translation, its source link, read state — applies unchanged;
what differs is how it is stored, previewed and played.

**Getting one in.** Arm the entry and download the file in the built-in browser, drop a file on
the entry form (or pick one with *Choose files…*; a folder of images with *Choose a folder…*, or
dropped), or replace an entry's
media — its identity, read state and translation rows survive. `mp4 · m4v · webm · mkv · mov · avi
· ts` are recognised. What you give an entry is queued and added in the background, one after
another; Activity lists what is still on its way.

**Subtitles.** An episode keeps any number of subtitle tracks — one of them the default — and the
player's own CC menu switches them. Drop or pick an `srt`, `vtt`, `ass` or `ssa` file in the
episode's **CC** editor, take one the browser downloaded earlier, or arm the episode and download
its subtitles. Everything is stored as WebVTT, the format the player shows (ASS styling is
flattened); the original file is kept beside it.

**What is stored beside it.** At ingest longbox records the duration, container and codecs, and for
`mp4`/`m4v` moves the index to the front when it is not there already, so playback starts at once
(an import leaves that to the background, after it).
A file is stored under the name of what its bytes hold: an mkv that arrived called `.mp4` is kept
as `.mkv`, and one that is no video at all is refused. A **contact sheet** — nine frames, plus the
single frame a tile wears — is cut once, by the window that plays the file, and kept beside it.

**Watching.** The title page previews the episode as that sheet, each tile a link to the second it
came from, and plays it in place when asked. Arrow keys scrub it, the player's controls (including
fullscreen) work, and the resume point survives leaving the page. An episode is marked as begun
once it plays — on the title page or in the reader — and as watched once playing reaches its last
minute (the last tenth of one under ten minutes). Stopped inside that minute, it opens from the
start next time. In the reader the page keys leave an episode alone; Space, as the player's own
key, plays and pauses it once the picture has been clicked.

**Files a browser cannot open** — every `avi`, `mov` and `ts`, an `mkv` whose tracks the window
cannot decode, HEVC beyond Main10 — get a **playable copy**, made in the background by the ffmpeg
that ships with the app and kept beside the original, which is never touched. A picture the window
already decodes is only re-containered (lossless, seconds); anything else is encoded to H.264,
on the graphics card where it can be.

**A picture that stutters.** Some files the window opens still play in jerks — the same in Chrome —
though their picture is an ordinary one. When the player sees frames dropped, it says so under the
picture and offers **Make a smooth copy**: the picture encoded anew, beside the original, the way a
playable copy is. The player switches to it when it is made and carries on from the same second.
Should the copy stutter too, the note says it is this computer that cannot keep up.

**Streaming, not copying.** An episode is served out of the vault with Range support and read in
windows, so seeking does not drag the whole file across a network drive, and a file that is
playing is never replaced or deleted under the player.

## Metadata

One view for the library's vocabulary: every field's values (chapters' language and group
included) with how many titles hold each — over the whole library, the library's current filters,
or the titles picked in select mode. Rename, merge, remove or move values to another field, set
or clear a field, replace text, or rename a type (which renames its shelf on disk). Every change is
previewed before anything is written, costs only the titles that actually change, keeps the
library's "updated" order, and can be reverted from its history.

**Rules** do the same to values on their way in — from capture, from your own typing (visibly, with
"keep as typed"), from a new chapter's language, group and section — in the order you give them.
Rules can be searched and filtered by what they do, and any rule can be applied to the titles
already stored.

## Value pages

Every person, studio, character, genre, tag and list value of your own has a page. Its works are
shown as the library shows them — the same covers, dense list or detailed rows, searched, sorted,
filtered, rated, and picked several at once to edit or delete (**⋯ → Select titles**). A page has
no shelf, so its filters narrow by type too; **⋯ → Show in library** opens the library on the
type you picked.

Above them is what the value is: its name, how many you have read and how you rated them, and what
you write about it with **Edit** — a description, links (they open in the built-in browser) and an
image; a person's other names are kept as rules, so every spelling lands as one. A link you saved
in the browser is tied to the page, not copied — **From saved links**, or paste its address — and
shows with its star, under the name it has in Sources, renamed or moved there as it is. Below that, the
values it most often goes with, a click from their own pages. **More** shows all of it, with the
sites it came from and the rules about it. Hovering a chip on a title page shows its page in brief;
a rename in Metadata takes the page along.

## Fields you define

The metadata registry is per library: add your own fields (text, description, number, list, date)
and choose which appear on title pages, in the filters and in the capture dock. A field's type is
a promise about its data, so number and date can be left but never entered, and a list only folds
into text on a separator no value contains. Every filled field draws itself on the title page by
its type.

## Keeping the vault honest

The vault is the source of truth, so the app can be asked to check it — nothing here runs by
itself, and nothing changes your files.

**Checksums.** Every chapter is hashed twice as it is stored: once over the whole file (what
integrity means) and once over its ordered page images (what "the same chapter" means). The second
survives a repack, a renumbering and the metadata mirror, which is why duplicate detection uses it
and corruption detection does not.

**One check, three answers** (Settings → Health): is anything broken, is anything wasting space,
is anything missing. Answers are sentences about files — *the file is gone*, *the file changed
since it was stored* — and each says what to do about it. A quick check compares the disk against
the record; a full check re-reads every byte; either can be stopped. Content stored before
checksums existed can be baselined.

**Leftovers** — files belonging to no entry, and the debris of interrupted writes — can be deleted
here, after listing every one with its size. Duplicate copies are never deleted for you: which one
to keep is a judgement, so the report opens each instead.

**Numbering gaps** are reported only where entries prove a run: a translation of its own, at least
five entries, almost all numbered, densely covering their span, and never a hand-made order.

**What has been done** is recorded with the library: every operation over the vault leaves when it
ran, how long it took and what came of it, and the last report is kept in full.

**The log** (`.longbox/longbox.log` in the vault) says what the app did, step by step: how long a
launch took and why it checked the whole vault, when it did; every job it ran in the background,
what it did and for how long; why a close left the next launch a full check; a request that kept
the window waiting; and what went wrong. Each launch opens with a `----- run a1b2 -----` line and
every line of it carries that `[a1b2]`; one with no `closed` line at its end did not close. The
newest megabyte is `longbox.log`, two older ones beside it. It is the file to send with a report of something slow
or broken — read it first: it names the vault's path, the sites the browser opened right after a
start and the files you downloaded.

**ComicInfo.xml** is a mirror, not a second source of truth: it is written where an archive is being
rewritten anyway — at ingest and on every page edit — and Settings brings the rest in line on
demand, rewriting only what differs.

## Settings

One section at a time: **Storage** (your vaults — opening another restarts the app into it; create
one, add one, forget one), **Health** (above), **Maintenance** (rebuild the index, convert
archives, write metadata into them), **Fields**, **Browser**, **Passwords** (above), **Appearance**,
**Keyboard**, **About**. Everything that walks the library — a check, a conversion, a rebuild — takes the same
single slot, shows the same progress and can be stopped from where it was started.

### New versions

On the first launch — and once after updating to 3.4.0 — a card over the foot of the sidebar asks
whether longbox may check for new versions. If you say yes, it asks GitHub for the latest release
at most once a day; GitHub sees your computer's address and nothing else. When a newer release is
out, an arrow appears in the sidebar's footer — in the warning colour when the release fixes
security issues — and opens what it is: **What's new** and **Download** open the release in your
own browser, **Not now** hides the arrow until a newer one. Nothing is downloaded or installed by
itself. If you say no, longbox never asks GitHub anything. **Settings → About** changes the
answer, shows the last check and what it found, and has **Check now**, which asks once on a click
whatever the answer is. The answer is kept in the vault, with the window's other preferences.
