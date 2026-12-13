// A panel hanging from its trigger — MenuButton.vue's menu, ToolbarPopover.vue's
// popover. It is TELEPORTED and fixed-positioned: every band sits in a
// `.viewcol`, which clips its overflow, so an absolutely-positioned panel came
// out sliced. Measuring the trigger and drawing over the page is the only way a
// panel can be wider or taller than the strip that owns it. It hangs 6px under
// the trigger, its right edge on the trigger's (flipped above when the bottom
// is too close), and `pos.caret` is where the trigger's middle falls on it.
// `width` is what it is drawn at until it is in the page and can be measured.
import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue'

// A press in a page: it lands in the page's <webview>, another process, so the
// window's document never sees that mousedown. The page's preload says so
// (`page-press`), and BrowserView passes it on as this window event.
export const PAGE_PRESS = 'lb-page-press'

// A panel standing by itself, with no trigger to hang from (the corner's quick
// look, a release that is out): a press outside it, in a page too, or Esc
// closes it — but not one on the button that opened it, which does that itself.
export function usePanel(opener: string, close: () => void) {
  const panel = ref<HTMLElement | null>(null)
  function outside(e: PointerEvent) {
    const at = e.target
    if (at instanceof Element && (panel.value?.contains(at) || at.closest(opener))) return
    close()
  }
  function onKey(e: KeyboardEvent) {
    if (e.key === 'Escape') close()
  }
  onMounted(() => {
    document.addEventListener('pointerdown', outside, true)
    document.addEventListener('keydown', onKey)
    window.addEventListener(PAGE_PRESS, close)
  })
  onBeforeUnmount(() => {
    document.removeEventListener('pointerdown', outside, true)
    document.removeEventListener('keydown', onKey)
    window.removeEventListener(PAGE_PRESS, close)
  })
  return panel
}

export function usePopover(width: () => number) {
  const open = ref(false)
  const root = ref<HTMLElement | null>(null)
  const panel = ref<HTMLElement | null>(null)
  const pos = ref({ left: 0, top: 0, caret: 0, above: false })
  const inDialog = ref(false) // hung from a button of a dialog: drawn over it

  function place() {
    const el = root.value
    if (!el) return
    const r = el.getBoundingClientRect()
    const w = panel.value?.offsetWidth || width() // as it is drawn, once it is
    const h = panel.value?.offsetHeight ?? 0
    const below = r.bottom + 6
    const above = !!h && below + h > window.innerHeight - 8
    const left = Math.max(8, Math.min(r.right - w, window.innerWidth - w - 8))
    pos.value = { left, top: above ? Math.max(8, r.top - 6 - h) : below, caret: r.left + r.width / 2 - left, above }
  }

  async function show() {
    inDialog.value = !!root.value?.closest('[data-modal]')
    open.value = true
    place()
    await nextTick()
    place() // again with the real height, now that it is in the DOM
  }
  function close() { open.value = false }
  function toggle() { return open.value ? close() : show() }

  // a dialog the panel opened (a confirmation, the master password) is part of
  // it; the dialog it hangs in is not
  function onDocDown(e: MouseEvent) {
    // the path as the press began: a row its own press removed is still inside
    const path = e.composedPath()
    if ((root.value && path.includes(root.value)) || (panel.value && path.includes(panel.value))) return
    const modal = path.find((n) => n instanceof Element && n.hasAttribute('data-modal')) as Element | undefined
    if (modal && !modal.contains(root.value)) return
    open.value = false
  }
  // Esc closes the panel and nothing under it: the key is claimed on its way
  // down (`defaultPrevented` tells the view), before the dialog the panel hangs
  // in hears it; a field of the panel's with a use of its own for it stops it.
  function onEsc(e: KeyboardEvent) {
    if (e.key !== 'Escape' || !open.value) return
    const top = [...document.querySelectorAll('[data-modal]')].pop()
    if (top && !top.contains(root.value)) return // a dialog the panel opened is over it
    e.preventDefault()
    if (inDialog.value) e.stopPropagation()
    if (inDialog.value || e.eventPhase !== Event.CAPTURING_PHASE) open.value = false
  }
  // Fixed-positioned, it FOLLOWS the trigger when the page moves under it, and
  // gives up only when the trigger is gone from the viewport. Closing on any
  // scroll looked right until a panel whose own click changed the list behind
  // it: removing a row re-flows that list, the container scrolls by a pixel,
  // and the panel shut itself the moment it was used.
  function onScroll(e: Event) {
    if (panel.value?.contains(e.target as Node)) return // reading a long list
    const r = root.value?.getBoundingClientRect()
    if (!r || r.bottom < 0 || r.top > window.innerHeight) {
      open.value = false // nothing left to hang from
      return
    }
    place()
  }

  onMounted(() => {
    document.addEventListener('mousedown', onDocDown)
    document.addEventListener('keydown', onEsc, true)
    document.addEventListener('keydown', onEsc)
    window.addEventListener(PAGE_PRESS, close)
    window.addEventListener('resize', close)
    window.addEventListener('scroll', onScroll, true)
  })
  onBeforeUnmount(() => {
    document.removeEventListener('mousedown', onDocDown)
    document.removeEventListener('keydown', onEsc, true)
    document.removeEventListener('keydown', onEsc)
    window.removeEventListener(PAGE_PRESS, close)
    window.removeEventListener('resize', close)
    window.removeEventListener('scroll', onScroll, true)
  })
  return { open, root, panel, pos, inDialog, place, show, close, toggle }
}
