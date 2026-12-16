# Design system

> **Status: approved and built, 2026-12-09/10.** Mockup:
> [design-system-mockup.html](design-system-mockup.html). The mockup's stylesheet, down to "the
> page around the specimens", was the proposal for `frontend/src/styles.css`. What the app
> carries now is in `styles.css` and the part components, and this note follows it.

## Why

The interface grew screen by screen. Each screen drew its own copy of a part when the shared one
did not quite fit. An inventory taken before this note found:

- 25 font sizes, 17 radii, 16 z-index values and 19 drop shadows written by hand;
- 114 literal colours in components, some of which the light theme cannot change;
- most parts existing in two to eight local versions, for example:
  - five danger buttons;
  - icon buttons at eight sizes;
  - four menu looks;
  - 15 chip rules;
  - about 45 section-label rules.

`styles.css` held colour tokens and a few classes, but no tokens for type, size, space, elevation
or layers.

## The laws

1. **Tokens only.** A component's style never writes a raw font size, radius, colour, shadow or
   z-index; it names a token. A style lint enforces this.
2. **One part per job.** Every button is `.btn` and every menu is `.menu`. Where a screen needs
   something the part does not do, the part grows a variant, in `styles.css`. A local copy is
   never the answer.
3. **Content never moves a part's geometry.**
   - A cover tile keeps two lines for its title whether it needs them or not.
   - A row, chip, badge, button, tab and meta line never wrap. Overflow is cut with an ellipsis,
     with the whole text in the part's tooltip.
     Its line is at least 1.3 tall: a line of 1 cuts the tails of g, p and y off with the rest.
   - Only containers (a dialog, a card, a page) grow with what they hold.
4. **Both themes are the same design.** Anything drawn over media (scrim, shade, text on a cover)
   and every shadow is a theme token, so the light theme is never handed the dark one's values.

## Tokens

| Group | Tokens |
|---|---|
| Colour | the theme set as before (`--bg … --cens`), plus the new tokens below |
| New colour | `--danger`, `--stand-in` (a cover not loaded, or none), `--scrim` (behind a dialog), `--shade` and `--on-media` (anything over a cover), `--letterbox` (a video's own black, in either theme) |
| Families | `--sans`, `--mono` |
| Type | `--fs-label` 9 and `--fs-meta` 10 (mono only); `--fs-small` 11, `--fs-ui` 12, `--fs-body` 13, `--fs-title` 15, `--fs-display` 22; two named display sizes, `--fs-name` 30 (the name heading a title's or a value's page) and `--fs-initial` 40 (a value's initials with no picture) |
| Heights | `--h-chrome` 40, `--h-band` 44, `--h-row` 36, `--h-ctl` 30, `--h-ctl-s` 26, `--h-chip` 24, `--h-inline` 20, `--h-badge` 18 |
| Radii | `--r-in` 4 (inside a control), `--r-ctl` 6 (controls, covers, thumbnails), `--r-box` 10 (every surface), `--r-pill` 999 |
| Space | `--sp-1` … `--sp-7`: 4, 6, 8, 12, 16, 24, 32; `--edge` 24 (a surface's left edge: a view's; a side panel or popover sets its own) |
| Elevation | `--sh-1` (a cover), `--sh-2` (menu, popover, toast), `--sh-3` (dialog), `--ring` (focus) |
| Layers | `--z-sticky` 10, `--z-menu` 100, `--z-dialog` 200, `--z-toast` 300, `--z-veil` 900; a toast stands above a dialog so an error from a dialog's own action is seen |
| Tiles | `--tile-s` 104, `--tile-m` 158, `--tile-l` 220 |

Icons come in five sizes, and `Icon` picks the stroke from the size:

| Size | Stroke | Used for |
|---|---|---|
| 10 | 2.4 | an inline button |
| 12 | 2.1 | compact controls and chips |
| 14 | 1.9 | controls |
| 16 | 1.8 | the rail and bands |
| 20 | 1.6 | an empty state |

## Parts

| Part | Variants | For |
|---|---|---|
| `.btn` | `.accent`, `.ghost`, `.danger`, `.danger.fill`, `.on`, `.done`, `.small` | A labelled action. `.accent` once per area. `.danger.fill` only as the confirming button of a dialog that deletes. `.on` when the button's panel is open, or what it sets is on. |
| `.lnk` | `.quiet`, `.plain`, `.danger` | A text action inside prose or a section head. `.plain` reads as the text it stands among until pointed at. `.danger` when it cannot be taken back. |
| `.iconbtn` | `.small` (26), `.inline` (20), `.plain`, `.on`, `.media`, `.danger` | An action without a word. `.inline` sits inside a chip, field, tab or row. `.media` sits over a cover. `.danger` turns red when pointed at, for an action that removes something. |
| `.seg` | `.small`; `.opt.ic`; `.k` (what it sets, inside the track) | One of a few. The only segmented control. |
| `.tabs` / `.tab` | — | Panels of one surface |
| `.in` | `.small`, `.area`, `.bad`; `.inbox` around it for a search | Typed text |
| `.dd` | `Dropdown`'s `block` (a form's field), `choice` (one of a few that always holds, in a row of buttons: never lit), `end` (its list hangs from its right edge) | A dropdown's trigger (`Dropdown`, `Combo` keep their behaviour); its list opens over it where there is no room under it |
| `.check` + `.fbox` / `.radio`; `.toggle` | `.fbox.media` over a cover | Choices |
| `.chip` | `.on`, `.inc`, `.exc`, `.dashed`, `.rm`, `.link`; `.k`, `.v`, `.sign` inside | A value, always a pill. Only a button, a link or `.link` shows it can be clicked; a long value is cut in its `.v`. |
| `.badge` | `.large`, tones, `.solid`, `.media`; `.numbadge` | A mark or a count |
| `.eyebrow`, `.sechead`, `.hint`, `.err`, `.meta`, `.count`, `.h1`, `.title`, `.prose` | `.meta.hot` (something is going on); `.title.link` (opens the page of what it names) | Text roles |
| `.callout` | `.info`, `.warn`, `.danger`, `.good` | A note inside a view |
| `.bar` (`ProgressBar`), `.spin` | `.done`, `.bad`, `.quiet` (a share of a whole, nothing under way); `.small` | Progress |
| `.card` + `.srow` | — | A group of settings or facts |
| `.menu` / `.item` | `.sep`, `.mlabel`, `.on`, `.danger`; `.v` (the label, cut when long), `.meta`, `.tick` inside | Every menu: `MenuButton` (an icon, or a labelled `.btn`), `Dropdown`, the tab list, context menus |
| `.pop` | — | A popover with a head; same surface as a menu |
| `Dialog` (`.scrim`, `.dialog`) | `form` (Enter in a field submits); `.wide` (a surface of settings), `.large` (a list to work in, with bands of its own) | Every modal question: one component, under `ConfirmModal` and `MasterDialog`. The vault-lost veil keeps its own layout on its scrim and surface. |
| `Toast` (`.toast`), in App.vue's stack | note, `.good`, `.danger`; an `icon` of its own | Every passing answer: the store's error and notice; a view's own (the library's Undo) is teleported into the stack |
| `EmptyState` | `.inset` | Nothing here, and what to do about it |
| `.list` + `.row`, `.navitem`, `.railsec`, `.table` (`.th`, `.tr` on `--cols`; `.grp`, a line between groups of rows) | `.dense` (30), `.two` (44), `.on`, `.link` (says it can be clicked), `.row.add`; `.table.flush` (full-bleed in a view, a line under each row), `.table.flush.tree` (its `.grp`s are lines over what they hold, folded by a click: `.head`, `.label`), `.fig` (a cell of figures: `.dim`, `.warn`, `.bad`); a row's icon takes `.hot`, `.good`, `.warn`, `.bad` | Lists. Three heights only; a row never wraps, its `.main` is cut. Actions (`.acts`) at the end, shown on hover. |
| `.chrome`, `.band`, `.lfoot` | `.right`; `.tabs` inside a `.band` | The 40 / 44 / 44 bands: the surface's `--edge` on the left, 16 on the right. `.chrome` is the window's own strip (the browser toolbar, the launcher's title bar; the tab strip takes it when it is redrawn); `.band` is every head and tool line, a button included; `.lfoot` closes a view or a panel |
| `.tiles`, `.tile` + `.cover`, `.ptile` | three sizes (`--tile`); `.cover.none` (an initial, no art); `.nw` / `.ne` corners, `.prog`; `.tt` (two lines kept), `.tm`; `.link`, `.on` | Every cover and every page thumbnail; a page's number is a `.badge.media` |
| `Avatar` | 20, 28, 40; `src` for their picture | A person, with one hue per name everywhere (`nameColor` in `data.ts`) |

How the cover grids lay out, and their variants, is the second polishing pass; this one gives them
one tile.

## How it lands

1. **Tokens.** The tokens go into `styles.css`, and the global classes that already existed take
   their values. `.acton` becomes `.on`, `.seg.text` becomes `.seg.small`, and `.pill` becomes
   `.dd`.
2. **Parts, one commit each, across every screen at once.** Most part names are already in use
   locally:
   - `.hint` in 16 files;
   - `.row` and `.err` in 12;
   - `.chip` in 10.

   So a part becomes global in the commit that moves every one of its copies onto it. It never
   lives beside its own local copies. In order:
   1. buttons, links and icon buttons
   2. fields and checks
   3. segments and tabs
   4. chips
   5. badges and avatars
   6. text roles
   7. callouts and progress
   8. menus, popovers and cards
   9. `Dialog`, the toast host and `EmptyState`
   10. rows and tables
   11. bands
   12. tiles

   `Icon` takes its stroke from its size in the first of these.
   Before the parts, the hand-written font stacks became `var(--sans)` / `var(--mono)`.
3. **The rest of each screen.** What was left of each screen's own styles (230 raw values in 38
   files) moved onto the tokens.
4. **The guard.** `frontend/stylelint.config.mjs` fails any component style that writes a raw
   font size, radius, colour, shadow or a layer above 3. It runs as `npm run lint:css` with the
   checks and in CI. `styles.css` is where those values live, so it is the one file it skips.
