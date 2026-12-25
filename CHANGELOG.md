# Changelog

What changed in each release of longbox. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); releases are tagged `vX.Y.Z` and built
for Windows, macOS and Linux on the [releases page](https://github.com/witalic/longbox/releases).
A beta is tagged `vX.Y.Z-beta.N` and published as a pre-release: the update check passes it by.

## [Unreleased]

## [3.8.0-beta.3] — 2026-12-25

The browser and what reads pictures, with their security fixes, and ad blocking lists that are tried
before they are used. A beta is not told of the next one: install this over 3.8.0-beta.2 by hand.

### Changed
- **New ad blocking lists are tried before they are used.** They are other people's and change every
  day, so a slip in one could break every site at once. Lists that would block pages' ordinary files,
  or no ads at all, are not taken: the ones before stay, and the shield's popover says *not updated*,
  with the reason in its tooltip.

### Security
- **Electron 45.8.2**, with five weeks of Chromium's security fixes for the built-in browser.
- **Holes in what reads pictures are closed.** Pillow 13, which opens covers and pages, fixes ones that
  a crafted picture could use, some of them to run code; brotli, which unpacks 7z archives, and
  certifi are updated for the same reason.
- **A picture is opened only as what a page can be** — JPEG, PNG, WebP, GIF, AVIF or BMP. A file of
  another kind under a picture's name is no longer handed to a reader for it.

## [3.8.0-beta.2] — 2026-12-25

Sites that ad blocking broke open again, and no page is missing from a chapter's picture. A beta is
not told of the next one: install this over 3.8.0-beta.1 by hand.

### Fixed
- **Sites open whole again with ad blocking on.** Since 22 December uBlock's lists hold a line the
  blocker misread as "block every address with *de* in it": pages came without their styles, and some,
  Proton Mail among them, did not open at all. Every version is affected once its lists refresh; this
  one leaves such lines out and builds its lists anew at the first launch.
- **No page is left out of a chapter's picture for its size.** About one page size in twenty-five was
  taken for a damaged page: the picture was made without it, or — when every page had that size — not
  made at all. Those are looked at again in a short pass after the launch.

## [3.8.0-beta.1] — 2026-12-21

The first beta of 3.8.0: **Watch**, the vault as a place to watch and read — feeds of episodes and
chapters, recommendations worked out from the vault alone, a watch page for every one of them — with
previews that come at once on a slow drive. It is a pre-release, which 3.7.2's update check does not
offer. A vault opened in it keeps a history that 3.7.2 drops from any title it saves, should you go
back.

### Added
- **Watch, the vault as a place to watch and read.** A section of its own above the library, with
  its own tabs, laid out as a video site: its unit is one episode or chapter. **Home** recommends
  episodes and chapters you have not seen, worked out on this computer from what you rated, marked,
  finished and opened lately — never sent anywhere — drawn anew each time, what you passed by
  sinking; chips for what you are in (*Continue*), what is *New to you*, a kind or a value you like,
  and the library's filters. **Following**, **History**, **Favourites** and **Later** are feeds of
  their own, and every author and tag has a page. A card opens the **watch page**: an episode plays
  and a chapter or a set reads right there, with its whole record under it, your own fields
  included; beside it the series as a playlist (one row a chapter, in the language you read) or
  everything its author made, with *Autoplay*, and what comes next, of the same type until you ask
  for every one. A series opens as a playlist, and the search finds works by name, people or tag —
  everywhere, or only in the tag, the person or the filters it was asked from.

### Changed
- **Previews of chapters and episodes come at once, on a slow drive too.** Each entry has one
  small picture now, made ahead as it is added, where a card used to open the chapter's archive
  several times over; in Watch a blurred one shows until it is read. A vault filled before gets
  its pictures in one pass after the launch — it reads every archive once, waits while you watch or
  browse, goes on at the next launch if it is cut short, and stands in **Activity** with the other
  library jobs, where it can be paused.
- **The vault keeps a history.** Each title now notes when each of its episodes and chapters was
  last opened, and the page a chapter was left at, as an episode's second was — the history
  Watch lists. Where you are reading or watching no longer moves a title up the
  library's *Recently updated* order; a read mark still does. Version 3.7.2 and older know nothing
  of the history and drop it from any title they save.

### Fixed
- **Very large pages have previews.** A page of more than 179 million pixels — a long strip, a big
  scan — was refused as suspicious and shown without one; now up to twice that is read.
- **Dropdowns work from the keyboard**, and open upwards where there is no room under them.
- **The arrow keys seek an episode five seconds at a time, full screen or not.** After a click on
  the player's own controls — its bar, its full-screen button — each arrow seeked twice, the
  player's ten seconds on top of longbox's five, and a held key on a vault on a network drive
  left the episode stuck catching up.
- **An episode watched to its end starts from the beginning next time.** Going on to another
  episode right after one ended wrote the end of the last one back as where you stopped.
- **Switches are drawn right.** Most of them — the ad blocker's, a site's fit, the passwords' — wore a
  stray border that pushed the knob past the edge.
- **Episode previews are cut in the order you look.** The cards on screen come first instead of
  waiting for every one asked for before them, and a preview that could not be read — a network
  drive slow to answer — is tried again instead of staying an icon until the next launch.
- **A title written by a newer longbox is no longer rewritten by this one.** Starring it, marking
  it read or saving its details wrote it back without whatever the newer version keeps there;
  now it is shown, and a change to it is refused with a note to make it in the newer version.
- **An episode counts as watched when you have watched it.** Opening one in the reader marked it
  watched at once, and Space there marked it too and opened the next one; watching to the end, or
  playing it on the title page, marked nothing. Now an episode is begun once it plays, wherever it
  plays, and watched once playing reaches its last minute (the last tenth of a short one); one
  stopped inside that minute opens from the start.

## [3.7.3] — 2026-12-25

One fix that could not wait: sites that ad blocking broke open again.

### Fixed
- **Sites open whole again with ad blocking on.** Since 22 December uBlock's lists hold a line the
  blocker misread as "block every address with *de* in it": pages came without their styles, and some,
  Proton Mail among them, did not open at all. Every version is affected once its lists refresh; this
  one leaves such lines out and builds its lists anew at the first launch.

## [3.7.2] — 2026-12-13

Library tabs that switch at once and middle-clicks that work wherever the sidebar scrolls, with a
smooth copy of a video that plays in jerks and fitted pages that no longer jump.

### Added
- **A smooth copy of a video that plays in jerks.** Some files the window opens still drop frames,
  the same in Chrome, though their picture is an ordinary one. The player now says so under the
  picture — it used to blame the computer — and offers **Make a smooth copy**: the picture encoded
  anew beside the original, which plays in its place from the same second once it is made.

### Changed
- **A shelf or an axis middle-clicked opens a copy of the library** you are in (or were last in) —
  its search and filters kept — on that shelf or axis, in a new tab. It used to open a bare
  library on it.

### Fixed
- **A library tab shows its own works the moment it is switched to.** For a second or so, it
  showed the works of the library tab shown before it while its own were fetched; now each tab
  keeps what it showed and asks the library again only if something has changed since.
- **Middle-click works in a sidebar or a tab strip that scrolls.** With more shelves and axes than
  the sidebar shows at once, middle-clicking a shelf or a Browse by entry did nothing; so did
  middle-clicking a tab to close it once the strip or the all-tabs list was full.
- **Pages at the window's height no longer jump as new pages load.** On a reader that loads its
  pages as they come into view, each page arriving grew from its stand-in's size and moved the page
  being read; now a page still to come already has its place, and the reader's keys go on to it.

## [3.7.1] — 2026-12-13

Two fixes that could not wait — a launch window that hung the app, and dragging pages into order —
with a reader's pages at the window's height in the browser, and downloads that say when they begin.

### Added
- **A download says so as it begins** — the file, or the entry and its title, with **Show** to
  follow it in Activity — as well as when it is done. A file a page started downloading gave no
  sign until it had arrived. Both messages pop up and go by themselves after a few seconds, with
  nothing to click away.
- **Pages at the window's height.** A button beside the shield fits a reader's page images to the
  window: pick one page on a site, and every image like it there is drawn a window high, the scroll
  stopping at each, the reader's keys going a page and the rest dimmed around it — set for each site
  on its own. It is the Manga Fit Height extension built in, with its dimming and its stopping under
  a site's fixed bar mended.

### Fixed
- **Opening a vault from the launch window no longer hangs the app.** With two other vaults known,
  opening a third froze the window on "Waiting for the folder to answer" while the app's memory
  grew by gigabytes, and nothing on the window could be clicked.
- **Dragging pages into order** in an entry's edit pane works again. Once a move was saved, the
  tiles showed other pages than the ones moved — the order kept was the one made, but the pane
  showed it wrong, so every next move went by the wrong pictures.

## [3.7.0] — 2026-12-12

The first pass of polish: one design system for the whole window, and on it the tab strip,
Activity, saved links in folders and the pages of values drawn again.

### Added
- **Activity is a place of its own**, with a line in the sidebar, in place of the panel.
  Downloads, imports, library jobs and the files with no title yet have a section each.
  - Downloads show their speed and the time left, and can all be paused at once.
  - What ends stays in a history kept in the vault: downloads by day, with a search and the page
    each came from; imports with their reports; library jobs with what they came to. **Clear…**
    takes the list, never the files.
  - The corner opens a quick look over the page you are on.
  - Closing the window while something downloads asks in a dialog that names what is running.
- **Saved links in folders.** A site's saved pages can be sorted into folders of its own.
  - The star saves the page at once, into the folder you last used on that site, and opens a panel
    to rename it, put it in another folder or make one.
  - The rail beside the browser unfolds a site into its folders.
  - A site's folders can be copied, empty, to other sites from its line on the Sources page.
- **Saved links on the pages of values.** A link saved in the browser can be tied to an author's,
  a tag's or any other value's page: from its line on the Sources page (the values named in it are
  offered first), from the star's panel, or from the page's Edit with **From saved links**. It is the
  same link, not a copy: the page shows it with its star under the name it has in Sources, and
  follows it when it is renamed or moved. A link's line says which pages it is on.
- **Background tabs sleep.** A tab left alone for half an hour gives its memory back and is there
  again when you open it, where it was scrolled and with its way back; a reopened session's tabs
  load only as you open them. Pinned and playing tabs stay awake. Settings → Browser sets how long,
  or never.
- **Import from the library's downloads.** What the browser saved with nothing armed can be filed
  into works through Import — *or the library's downloads* under *Choose a folder…* — and an entry
  made from one keeps the page it was downloaded from.
- **Add entry: Choose a folder…** A folder of images becomes the entry's pages from a button, not
  only by dropping it on the form.

### Changed
- **The tab strip holds any number of tabs.** A tab no longer shrinks to a nameless icon: past a
  readable width the strip scrolls, each edge says how many tabs are past it, and pinned tabs stay
  at the left. Nothing a tab can do is lost when it is narrow: right-click has it all — pin, mute,
  duplicate, close the others or those to the right — and a pinned tab's tooltip says so. Pages
  wear their own icons. Closing tabs one after another, the next × comes under the pointer.
- **Metadata, Import, Activity and Settings are no longer tabs.** Like Sources, each is a screen of
  its own: a click in the sidebar shows it as you left it, and a click on a tab goes back. *In
  Metadata* from a value's page or from editing several titles takes the same screen to them.
- **The tab list finds a tab as you type**, groups pages by site, closes a site's tabs at once and
  pages open more than once. It also closes on a click in the page. Tabs are reordered in the
  strip, no longer in the list.
- **The Sources page is the list of your links**, in the order the browser's rail has them. Choose
  a site in the dropdown and a folder in the next (the folder of that name on every site), fold or
  unfold the whole tree at once, tick links and move or delete them together, drag them into order,
  and undo any of it. The sites themselves — groups, order, hiding, clearing, removing — are under
  **Manage sites**, and a site's settings, logins included, open from its gear.
- **An author's or a tag's page shows its works as the library does**: the same covers over the
  whole width, with their ratings and what is new, the dense list and the detailed rows, and
  several titles picked at once to edit or delete, and narrowed by type in its filters. What the page
  says about the value stands above them in a few lines; **More** shows the rest.
- **One design system for the whole window.** Every button, field, menu, chip, badge, row, band,
  dialog, toast and cover is drawn from one set of parts, on seven type sizes and four radii.
  - Rows come in three heights. Cover titles keep two lines, so every tile's rating sits at the
    same height.
  - Every chip is a pill.
  - An action that removes something turns red when pointed at.
  - The light theme gets shadows and a cover stand-in of its own.
  - The library's dense list is a compact table.
  - A title without a cover shows its initial.
  - The tab list marks the tab in front and opens above the filter panel.
  - A dialog's error toast shows above the dialog.
- **Show in library opens a new library tab**, filtered to the value; the library tab already open
  keeps its own filters.
- **The library's downloads folder holds only downloads.** The record of where each came from moved
  into the vault's own folder (`.longbox/downloads.json`); an older build's record there is taken
  in by itself.

- **Saved links are kept in a new form.** Once this version saves a link, a vault's
  `sources.json` is still read by 3.6.5 and older, but no longer changed by them: on a vault
  opened from more than one computer, update each of them.

### Fixed
- **Addresses read in their own letters.** The browser's address bar, the saved links and a title's
  source showed a Cyrillic address as `%D0%B3%D0%BE…`; they show it as Chrome does now. Copied
  whole from the bar, the address is the page's own, escapes and all.
- **A paused download carries on from where it stopped.** Pausing one, or closing the window on it,
  threw away what had come, so it always started over.
- **A paused download waits however many come after it.** Past twenty, the oldest was forgotten and
  what had come of it deleted at the next launch.
- **Saving a page on a site you had removed brings the site back, with the links it kept.** It
  replaced them, and showed nothing.
- **A tab just opened is always in sight.** The strip scrolled to it before it had its width, so
  with many tabs open it stayed past the edge.
- **Add entry fits a narrow contents pane.** Its buttons stay on one row, and "add the row only" is
  a link in the drop hint.
- **The browser toolbar's menus close on a click in the page** — logins, ad blocking and More stayed
  open until something in the window itself was clicked.
- **Pinned tabs come back at every launch.** A quit also no longer loses a setting changed, or a tab
  pinned, in its last moments: the window writes what it holds back before the library closes.
- **Every build installs the tested versions of the sidecar's dependencies.** A release built in
  December would have shipped a FastAPI that failed every request.

### Security
- **Electron 45.3.2**, with Chromium's latest fixes for the built-in browser.

## [3.6.5] — 2026-11-17

### Added
- **Import: every file a work of its own.** For a folder of loose clips, each video (or archive, or
  folder of images) becomes a title of its own, named after its file, its cover the image of the
  same name beside it — Import → Structure, under the folders.
- **Import: cut from names.** Text cut out of the titles an import makes — a prefix, `[tags]`,
  `(1080p)`, `【4K】` — with `*` for any text, and the common brackets a click away. It takes over
  "drop [tags]": a profile that dropped them now cuts `[*]`.
- **A log that says what the app did.** `.longbox/longbox.log` in the vault — written however
  the app was started — holds each step of a launch with its time, why a launch checked the
  whole vault and why a close left the session open, every background job (the vault check,
  playable copies, moving an episode's index, tile previews, a check or conversion from
  Settings, an import, a download) with how long it took and what it did, requests that kept the
  window waiting, the browser's pages loaded right after a start, and the errors of the shell
  and the window. Each launch opens with its own line and every line of it names the launch; the
  log keeps three files of a megabyte.

### Changed
- **Import: a move onto the library's own drive reads nothing.** A file linked in place is no
  longer read whole for its checksums — Health stamps them when it checks — and the report says how
  many files moved in place and how many were copied after all (and why).
- **Import: an mp4's index is moved after the import, in the background.** An episode whose index
  sits at the end is stored as it is, and moved one at a time once the import is done — before, the
  import wrote each such file twice. The title stays open to edits meanwhile, and closing the app
  stops the rewrite at once; the next launch carries on.

### Fixed
- **A launch no longer lists every title folder.** A quiet launch looked for titles added or
  removed by hand by listing every shelf — on a network vault the whole cost of a start: 2,600
  title folders took eight seconds on a cold NAS, and the library, its filters and its settings
  waited behind them. It now lists only a shelf whose folder changed since the last session
  closed.
- **A download the library will not take is kept.** An armed download of a kind nothing here
  stores — a PDF, a damaged zip, a web page a site sent instead of the file — waited only to be
  deleted; it now lands in the library's downloads, and the panel says what the file is instead of
  only what it is not. A video a site serves under another name (`download.php`) is stored as the
  video it is.
- **An episode's checksum stays true after its index is moved.** The one-time pass over older
  episodes rewrote the file but kept the checksum of the bytes before, which Health would report as
  damage; it now records the checksum of what it wrote.
- **A pass over the library that a close cuts short still records what it did.** Before, the
  library could go on showing an episode or archive as it was before the pass had changed it.

## [3.6.4] — 2026-11-13

### Added
- **Logins in the sign-in form.** A click in a site's sign-in field shows its logins right under
  it; one more click fills — no trip to the key. The list is drawn by longbox over the page, never
  in it, so a page can neither hide it nor trick a click out of it. Settings → Passwords → *Suggest
  in sign-in forms* turns it off.

### Changed
- **Sources:** the view switch (Tree, Links), the search and **+ Group** sit in the band with the
  quick filters, under the title — one row for what narrows the list, its controls of one height.
- **One Fill for a sign-in in steps.** Fill on the username step fills the username, and the
  password follows by itself as soon as its step shows, on the same address within a minute — no
  second trip to the key.

### Fixed
- **A video opened in a tab behind (a middle click) no longer plays unseen.** What a page starts
  playing before its tab was ever shown waits, and plays as you switch to it. Once you have seen a
  tab, what you leave playing there keeps playing.

### Security
- **A frame inside a page could change the address the browser showed for the tab** — moving within
  itself was taken for the page's own move — and with it which saved login counted as the page's
  own. The tab's address is now its top frame's alone, and a login is filled only into the address
  the page was on as you chose it.

## [3.6.3] — 2026-11-13

### Added
- **Copy the username or the password** straight from the key's popover in the browser, and from
  Sources → a site → Logins — for a form Fill cannot reach. A copied password still leaves the
  clipboard after 30 seconds.

### Changed
- **A login belongs to its site, not to one address.** One saved on mail.proton.me is offered on
  account.proton.me too, its row saying where it was saved — the first fill there asks, naming both
  addresses — and signing in there updates it rather than saving a second one. http and https,
  another port, and names many people own (each github.io page) stay sites of their own. "Never
  for this site" covers the whole site.

### Fixed
- **Copying a password no longer brings the app down** 30 seconds later, when longbox clears it
  from the clipboard ("A JavaScript error occurred in the main process").
- **A sign-in in steps** — the username on its own first, the password after, as Proton or Google
  ask — is filled a step at a time: **Fill** on the username step fills the username, on the
  password step the password. Saving after it keeps the username from the first step.

### Security
- **A page could raise the bar that offers to save a login by itself**, with a username and
  password of its choosing, by submitting its own form from its own script on any click of yours
  anywhere on it. A sign-in counts now only when you clicked in its form or pressed Enter in it.
- **A "Save…" answered while the logins were locked does what it said.** Once unlocked, a sign-in
  that turns out to be an update of a saved login is shown as that, to be answered again — never
  written over it unasked.

## [3.6.2] — 2026-11-13

### Fixed
- **longbox opens your vault again, every start.** Since 3.5.0 an installed longbox opened no vault
  after its first start: the launch window said "The library could not be opened: Cannot
  destructure property 'uiDir'…". The app took its own log in its folder on the computer for
  something an older version had left there, and the step meant to move such things failed.
  Nothing in the vault was touched. The log now lives in the vault (`.longbox/longbox.log`), and
  the one left in the app's folder is removed at the next start.

## [3.6.1] — 2026-11-13

### Added
- **Passwords lock by themselves** when the computer sleeps or its screen is locked, and after 15
  minutes with no use of it — Settings → Passwords → *Lock when idle* sets how long, or never.

### Security
- **Passwords:** the second copy of the logins file (`secrets.prev.json`) kept the file as it was
  before the last change — so a login just deleted, or every login under a master password just
  changed, stayed readable in it until the next change. It is now a copy of the file as it is,
  written just after it, and the next unlock writes it again if it is not.

## [3.6.0] — 2026-11-13

### Added
- **Passwords.** longbox keeps the logins of the sites you capture from, encrypted in the vault
  under a master password and filled on click. A key beside the star and the shield lists a
  site's logins and edits them in place; after a sign-in a bar offers to save the login or update
  its password; a new password keeps the previous ones (up to three); a password generator;
  Sources → a site → Logins and Settings → Passwords.

### Changed
- Ad blocking is switched from the shield's own popover — on every site or none, paused on this
  one, cookie banners and pop-ups, the lists — instead of the ⋯ menu.

### Fixed
- A confirmation that destroys something (clearing cookies, discarding an edit, deleting) rests the
  keyboard on Cancel, so a stray Enter no longer does it.

## [3.5.0] — 2026-11-13

### Added
- **Where sign-ins live.** Each vault chooses where the built-in browser keeps its sign-ins and
  site data: in the vault (they travel with it, and whoever can read the vault can use them) or on
  each computer (the vault holds none). Asked once of every vault, with nothing chosen for you;
  Settings → Browser changes it either way. The move happens the next time that computer opens the
  vault, and leaves nothing behind — the cache is deleted and refills; until it is done, the vault
  keeps its answer as it was. Forgetting a vault removes its sign-ins on this computer too, and a
  copied vault folder never takes or removes the sign-ins of the vault it was copied from.

### Changed
- The bundled ffmpeg, which makes playable copies of episodes, is FFmpeg 9.0 (was 7.1) — newer
  decoders, with their fixes.
- For contributors: the desktop shell has tests of its own (`node --test`), run in CI on every
  push.

### Fixed
- **Settings → Maintenance → Rebuild** reads a chapter's details off the disk even while the app
  runs: a chapter file edited by hand in place is picked up, not served from what the app held.
- An edit, a new title or a deletion made while **Rebuild** runs is no longer undone by it in the
  library's listing — and a window holding a title notices the rebuilt one.

### Security
- Vue 3.5.45, and the interface's build tools (vite 6.4.6 and what it carries), past their
  published advisories.

## [3.4.0] — 2026-11-13

### Added
- **Knowing a release is out.** The app asks once whether it may check GitHub for new versions —
  at most once a day, nothing sent but the request. A newer release shows as an arrow in the
  sidebar's footer, in the warning colour when it fixes security issues; What's new and Download
  open it in your browser, and nothing is downloaded by itself. Settings → About changes the
  answer and has Check now.

### Changed
- longbox is free software under the GPL-3.0-or-later.
- A short README; installing and the first-launch steps on the project page; a user guide
  (`docs/guide.md`) and `CONTRIBUTING.md`; screenshots of the app as it is now; a roadmap.
- For contributors: every push and pull request is checked on Windows and Linux; a release's
  notes are its section of this changelog; Dependabot watches Electron and the dependencies.

### Fixed
- An archive is converted on its way in, and a chapter's pages reordered or moved, one page at a
  time — a large one no longer has to fit in memory whole.

### Security
- The released app can no longer be started as plain Node (`ELECTRON_RUN_AS_NODE`), take
  `NODE_OPTIONS`, or open a debugging port (`--inspect`): those switches are off in every build.
- A released build no longer opens DevTools on F12, and will not start with Chromium's remote
  debugging (`--remote-debugging-port`); started with `LONGBOX_DEVTOOLS=1`, it does both.
- An image fetched for a page — a cover, a captured page — is refused when its address, or any
  redirect on the way, points at this computer or its network; a source served from that network
  may still show its own.

## [3.3.0] — 2026-11-12

### Added
- **Sources page**: the sites the browser keeps, in your own groups and order — drag a site or a
  whole group, pick several at once, rename or delete a group in one step. Each site has a panel
  with its homepage, whether the browser shows it, and its saved links (dated when saved), and can
  count and clear its own cookies, storage and cached pages. Every link of every site also reads
  as one table.
- A download can name its entry after the file it downloads — beside the number you typed, or as
  the whole label.
- A cover can be added by typing the image's address in the metadata editor.

### Changed
- A launch reads the index, not the vault: only title folders added or removed by hand are
  checked, and the whole vault is verified only after a session that never closed properly. The
  app closes its library before it quits.
- The library is listed as light cards and its filters and facets are counted by the index — for a
  library of thousands of titles, tens of megabytes became a couple; browsing by a field, value
  pages and a hovered chip read no title at all.
- Saving a title reads it once; a read mark, a rating or playing an episode reads no chapter file;
  the vault's documents are read again only when they change; the open tabs are saved at most
  every 15 seconds.

### Fixed
- A title open in a tab shows what changed elsewhere (a Metadata run, a pass) when it is shown
  again.

## [3.2.0] — 2026-11-12

### Added
- Rules can be searched, are numbered, can be filtered by what they do, and say when they saved.
- The capture dock's **Edit existing** picker finds a title by name, author, type or any field,
  and opens it in the library.
- Sign-in pop-ups work in the built-in browser; a download nobody armed is kept whatever it is.

### Changed
- Electron 45; the browser presents one Chrome identity, and captures ask as the page does.
- Tile previews are made ahead of the grid, one at a time, never by re-reading a cached one.

## [3.1.0] — 2026-11-11

### Added
- A title's contents in four views — list, tiles, wall, pages — chosen per type.
- Both tab strips behave like Chrome's.

### Changed
- Authors and artists are one field: who made the work.
- The source is unlinked from the editor; Delete sits in the title's head.

### Fixed
- Every path the vault stores is relative to it, so a vault opens from any drive letter or share.
- A value typed into a list field and never confirmed is kept; a title's language and group
  filters are its own.

## [3.0.0] — 2026-11-09

### Changed
- **The vault is home**: everything the app keeps — recipes, sources, settings, the browser's
  sign-ins and cache, transfers — lives in the vault. A vault is opened on purpose from the launch
  window, by one app at a time, and a vault that drops is waited for, not replaced.

## [2.9.1] — 2026-11-09

### Fixed
- A video is stored under the name of what its bytes hold; PCM sound in an mkv plays.

## [2.9.0] — 2026-11-09

### Added
- An episode the window cannot show gets a playable copy, made in the background by the bundled
  ffmpeg.
- The reader's chapter rail carries the work's sections.

## [2.8.0] — 2026-11-08

### Added
- Media given to an entry is queued and added in the background.
- A value page lists its works a page at a time, filtered like the library.

### Changed
- Library, from the web, goes back to the app tab you left.

### Fixed
- The player's stutter warning shows only when frames drop, under the picture.

## [2.7.1] — 2026-11-01

### Changed
- Builds for Apple silicon run on macOS 15 runners.

## [2.7.0] — 2026-11-01

### Added
- Ad and tracker blocking in the browser's pages, with EasyList, EasyPrivacy and uBlock Origin's
  filters.

## [2.6.0] — 2026-11-01

### Added
- Every place is an app tab with its own Back and Forward.
- Subtitle tracks for episodes; downloads nobody armed land in the vault's downloads folder.
- Downloads and imports can be paused and carried on after a restart.
- Links that open a new tab work; a title lists every site it came from.

### Fixed
- A site's video player fills the screen and takes clicks everywhere.

## [2.5.0] — 2026-10-29

### Added
- **Value pages** for every person, studio, character, genre and tag.
- **Editing many titles at once** from the library's select mode.
- **Folder import**: bring in what is already on disk, read the way it is sorted, with a preview
  and a kept session; entries can be their file names.
- Entries can belong to a section of their work (a volume, a season, a year).
- The activity corner shows the library's running job beside the downloads.

### Fixed
- A type change never leaves a title on two shelves; media imported under a freed number lands on
  the right chapter.

## [2.4.0] — 2026-10-25

### Added
- **Metadata**: library-wide operations on values — rename, merge, move, replace — previewed and
  revertible, and **rules** for values on their way in.

## [2.3.0] — 2026-10-09

### Changed
- Recipes, sources and reader settings travel with the library.
- One source for the version, written everywhere by one tool.

## [2.2.0] — 2026-09-06

### Added
- A title may wear several covers; one with none shows its own media.
- Your own order for source groups and links; a source you are done with can be frozen.
- The name a chapter's file arrived under is kept.

### Fixed
- A renumbered chapter no longer blocks the number it freed.

## [2.1.0] — 2026-08-30

### Added
- Every stored file carries a checksum, and the vault can be asked whether it is whole.
- Every chapter describes itself in a `ComicInfo.xml`.

### Changed
- A field's type is a promise, and every field draws itself; Settings is a rail of sections.

## [2.0.1] — 2026-08-26

### Added
- Source groups fold in the browser.

## [2.0.0] — 2026-08-25

### Added
- **Episodes**: a chapter can be a video — stored ready to play, previewed as a contact sheet,
  played in place.
- **Fields you define**, and a studio field; one field registry for the whole app.
- The keys, menus and downloads a browser is expected to have.

### Changed
- A new interface, built from the approved design canvas.

## [1.2.1] — 2026-08-22

### Fixed
- Every cached thing is versioned by something that cannot repeat.
- The defects an independent audit of the whole app turned up.

## [1.2.0] — 2026-08-19

### Changed
- The library is served from the index and verified against the vault behind the window; a
  library being read says so instead of looking empty.

## [1.1.0] — 2026-08-17

### Added
- Installers for Windows, macOS and Linux.
- Page capture, the reader's page rail, and a one-time migration of older archives.

### Changed
- Listings are backed by the index, and a launch syncs only what changed.

## [1.0.0] — 2026-07-26

### Added
- The first release: a local-first media vault with an embedded capture browser — per-site
  recipes, an explicit draft with per-field provenance, armed downloads, a library with linked
  faceted filters, and a reader.

[Unreleased]: https://github.com/witalic/longbox/compare/v3.8.0-beta.3...HEAD
[3.8.0-beta.3]: https://github.com/witalic/longbox/compare/v3.8.0-beta.2...v3.8.0-beta.3
[3.8.0-beta.2]: https://github.com/witalic/longbox/compare/v3.8.0-beta.1...v3.8.0-beta.2
[3.8.0-beta.1]: https://github.com/witalic/longbox/compare/v3.7.2...v3.8.0-beta.1
[3.7.3]: https://github.com/witalic/longbox/compare/v3.7.2...v3.7.3
[3.7.2]: https://github.com/witalic/longbox/compare/v3.7.1...v3.7.2
[3.7.1]: https://github.com/witalic/longbox/compare/v3.7.0...v3.7.1
[3.7.0]: https://github.com/witalic/longbox/compare/v3.6.5...v3.7.0
[3.6.5]: https://github.com/witalic/longbox/compare/v3.6.4...v3.6.5
[3.6.4]: https://github.com/witalic/longbox/compare/v3.6.3...v3.6.4
[3.6.3]: https://github.com/witalic/longbox/compare/v3.6.2...v3.6.3
[3.6.2]: https://github.com/witalic/longbox/compare/v3.6.1...v3.6.2
[3.6.1]: https://github.com/witalic/longbox/compare/v3.6.0...v3.6.1
[3.6.0]: https://github.com/witalic/longbox/compare/v3.5.0...v3.6.0
[3.5.0]: https://github.com/witalic/longbox/compare/v3.4.0...v3.5.0
[3.4.0]: https://github.com/witalic/longbox/compare/v3.3.0...v3.4.0
[3.3.0]: https://github.com/witalic/longbox/compare/v3.2.0...v3.3.0
[3.2.0]: https://github.com/witalic/longbox/compare/v3.1.0...v3.2.0
[3.1.0]: https://github.com/witalic/longbox/compare/v3.0.0...v3.1.0
[3.0.0]: https://github.com/witalic/longbox/compare/v2.9.1...v3.0.0
[2.9.1]: https://github.com/witalic/longbox/compare/v2.9.0...v2.9.1
[2.9.0]: https://github.com/witalic/longbox/compare/v2.8.0...v2.9.0
[2.8.0]: https://github.com/witalic/longbox/compare/v2.7.1...v2.8.0
[2.7.1]: https://github.com/witalic/longbox/compare/v2.7.0...v2.7.1
[2.7.0]: https://github.com/witalic/longbox/compare/v2.6.0...v2.7.0
[2.6.0]: https://github.com/witalic/longbox/compare/v2.5.0...v2.6.0
[2.5.0]: https://github.com/witalic/longbox/compare/v2.4.0...v2.5.0
[2.4.0]: https://github.com/witalic/longbox/compare/v2.3.0...v2.4.0
[2.3.0]: https://github.com/witalic/longbox/compare/v2.2.0...v2.3.0
[2.2.0]: https://github.com/witalic/longbox/compare/v2.1.0...v2.2.0
[2.1.0]: https://github.com/witalic/longbox/compare/v2.0.1...v2.1.0
[2.0.1]: https://github.com/witalic/longbox/compare/v2.0.0...v2.0.1
[2.0.0]: https://github.com/witalic/longbox/compare/v1.2.1...v2.0.0
[1.2.1]: https://github.com/witalic/longbox/compare/v1.2.0...v1.2.1
[1.2.0]: https://github.com/witalic/longbox/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/witalic/longbox/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/witalic/longbox/tree/v1.0.0
