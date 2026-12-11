# Sources and saved links

Status: **approved** (owner, 2026-12-11). The browser's side, the star and the rail, is in
[saved-pages-mockup.html](saved-pages-mockup.html) (the Sources page drawn there was not taken).
The Sources page is in [sources-page-mockup.html](sources-page-mockup.html). Together they take the
place of [sources-mockup.html](sources-mockup.html).

A site can hold a hundred saved links, and they were one flat list: in the browser's rail, and in a
panel of the Sources page. Links are now kept in folders, and the Sources page is the list of them.

## Folders

- **A folder belongs to one site.** It is a name in that site's entry of `sources.json` (schema 4):
  `folders` holds the site's folders in the owner's order, and a link names the one it is in. A
  link with none is in no folder.
- **The two never disagree.** A folder a link names is one of the site's, whatever a client sends;
  an empty folder keeps until it is deleted.
- **The order is one list.** A site's links stay one list; a folder shows its own in that order.
- **Every drawing has the same order:** groups, the sites in each, a site's folders, the links in
  each, then the links in no folder.
- **A site's folders can be copied to others, empty** (owner, 2026-12-11): from the site's line, a
  panel of the other sites to tick, in the groups and the order the Sources page has them — a
  group's line ticks all of it. Each gets the folders it has not got — a name in any case is the
  same folder — after its own, in the first site's order; no link moves. One change, undone as one.
- A site's links, its folders and changes to several sites at once go over as whole lists in one
  write (`PUT /api/source-layer`), so a change can be taken back by sending what was there before.
- A link saved on a site that was removed from Sources brings the site back with what it kept. The
  browser never sees a removed site's links, so it must not be able to replace them.

## The star

- **Pressing it saves at once**, into the folder a page of that site was last saved into
  (`saveTo`). Nothing has to be answered.
- **Its panel hangs under it**, as the key's and the shield's do, and is where the name and the
  folder are changed, a folder is made, the page is put on the pages of values (design/value-pages.md,
  §5a), or it is taken back out. Choosing a folder is what the site remembers.
- The panel stays with the page the star was pressed on, wherever its tab goes meanwhile.

## The rail

A site opens its homepage; its chevron unfolds its folders, each opening into its links, then the
links in no folder. Each level looks like what it is: a site in bold, a folder with a filled folder,
a link with the red star. An empty folder is not shown.

## The Sources page

- **The page is the list of links**, as a tree in the rail's order. There is no column beside it:
  the site is chosen in a dropdown, and a site's line or a folder's only folds what is under it.
- **One band.** At rest it holds the search, the site, the folder, folding the whole tree,
  **Manage sites** and **Add a link**; with something selected the same band holds what can be done
  with it, as the Library's does. The controls stand at the right, the count of links at the left.
  In a narrower window the dropdowns narrow, then the buttons keep only their icons.
- **A folder is chosen by its name** (owner, 2026-12-12): on every site listed, the folder of that
  name, or the links in none. Like a search it opens every line and leaves out those holding none;
  a site that has no such folder lets the choice go. Folding the whole tree shuts every site and
  folder listed, and with all of them shut it opens them all.
- **What cannot be done is not shown.** No button stands dim waiting for a selection.
- **Anything moved, deleted or reordered can be taken back** from the answer that says it is done.
  A change is written only over what it was made on: if something else changed the same list
  meanwhile, it is refused and said so, and so is taking it back. A link put on a site that was
  not listed is not taken back: the site may have come back with links it kept.
- **A link's line says which value pages it is on**, and its tag button ties it to more
  (design/value-pages.md, §5a); ticked links are tied together from the band.
- **Opening a link, or a site's homepage, opens a tab behind**, and the page stays: it is for
  arranging links, and the rail is for going to them.
- **Sites are managed in a window of their own** (groups, order, shown in the browser or not,
  clearing, removing), and a site's settings in another. They are needed rarely.
