# Activity

Status: **approved** (owner, 2026-12-10), with
[activity-window-mockup.html](activity-window-mockup.html). It takes the place of the panel in
[activity-mockup.html](activity-mockup.html).

The panel said what was going on and forgot it the moment it ended: no history of downloads, no
speed, imports and transfers in one list. Activity is now a place of its own.

## Decisions

- **A place, like Import or Settings:** a screen of its own (design/navigation.md, D4), its own
  line in the rail (with how much is running), and sections in the rail below: Now, Downloads,
  Imports, Library jobs, and Unfiled — the files of the library's downloads folder.
- **What runs stands at the top of its section**, with its speed and the time left. **Now** is all
  of it in one list, and the last few downloads that ended. Pages captured off a site's reader are
  a download too.
- **What ends moves to the section's history**, with what came of it. A failure says why; one that
  was stopped is not a failure.
- **The history is the vault's** (`.longbox/history.json`, `library/history.py`; an import's
  report stays in `state.json`, where it was): it outlives a restart and moves with the library.
  The newest 2,000 downloads and 500 jobs are kept, and the last 100 imports.
- **Clearing takes the list only** — all of it, what is older than a month, or what failed or was
  stopped. The files stay.
- **The corner stays** while something runs or waits. A click opens a quick look over the page in
  front, so a page in the browser need not be left to see how far a file is.
- **Closing the window while something downloads** asks in a dialog of its own, with what is still
  running; nothing else of Activity opens for it.

## Where a row comes from

| Row | Recorded by |
|---|---|
| a download that ended | the sidecar, as the shell reports its end (`routers/downloads.py`) |
| pages captured off a reader | the window, when a sitting is over and its last pages are stored |
| a check, a rebuild, a metadata run… | the pass's own record (`Health.record`); one that broke, `passes.py` |
| the pass over the previews, once per vault | `library/previews.py`, when it went through; running, it can be paused |
| a playable copy | the copies' worker, unless the library was closing |
| media added by hand | the request that stored it |
| an import | its report (`routers/imports.py`) |

A row that cannot be written costs nothing: what it tells of is done already.

A transfer's time is the time it moved, pauses left out, so its average speed is the truth. Its
speed is the shell's own measure; one that has said nothing for five seconds says none.
