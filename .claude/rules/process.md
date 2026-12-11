# Process

Loaded every session (global rule — no `paths`).

- **The owner does all live testing** in the running app. Never take over the screen to poke the
  UI; verify with the offline test suite, the type-check and the build — and for UI changes a
  smoke load of the built UI over the test vault (`.dev/vault`) or an off-screen Electron harness
  — then hand over.
- Verification pipeline after any change:
  - backend: `cd backend && ../.venv/Scripts/python.exe -m pytest`
  - frontend: `cd frontend && npx vue-tsc --noEmit && npm run build && npm test && npm run lint:css`
    (a change to `data.ts`, `normalize.ts`, `tabstrip.ts`, `local.ts` or `updates.ts` comes with its
    test in `<module>.test.ts`)
  - shell scripts: `node --check shell/<file>.js`
- **UI redesigns are mockup-first:** build a self-contained HTML mockup in `design/`, screenshot
  it to verify it actually looks right, get the owner's approval, only then implement. When the
  owner says lines/spacing need "fixing", fix within the current design — do not redesign.
- **The design system** (`design/design-system.md`) is the law for every surface:
  - **Tokens only.** Heights 40 (chrome) / 44 (bands) / 36 (rows) / 30 (controls) / 26 (compact);
    ONE `--line` colour; radii 4 / 6 / 10 / 999; text 9 / 10 (mono) / 11 / 12 / 13 / 15 / 22.
    Tokens have a single source: `frontend/src/styles.css`. A component's style names them and
    never writes a raw size, radius, colour, shadow or layer — `npm run lint:css` fails it.
  - **One part per job.** `.btn`, `.iconbtn`, `.in`, `.seg`, `.tabs`, `.chip`, `.badge`, `.menu`,
    `.pop`, `.card`, `.row`, `.table`, `.band`, `.tile`, … and `Dialog`, `Toast`, `EmptyState`,
    `Avatar`, `Stars`, `ProgressBar`. A need the part does not meet grows a variant in
    `styles.css`; a local copy is never the answer. A local class with the same bare name as a
    part or one of its modifiers (`.two`, `.dense`, `.tr`) is renamed for its role.
  - **Content never moves a part's geometry**: a tile keeps two title lines, single-line parts
    clip with an ellipsis (the whole text in the tooltip); only containers grow.
- New backend behavior lands with tests in `backend/tests/`.
