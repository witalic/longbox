# longbox — a reader's pages at the window's height

Status: **built** — mockup [fit-pages](fit-pages-mockup.html), approved by the owner (2026-12-12).

The owner's own browser extension, *Manga Fit Height* (MIT), brought into the built-in browser: a
site's page images, picked once, are drawn a window high, the scroll stops at each and keys go a
page. It knows no site — the owner shows it the pages — so it stays inside longbox's scope.

## What it does

- **A button beside the shield.** Quiet on a site not set up; lit, with the number of pages fitted,
  where it works. Its panel, in the shield's grammar:
  - on a site not set up, **Pick a page on the screen**: a click on one page image (or on a frame
    around pages, which stands for the biggest image in it) and every image like it is fitted;
  - on one that is: the selector (editable), how many pages fit and how many images were left out
    as too narrow, the narrowest width a page may have, the site's own bar along the top (typed or
    **Detect**ed), and the reading switches — stop at each page, the reader's keys go a page, open
    at the first page, dim around the page (how dark), fade the pages beside it, free the pages
    from the site's frames; the head's switch turns it off for the site and keeps the settings;
    **Forget this site**, **To the first page**.
- **The reader's own keys** (owner, 2026-12-12): `reader.next` and `reader.prev` of keys.ts —
  → and Space forward, ← back by default, rebound in Settings → Keyboard for the reader and here
  alike — not the extension's ↑ ↓. A key that has no page to go to is left to the site.
- **A reader that turns pages in place** — a new address without a new document, or new images
  with no new address at all — has its new pages fitted and, when asked, brought in from the first.

## Where things live

- The settings are a site's (`fitpages.ts`), kept with the window's preferences in the vault
  (`lb.fitPages`, through local.ts) — a vault opened on another computer reads the same way. A site
  is named as the shield names it (`hostOf`, without `www.`).
- The page's part is a section of `shell/pick-preload.js`, in the top frame. The window sends a
  page its site's settings and the reader's keys (`fit-apply`) when its document is ready, after
  an in-page navigation, and whenever the settings or the keys change; it asks for a pick, the
  bar's height and the first page. The page says how many pages it fits (`fit-count`), what was
  picked (`fit-picked`) and how high the bar is (`fit-header`).

## Changed from the extension

- **The dimming is a shadow around the page in front only.** The extension gave every fitted
  image the shadow, so each laid it over the one before and only the last page stayed bright.
- **The site's bar is left out once**, by the scroller's padding. The extension also gave each
  page a margin of it, so the first page's stopping place fell above the document and a key press
  snapped straight back.
- **The first page is gone to** only when a document first gets its settings or a reader turns in
  place — the first page as it was gone, or showing another picture. Not whenever a setting
  changes, nor when the reader writes the page into its address as it scrolls, nor when more pages
  load: each of those threw a reader back to page 1.
- **A page still to come is a page already.** A reader that loads its pages as they come into view
  shows a stand-in until then — no picture, or a small one while the real address waits in a
  `data-*` attribute. The extension left the stand-in out as too narrow, so it was drawn at its own
  size, grew as its picture arrived and moved the page being read (the scroll snapping onto it as
  well), and the keys found no page after the last loaded one and left the turn to the site.
- **What is changed is given back.** An image's own sizes and the frames' are noted before they
  change and restored when the pages are off, forgotten, picked anew, or the frames no longer
  freed. A pick stays on the page picked, and Esc stops it from the page or the window.
- Not taken over: the extension's own language switch (longbox speaks English) and its diagnostics
  (the count of pages fitted and left out says what they said).
