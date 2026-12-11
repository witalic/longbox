// A list of titles, however it was found — the library's results, a value
// page's works: the page of it on screen, and several of it picked to be
// edited or deleted at once. What draws it is TitleGrid; what narrows and
// picks, TitleControls.
import { computed, reactive, ref } from 'vue'
import { api } from './api'
import { askConfirm } from './confirm'
import { deleteTitles } from './nav'
import { refreshLibrary, runVaultPass, store, type Density, type LibraryFilters } from './store'
import type { TitleCard } from './data'

// A hard limit: the detailed rows' previews are heavy.
const PAGE: Record<Density, number> = { grid: 48, dense: 60, expanded: 12 }

// `at`: where the list stands — the view it is in, and the page.
export function usePages(results: () => TitleCard[], at: () => { sel: LibraryFilters; page: number } | null) {
  const size = computed(() => PAGE[at()?.sel.density ?? 'grid'])
  const total = computed(() => Math.max(1, Math.ceil(results().length / size.value)))
  const page = computed(() => Math.min(Math.max(1, at()?.page ?? 1), total.value))
  const titles = computed(() => results().slice((page.value - 1) * size.value, page.value * size.value))
  const range = computed(() => {
    const n = results().length
    if (!n) return '0 titles'
    return `${(page.value - 1) * size.value + 1}–${Math.min(page.value * size.value, n)} of ${n} title${n === 1 ? '' : 's'}`
  })
  function go(to: number) {
    const place = at()
    if (place) place.page = Math.min(Math.max(1, Math.floor(to) || 1), total.value)
  }
  return reactive({ total, page, titles, range, go })
}

// "All" is everything the list found, not the page of it on screen.
export function usePicking(results: () => TitleCard[]) {
  const on = ref(false)
  const ids = ref<string[]>([])
  const editing = ref(false) // the bulk editor docks where the filters are (design/bulk-edit.md)
  function turn(to: boolean) {
    on.value = to
    ids.value = []
    editing.value = false
  }
  const has = (id: string) => ids.value.includes(id)
  function toggle(id: string) {
    const i = ids.value.indexOf(id)
    if (i >= 0) ids.value.splice(i, 1)
    else ids.value.push(id)
  }
  function all() {
    ids.value = results().map((t) => t.id)
  }
  async function remove() {
    const going = ids.value, n = going.length
    if (!n) return
    const ok = await askConfirm({
      title: 'Delete titles', danger: true, okLabel: `Delete ${n}`,
      message: `Delete ${n} title${n === 1 ? '' : 's'} from the library? This removes their files on disk.`,
    })
    if (!ok) return
    await deleteTitles([...going])
    if (ids.value === going) turn(false) // not a selection made since
  }

  // What an Apply did, with the way to take it back while it is fresh — the run
  // stays in Metadata › History either way.
  const applied = ref<{ id: number; text: string } | null>(null)
  let timer: number | undefined
  function done(run: { id: number; text: string } | null) {
    applied.value = run
    window.clearTimeout(timer)
    if (run) timer = window.setTimeout(() => { applied.value = null }, 12000)
  }
  async function undo() {
    const run = applied.value
    if (!run) return
    done(null)
    await runVaultPass(async () => {
      const out = await api.metaRevert(run.id)
      const left = [
        out.kept ? `${out.kept} changed since, kept as they are now` : '',
        out.failed ? `${out.failed} could not be written (unreadable or in use)` : '',
      ].filter(Boolean).join('; ')
      if (left) store.error = `Undone in ${out.reverted}; ${left}.`
    })
    await refreshLibrary()
  }
  return reactive({ on, ids, editing, applied, turn, has, toggle, all, remove, done, undo })
}
export type Picking = ReturnType<typeof usePicking>
