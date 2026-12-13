'use strict'
// Injected into the <webview> that hosts a source site (design/state-model.md).
//
// Two jobs, read-only against the page:
//  1. Pick mode — highlight the element under the cursor; on click hand the host
//     the element's DOM chain so the inspector can compose a precise selector,
//     and live-preview any candidate selector (highlight + count + values).
//  2. Snapshot — given recipe rules (ordered candidate lists), extract field
//     values from the RENDERED DOM in one shot, including cover bytes fetched
//     through the page's own context (cookies + referer) so what is captured is
//     exactly what the user sees. The host builds the draft from this snapshot,
//     never from the page.
//
// It runs in every frame of the page (main.js). The host talks to the top one
// only, so in the others the jobs above never start; what every frame does on
// its own is the File System Access guard, reporting gestures, and the link
// and mouse-button shortcuts at the bottom, and holding back the media of a
// tab opened behind another until it is shown. The one thing it writes into a
// page is a login the owner fills (the password manager, at the end) — into
// the top frame only.

const { ipcRenderer, webFrame } = require('electron')

// Kill the File System Access API in the PAGE's world: sites that "save" via
// showSaveFilePicker bypass Electron's will-download entirely, so the armed
// chapter capture never sees the file. Without FSA they fall back to a classic
// blob download, which will-download intercepts.
webFrame.executeJavaScript(
  'try { delete window.showSaveFilePicker; delete window.showDirectoryPicker; delete window.showOpenFilePicker } catch (e) {}',
).catch(() => {})

let picking = false
let overlay = null

function esc(s) {
  return window.CSS && CSS.escape ? CSS.escape(s) : String(s).replace(/[^a-zA-Z0-9_-]/g, '\\$&')
}
// Classes a lazy loader or a widget flips at runtime. Baking one into a
// selector is the classic trap: it matches the element you picked (already
// loaded) and nothing on the next page (not loaded yet, or loaded and the
// class since removed).
const STATE_CLASS = new RegExp(
  '(^|[-_])(' +
  'active|hover|focus|selected|checked|current|open|show|shown|hidden|visible|' +
  'lazy|lazyload|lazyloaded|loaded|loading|loads|preload|preloader|entered|inview|in-view|' +
  'ready|done|complete|completed|initialized|init|animated|error|fail|failed|' +
  'is|js|css|sc|ng|svelte' +
  ')([-_]|$)', 'i')
function usefulClass(c) {
  // drop our own highlight marker and dynamic/stateful classes: anything with a
  // digit (`tag-2937`, `col-6`) or a state token — they make otherwise-identical
  // items look distinct, and change under the selector's feet.
  return c && c !== '__lb_hit' && c.length < 40 && !/\d/.test(c) && !STATE_CLASS.test(c)
}
function leafSeg(el) {
  const tag = el.tagName.toLowerCase()
  const classes = [...el.classList].filter(usefulClass).slice(0, 2)
  return classes.length ? `${tag}.${classes.map(esc).join('.')}` : tag
}
function sameKind(a, b) { return a.tagName === b.tagName && leafSeg(a) === leafSeg(b) }
// Inline "chip" containers a click may land inside — climbing to one of these to catch the
// whole repeated item is safe; climbing into a block (div/td/section) is NOT (it would
// swallow a whole column), so those are excluded.
const CHIP_TAGS = new Set(['A', 'SPAN', 'B', 'I', 'EM', 'STRONG', 'SMALL', 'LABEL', 'LI'])
function repeats(el) {
  return !!el.parentElement && [...el.parentElement.children].filter((c) => sameKind(c, el)).length > 1
}
function repeatingUnit(el) {
  if (repeats(el)) return el
  const p = el.parentElement
  if (p && CHIP_TAGS.has(p.tagName) && repeats(p)) return p
  return el
}
// A stable leading part of a link that identifies its CATEGORY, so links that are otherwise
// identical (Author / Magazine / Parody, all `<a class="has-text-primary">`) can be told
// apart by where they point:  /mangaka/azuse → "/mangaka/",  ?q=artist:… → "?q=artist:"
function hrefPrefix(el) {
  const raw = (el.getAttribute && el.getAttribute('href')) || ''
  let m = raw.match(/^(\/[^/?#]+\/)/)
  if (m) return m[1]
  m = raw.match(/^([^?#]*\?[^=&]*=[A-Za-z]+:)/)
  if (m) return m[1]
  m = raw.match(/^([^?#]*\?[^=&]*=)/)
  return m ? m[1] : ''
}

// ---- DOM chain for the inspector (the host builds the selector from this) ----
function nthOfType(el) {
  const p = el.parentElement
  if (!p) return 1
  return [...p.children].filter((c) => c.tagName === el.tagName).indexOf(el) + 1
}
function interestingAttrs(el) {
  const out = []
  for (const a of el.attributes || []) {
    const n = a.name
    if (n === 'class' || n === 'style' || n === 'id') continue
    const keep = n === 'href' || n === 'src' || n === 'rel' || n === 'itemprop' ||
      n === 'alt' || n === 'title' || n === 'type' || n.startsWith('data-')
    if (keep && a.value && a.value.length < 200) {
      const url = n === 'href' || n === 'src'
      out.push({ n, v: a.value, url, prefix: url ? hrefPrefix(el) : '' })
    }
    if (out.length >= 6) break
  }
  return out
}
// Ancestor chain (leaf → up), each node fully described so the host can compose a selector
// from exactly the parts the user toggles. Dynamic/state classes are flagged, not dropped.
function chainOf(el) {
  const chain = []
  let cur = el
  while (cur && cur.nodeType === 1 && cur.tagName.toLowerCase() !== 'html' && chain.length < 8) {
    chain.push({
      tag: cur.tagName.toLowerCase(),
      id: cur.id || '',
      // never leak our own highlight marker into the inspector
      classes: [...cur.classList].filter((c) => c !== '__lb_hit').map((c) => ({ n: c, dyn: !usefulClass(c) })),
      attrs: interestingAttrs(cur),
      nth: nthOfType(cur),
      label: leafSeg(cur),
    })
    cur = cur.parentElement
  }
  return chain
}
function defaultTarget(el) { return repeatingUnit(el) === el ? 0 : 1 }
function textOf(el) { return (el.textContent || '').replace(/\s+/g, ' ').trim() }
// The row's LEADING text node ("Artists: <chips…>") — many sites label rows with
// bare text, not a label element.
function leadingText(el) {
  for (const n of el.childNodes) {
    if (n.nodeType === 3) {
      const t = (n.textContent || '').replace(/\s+/g, ' ').trim()
      if (t) return t
    } else if (n.nodeType === 1 && textOf(n)) {
      break // first content is an element → the row has no leading text label
    }
  }
  return ''
}
// A row label is a SHORT word/phrase ("Автор", "Artists"), never a title: cap
// the length, reject digits, brackets and long phrases — otherwise a page
// heading sneaks in as a "label" and the anchor grabs the whole info block.
function labelish(t) {
  return !!t && t.length <= 24 && !/\d/.test(t) && !/[[\]()（）【】|·—]/.test(t)
    && t.split(' ').length <= 3
}
// The row label that NAMES the picked value: the immediate preceding sibling —
// or the row's leading text node — at this level, the parent, or one above.
// A tight walk on purpose: key-value rows are compact; anything further up is
// page furniture, not a label (state-model §6: the text-anchor candidate).
// A candidate is offered ONLY when the runtime label lookup actually resolves
// back to the picked element — a label that can't be re-found (icon-wrapped
// text, page furniture) would dead-end the inspector on a zero-match preview.
function anchorWorks(label, el) {
  return anchorNodes(label).some((n) => n === el || n.contains(el) || el.contains(n))
}
function anchorLabel(el) {
  let cur = el
  for (let depth = 0; cur && depth < 3; depth++) {
    const sib = cur.previousElementSibling
    if (sib) {
      const t = textOf(sib).replace(/[:：]\s*$/, '')
      if (labelish(t) && t !== textOf(el) && anchorWorks(t, el)) return t
    }
    const p = cur.parentElement
    if (p) {
      const lead = leadingText(p).replace(/[:：]\s*$/, '')
      if (labelish(lead) && anchorWorks(lead, el)) return lead
    }
    cur = p
  }
  return ''
}
// A generated structural fallback for the recipe: the leaf scoped under its
// most DISCRIMINATING ancestor — a link with a category href prefix first
// (`a[href^="/artist/"] span.name`; on chip sites classes are identical across
// rows and only the href tells them apart), else the nearest classed ancestor.
function structuralPath(chain, target) {
  const node = chain[target]
  if (!node) return ''
  for (let i = target + 1; i < chain.length; i++) {
    const seg = chain[i]
    const pref = (seg.attrs || []).find((a) => a.url && a.prefix)
    if (pref) return `${seg.tag}[${pref.n}^="${String(pref.prefix).replace(/"/g, '\\"')}"] ${node.label}`
  }
  for (let i = target + 1; i < chain.length; i++) {
    const seg = chain[i]
    if (seg.classes.some((c) => !c.dyn)) return `${seg.label} ${node.label}`
  }
  return node.label
}

// ---- live highlight of what a selector matches ----
let hlStyle = null
function ensureHl() {
  if (hlStyle) return
  hlStyle = document.createElement('style')
  hlStyle.textContent = '.__lb_hit{outline:2px solid #7089e6 !important;outline-offset:2px;background:rgba(112,137,230,.16) !important}'
  document.documentElement.appendChild(hlStyle)
}
function clearHighlight() { for (const e of document.querySelectorAll('.__lb_hit')) e.classList.remove('__lb_hit') }
function applyHighlight(els) { ensureHl(); clearHighlight(); for (const e of els) e.classList.add('__lb_hit') }

function ensureOverlay() {
  if (overlay) return overlay
  overlay = document.createElement('div')
  overlay.style.cssText =
    'position:fixed;z-index:2147483647;pointer-events:none;box-sizing:border-box;' +
    'border:2px solid #7089e6;background:rgba(112,137,230,.14);border-radius:3px;display:none'
  document.documentElement.appendChild(overlay)
  return overlay
}
function moveOverlay(el) {
  const r = el.getBoundingClientRect()
  const ov = ensureOverlay()
  ov.style.display = 'block'
  ov.style.left = `${r.left}px`
  ov.style.top = `${r.top}px`
  ov.style.width = `${r.width}px`
  ov.style.height = `${r.height}px`
}
function hideOverlay() { if (overlay) overlay.style.display = 'none' }

// Sites often float an EMPTY overlay (e.g. <div class="filter_overlay">) above
// the very image it dims — a pick must land on what the user SEES, so a click
// on a contentless element digs through the point stack to the first element
// that actually shows something (an image, a background image, or text).
function hasVisual(el) {
  if (!el || el === overlay || el.nodeType !== 1) return false
  const tag = el.tagName
  if (tag === 'IMG' || tag === 'PICTURE' || tag === 'VIDEO' || tag === 'CANVAS' || /svg/i.test(tag)) return true
  if ((el.textContent || '').trim()) return true
  try {
    const bg = getComputedStyle(el).backgroundImage
    if (bg && bg !== 'none') return true
  } catch { /* detached */ }
  return false
}
function resolveTarget(e) {
  const t = e.target
  if (hasVisual(t)) return t
  const stack = document.elementsFromPoint(e.clientX, e.clientY) || []
  for (const el of stack) {
    if (el === t || el === overlay || el === document.documentElement || el === document.body) continue
    if (hasVisual(el)) return el
  }
  return t
}

function onMove(e) {
  if (!picking || e.target === overlay) return
  moveOverlay(resolveTarget(e))
}

// ---- values ----
function absUrl(u) { try { return new URL(u, location.href).href } catch { return u || '' } }
// Obvious placeholders a lazy-loader shows before the real image arrives.
const _PLACEHOLDER = /^data:|(?:blank|placeholder|loading|spacer|lazy|1x1|transparent|default|no[-_]?(?:cover|image))\b/i
function largestSrcset(val) {
  if (!val) return ''
  let best = '', bestW = -1
  for (const part of val.split(',')) {
    const [url, d] = part.trim().split(/\s+/)
    const w = d && d.endsWith('w') ? parseInt(d, 10) : d && d.endsWith('x') ? parseFloat(d) * 1000 : 0
    if (url && w >= bestW) { bestW = w; best = url }
  }
  return best
}
// The real image behind an <img>: a loaded, non-placeholder source, then srcset (largest),
// then common data-* lazy attrs — so a not-yet-loaded cover isn't grabbed as a black blank.
function bestImageSrc(img) {
  const cands = [
    img.currentSrc, largestSrcset(img.getAttribute('srcset')),
    img.getAttribute('data-src'), img.getAttribute('data-original'), img.getAttribute('data-lazy-src'),
    largestSrcset(img.getAttribute('data-srcset')), img.getAttribute('src'),
  ]
  for (const u of cands) if (u && !_PLACEHOLDER.test(u)) return absUrl(u)
  return absUrl(img.currentSrc || img.src || img.getAttribute('src') || '')
}
function nodeValue(n, attr) {
  if (attr) {
    if ((attr === 'src' || attr === 'currentSrc') && n.tagName && n.tagName.toLowerCase() === 'img') return bestImageSrc(n)
    const v = n.getAttribute && n.getAttribute(attr)
    return v ? ((attr === 'href' || attr === 'src') ? absUrl(v) : v) : ''
  }
  if (n.tagName && n.tagName.toLowerCase() === 'img') return bestImageSrc(n)
  return (n.textContent || '').replace(/\s+/g, ' ').trim()
}
// A small preview snapshot of an already-loaded image, straight from the page bitmap.
// Cross-origin images taint the canvas → return '' and the host falls back to the URL.
function imgPreview(el) {
  try {
    const w = el.naturalWidth || el.width, h = el.naturalHeight || el.height
    if (!w || !h) return ''
    const scale = Math.min(1, 180 / w)
    const c = document.createElement('canvas')
    c.width = Math.round(w * scale)
    c.height = Math.round(h * scale)
    c.getContext('2d').drawImage(el, 0, 0, c.width, c.height)
    return c.toDataURL('image/jpeg', 0.72)
  } catch { return '' }
}

// ---- candidate resolution (recipe v2: ordered fallbacks against the rendered DOM) ----
// Resolve an anchor candidate: find the element whose OWN text is the label,
// then read the value from its following sibling(s) (or the parent's neighbor
// when the label is wrapped). Position-independent by construction — reordered
// or missing info rows on another page cannot shift it onto the wrong value.
// The chip-like value nodes inside a holder: its texty children individually
// (so "Художники: A, B" and tag rows yield each chip), else the holder itself.
function holderValueNodes(holders) {
  const nodes = []
  for (const h of holders) {
    const kids = [...h.children].filter((k) => textOf(k))
    if (kids.length > 1) nodes.push(...kids)
    else if (textOf(h)) nodes.push(h)
  }
  return nodes
}
// The value NODES named by a row label. Two row shapes are recognized:
//  (a) a dedicated label ELEMENT → values live in its following sibling(s);
//  (b) a row with a leading TEXT label ("Artists: <chips…>") → values are the
//      row's element children after that text.
function anchorNodes(label) {
  const want = String(label || '').replace(/[:：]\s*$/, '').trim().toLowerCase()
  if (!want) return []
  for (const el of document.querySelectorAll('body *')) {
    if (el.childElementCount <= 1 && textOf(el).replace(/[:：]\s*$/, '').toLowerCase() === want) {
      const holders = []
      for (let sib = el.nextElementSibling; sib; sib = sib.nextElementSibling) holders.push(sib)
      if (!holders.length && el.parentElement && el.parentElement.childElementCount === 1
          && el.parentElement.nextElementSibling) {
        holders.push(el.parentElement.nextElementSibling)
      }
      const nodes = holderValueNodes(holders)
      if (nodes.length) return nodes
    }
    if (leadingText(el).replace(/[:：]\s*$/, '').toLowerCase() === want) {
      const nodes = holderValueNodes([...el.children].filter((k) => textOf(k)))
      if (nodes.length) return nodes
    }
  }
  return []
}

// A meaningful metadata value contains at least one letter or digit — helper
// links a site renders next to chips ("+", "-", "×") are never values.
function meaningful(v) {
  return typeof v === 'string' && /[\p{L}\p{N}]/u.test(v)
}

function anchorValue(label, attr, mode) {
  const vals = anchorNodes(label).map((n) => nodeValue(n, attr)).filter(meaningful)
  if (!vals.length) return null
  return mode === 'list' ? vals : vals[0]
}

function metaValue(key) {
  if (key.startsWith('ld:')) {
    const want = key.slice(3)
    for (const s of document.querySelectorAll('script[type="application/ld+json"]')) {
      try {
        let data = JSON.parse(s.textContent)
        if (Array.isArray(data)) data = data[0]
        if (data && typeof data === 'object' && data[want] != null) {
          const v = data[want]
          return typeof v === 'string' ? v : (v && v.url) || ''
        }
      } catch { /* malformed ld+json */ }
    }
    return ''
  }
  const el = document.querySelector(`meta[property="${key}"], meta[name="${key}"]`)
  return (el && el.getAttribute('content')) || ''
}
// Try a field's candidates in order; report which one worked so the host can
// record it. A field with no live match resolves to empty — an expected state.
function resolveField(rule) {
  const mode = rule.mode === 'list' ? 'list' : 'single'
  for (let i = 0; i < (rule.candidates || []).length; i++) {
    const cand = rule.candidates[i]
    try {
      if (cand.kind === 'anchor') {
        const v = anchorValue(cand.selector, cand.attr, mode)
        if (v && (!Array.isArray(v) || v.length)) return { value: v, used: i }
        continue
      }
      if (cand.kind === 'meta') {
        const v = metaValue(cand.selector)
        if (v) return { value: mode === 'list' ? [v] : ((cand.attr === 'src' || cand.selector.endsWith('image')) ? absUrl(v) : v), used: i }
        continue
      }
      const els = [...document.querySelectorAll(cand.selector)]
      if (!els.length) continue
      if (mode === 'list') {
        const vals = els.map((e) => nodeValue(e, cand.attr)).filter(meaningful)
        if (vals.length) return { value: vals, used: i }
      } else {
        const el = els[rule.index || 0] || els[0]
        const v = nodeValue(el, cand.attr)
        // URLs (cover/href) pass as-is; text must be a meaningful value
        if (v && (cand.attr || meaningful(v))) return { value: v, used: i, el }
      }
    } catch { /* bad selector → next candidate */ }
  }
  return null
}

// Image bytes THROUGH the page context: same cookies, referer = this page. This
// is the mandatory path — hotlink-protected and gated images only work here.
const MAX_COVER = 8 * 1024 * 1024
const MAX_PAGE = 24 * 1024 * 1024 // a webtoon strip page can be big
async function fetchImageBytes(url, cap, timeoutMs = 30000) {
  const ctrl = typeof AbortController === 'function' ? new AbortController() : null
  const timer = ctrl ? setTimeout(() => ctrl.abort(), timeoutMs) : null
  try {
    const res = await fetch(url, { credentials: 'include', signal: ctrl ? ctrl.signal : undefined })
    if (!res.ok) return null
    const ct = (res.headers.get('content-type') || '').split(';')[0].trim().toLowerCase()
    if (!ct.startsWith('image/')) return null
    const buf = await res.arrayBuffer()
    if (!buf.byteLength || buf.byteLength > cap) return null
    let bin = ''
    const bytes = new Uint8Array(buf)
    for (let i = 0; i < bytes.length; i += 0x8000) {
      bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000))
    }
    return { data: btoa(bin), contentType: ct, sourceUrl: url }
  } catch { return null } finally { if (timer) clearTimeout(timer) }
}
const fetchCoverBytes = (url) => fetchImageBytes(url, MAX_COVER)

// ---- pick mode ----
let lastPicked = null // the exact element the user clicked — anchors the position control
function onClick(e) {
  if (!picking) return
  e.preventDefault()
  e.stopPropagation()
  picking = false
  hideOverlay()
  clearHighlight() // a lingering preview highlight must not leak into the chain
  const picked = resolveTarget(e) // dig through content-less overlays
  lastPicked = picked
  const chain = chainOf(picked)
  const target = defaultTarget(picked)
  ipcRenderer.sendToHost('inspect', {
    chain,
    target,
    structural: structuralPath(chain, target),
    anchor: anchorLabel(picked),
  })
}

ipcRenderer.on('set-picking', (_e, value) => { picking = !!value; if (!picking) hideOverlay() })

// Test a candidate against the LIVE page: highlight the matches and report the
// count + sample values (image → also a bitmap preview) so the inspector shows it
// live. The payload is either a CSS selector or {selector, anchor} — with an
// anchor the LABEL match is tested, exactly what auto-fill will run later (I4).
ipcRenderer.on('preview', (_e, req) => {
  const selector = typeof req === 'string' ? req : (req && req.selector) || ''
  const anchor = typeof req === 'object' && req ? req.anchor || '' : ''
  const kind = typeof req === 'object' && req ? req.kind || '' : ''
  let matched = []
  if (anchor) matched = anchorNodes(anchor)
  else if (kind === 'pages') {
    // preview EXACTLY what capture would take, junk already filtered out
    const keep = new Set(resolvePageImages(selector, req.filter))
    try {
      matched = [...document.querySelectorAll(selector)].filter((el) => {
        const img = el.tagName === 'IMG' ? el : el.querySelector('img')
        return keep.has(img ? bestImageSrc(img) : (nodeValue(el, 'src') || nodeValue(el, 'href')))
      })
    } catch { /* bad selector */ }
  } else { try { matched = selector ? [...document.querySelectorAll(selector)] : [] } catch { /* bad selector */ } }
  applyHighlight(matched)
  const values = matched.slice(0, 24).map((n) => nodeValue(n)).filter((v) => v !== '')
  const first = matched[0]
  const preview = first && first.tagName && first.tagName.toLowerCase() === 'img' ? imgPreview(first) : ''
  // where the CLICKED element sits among the matches (or inside one of them), so
  // the position control lands on what the user actually picked, never on match #1
  let pickedIndex = -1
  if (lastPicked) {
    pickedIndex = matched.indexOf(lastPicked)
    if (pickedIndex < 0) pickedIndex = matched.findIndex((m) => m.contains(lastPicked))
  }
  ipcRenderer.sendToHost('preview-result', { count: matched.length, values, preview, pickedIndex })
})
ipcRenderer.on('stop-inspect', () => clearHighlight())

// ---- the snapshot (one immutable read of the rendered page) ----
ipcRenderer.on('snapshot', async (_e, req) => {
  const fields = {}
  const used = {}
  let cover = null
  for (const key of Object.keys(req.fields || {})) {
    const hit = resolveField(req.fields[key])
    if (!hit) continue
    if (key === 'cover') {
      const url = Array.isArray(hit.value) ? hit.value[0] : hit.value
      if (url) {
        cover = await fetchCoverBytes(absUrl(url))
        if (!cover) fields.cover = absUrl(url) // URL-only fallback (server fetch at commit)
      }
      used[key] = hit.used
      continue
    }
    fields[key] = hit.value
    used[key] = hit.used
  }
  ipcRenderer.sendToHost('snapshot-result', {
    url: location.href, pageTitle: document.title, fields, used, cover,
  })
})

// ---- page capture (sources that serve pages, not archives) ----
// Two steps, driven by the host: SCAN reports the page images this reader view
// holds (in DOM order), FETCH pulls the bytes the host asks for — one message
// per image, so a 40-page chapter never crosses the bridge as one huge payload.
// A selector loose enough to catch every page also catches the reader's icons,
// avatars and ad pixels — they sit in the very same containers. So a match is a
// PAGE only if it is rendered, measurable, and page-sized: past an absolute
// floor, and at least half as wide as the widest match on this view (which
// adapts to any site without hardcoding its layout).
// The thresholds are the app's (Settings → Advanced) — the defaults here only
// cover a message that arrives without them.
const PAGE_FILTER = { minPx: 200, widthRatio: 0.5 }
function resolvePageImages(selector, filter) {
  const minPx = Number.isFinite(filter?.minPx) ? filter.minPx : PAGE_FILTER.minPx
  const ratio = Number.isFinite(filter?.widthRatio) ? filter.widthRatio : PAGE_FILTER.widthRatio
  let els = []
  try { els = [...document.querySelectorAll(selector || '')] } catch { return [] }
  const cands = []
  for (const el of els) {
    // the pick may have landed on the image OR on its wrapper
    const img = el.tagName === 'IMG' ? el : el.querySelector('img')
    const node = img || el
    const url = img ? bestImageSrc(img) : (nodeValue(el, 'src') || nodeValue(el, 'href'))
    if (!/^(https?:|blob:|data:)/i.test(url || '')) continue
    if (node.getClientRects && !node.getClientRects().length) continue // not rendered
    const w = node.naturalWidth || node.offsetWidth || 0
    const h = node.naturalHeight || node.offsetHeight || 0
    if (!w && !h) continue // still loading — the next scan will see its real size
    if (w < minPx || h < minPx) continue
    cands.push({ url, w })
  }
  // reduce, not Math.max(...spread): a very loose selector can match thousands
  // of elements, and spreading them as arguments throws
  const widest = cands.reduce((m, c) => (c.w > m ? c.w : m), 0)
  const kept = cands.filter((c) => c.w >= widest * ratio)
  return [...new Set(kept.map((c) => c.url))] // the same image twice is ONE page
}

// A taught selector can still carry a class the site flips per page. When it
// yields nothing, retry without the leaf's class conditions before giving up —
// the size filter is what keeps a looser match honest.
function relaxSelector(selector) {
  const parts = String(selector || '').trim().split(/\s+/)
  if (!parts.length) return ''
  const leaf = parts[parts.length - 1]
  const bare = leaf.replace(/\.[^.#[\s]+/g, '')
  if (!bare || bare === leaf) return ''
  return [...parts.slice(0, -1), bare].join(' ')
}

// A page whose images have not decoded yet has nothing to report: they carry no
// size, and the size filter is what tells a page from an icon. A reader flipping
// fast moves on long before that settles, which is how pages went missing.
//
// So a scan does not answer once. It REPORTS EVERY TIME the set changes — the
// first image as soon as it has a size, then the rest — until the set holds
// still or the deadline passes. The host queues whatever arrives, so a page that
// reported one image before the flip still contributes it.
const SCAN_SETTLE_MS = 6000
const SCAN_POLL_MS = 150
let scanGen = 0

ipcRenderer.on('scan-pages', async (_e, req) => {
  const mine = ++scanGen
  const started = Date.now()
  let sent = null // never compared equal on the first pass: an empty page reports too
  let stable = 0
  for (;;) {
    let relaxed = ''
    let urls = resolvePageImages(req.selector, req.filter)
    if (!urls.length) {
      const bare = relaxSelector(req.selector)
      if (bare) {
        const alt = resolvePageImages(bare, req.filter)
        if (alt.length) { urls = alt; relaxed = bare }
      }
    }
    const key = urls.join(',')
    if (key !== sent) {
      sent = key
      stable = 0
      ipcRenderer.sendToHost('pages-scan', {
        url: location.href, title: document.title, urls,
        relaxed, // tell the host which selector actually worked
      })
    } else if (urls.length) {
      stable++
    }
    if (stable >= 2 || Date.now() - started > SCAN_SETTLE_MS) return
    await new Promise((r) => setTimeout(r, SCAN_POLL_MS))
    if (mine !== scanGen) return // a newer scan took over this document
  }
})

// ONE fetch loop at a time: a second request while the first is streaming would
// interleave `page-bytes` messages into the host's new buffer and resolve the
// wrong round.
let fetchGen = 0
ipcRenderer.on('fetch-pages', async (_e, req) => {
  const mine = ++fetchGen
  const urls = (req.urls || []).slice(0, 400)
  for (const url of urls) {
    if (mine !== fetchGen) return // superseded — stop pushing into a stale round
    const got = await fetchImageBytes(url, MAX_PAGE)
    if (mine !== fetchGen) return
    ipcRenderer.sendToHost('page-bytes', got ? { url, data: got.data, contentType: got.contentType } : { url, failed: true })
  }
  if (mine === fetchGen) ipcRenderer.sendToHost('pages-fetched', {})
})

// The shell's popup blocker lets a page open a tab or a window only off a fresh
// gesture of the user's: every trusted one, in whichever frame, is reported.
function onGesture(e) { if (e.isTrusted) ipcRenderer.send('lb-gesture') }
window.addEventListener('pointerdown', onGesture, true)
window.addEventListener('keydown', onGesture, true)
// A press in the page is a click outside whatever the window has open over it
// (a toolbar menu): the window's own document never sees a press that lands here.
window.addEventListener('pointerdown', (e) => { if (e.isTrusted) ipcRenderer.sendToHost('page-press') }, true)
// a new tab: "Open link in new tab" from the context menu, or the page's own
// (target=_blank, window.open) the popup blocker let through
ipcRenderer.on('open-url-as-tab', (_e, req) => ipcRenderer.sendToHost('open-tab', req))

// Ctrl+click and middle-click on a link open a BACKGROUND tab. The native path
// (window.open / target=_blank) is already routed, but a plain link is a plain
// navigation to Chromium — and a site that handles its own clicks never lets it
// become one at all. Taken here so the gesture means the same thing everywhere.
function linkHref(node) {
  const a = node && node.closest ? node.closest('a[href]') : null
  const href = a && a.href
  return href && /^https?:/i.test(href) ? href : ''
}
function onLinkOpen(e) {
  if (picking) return // a pick is aimed at the element, not at where it leads
  const wants = e.type === 'auxclick' ? e.button === 1 : (e.ctrlKey || e.metaKey)
  if (!wants) return
  const href = linkHref(e.target)
  if (!href) return
  e.preventDefault()
  e.stopPropagation()
  ipcRenderer.send('link-tab', href) // through the shell, which notes the page it was on
}
document.addEventListener('click', onLinkOpen, true)
document.addEventListener('auxclick', onLinkOpen, true)

document.addEventListener('mousemove', onMove, true)
document.addEventListener('click', onClick, true)
window.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && picking) { picking = false; hideOverlay(); ipcRenderer.sendToHost('cancel') }
}, true)
// Standard-browser mouse buttons: X1 (3) = back, X2 (4) = forward. Suppress the native
// action on press, act on release, so history navigation happens exactly once.
window.addEventListener('mousedown', (e) => {
  if (e.button === 3 || e.button === 4) { e.preventDefault(); e.stopPropagation() }
}, true)
window.addEventListener('mouseup', (e) => {
  if (e.button === 3) { e.preventDefault(); ipcRenderer.sendToHost('history', 'back') }
  else if (e.button === 4) { e.preventDefault(); ipcRenderer.sendToHost('history', 'forward') }
}, true)

// ---- a tab opened behind another: its media waits until it is first shown ----
// Chrome holds back the media of a tab never shown; Electron's pages do not, so
// a video opened in a background tab (a middle click) played unseen. Here, in
// every frame: what starts playing while the tab was never shown is paused and
// started again as it first shows. A tab once seen holds nothing back, whatever
// its document — the shell knows which tabs were (tabs-seen.js), asked once
// here, and only if something plays before this page was ever visible. What
// the page pauses itself is not started again; a page that starts the same
// media again and again is let be, after a few.
{
  let seen = document.visibilityState === 'visible'
  let asked = false
  const seenNow = () => {
    if (!seen && !asked) {
      asked = true
      seen = ipcRenderer.sendSync('lb-tab-seen') === true
    }
    return seen
  }
  const held = new Set()
  const ours = new WeakSet() // paused by this, not by the page
  const tries = new WeakMap()
  window.addEventListener('play', (e) => {
    const media = e.target
    if (!(media instanceof HTMLMediaElement) || seenNow()) return
    const n = (tries.get(media) || 0) + 1
    tries.set(media, n)
    if (n > 5) return
    held.add(media)
    ours.add(media)
    media.pause()
  }, true)
  window.addEventListener('pause', (e) => {
    const media = e.target
    if (!(media instanceof HTMLMediaElement)) return
    if (ours.has(media)) ours.delete(media)
    else held.delete(media)
  }, true)
  document.addEventListener('visibilitychange', () => {
    if (seen || document.visibilityState !== 'visible') return
    seen = true
    for (const media of held) if (media.isConnected) media.play().catch(() => {})
    held.clear()
  })
}

// ---- the password manager (design/password-manager.md) ----
// The top frame only: its sign-in form is what the key in the toolbar tells
// of, and the one place a login is filled — never a frame inside the page.
if (window === window.top) {
  // a field the page shows: drawn, with room to type in — one kept out of sight
  // (hidden, transparent, a pixel) is none
  const shown = (el) => {
    if (el.disabled) return false
    const r = el.getBoundingClientRect()
    return r.width > 4 && r.height > 4 && el.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true })
  }
  const passwordFields = () => [...document.querySelectorAll('input[type="password"]')].filter(shown)
  // the name a form asks with the password: the one it says is the username,
  // else the last text field before the password
  function usernameFor(pw) {
    const scope = pw.form || document
    const named = [...scope.querySelectorAll('input[autocomplete~="username"]')].find(shown)
    if (named) return named
    const before = [...scope.querySelectorAll('input')].filter((el) => shown(el)
      && /^(|text|email|tel)$/.test(el.type) && (pw.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_PRECEDING))
    return before[before.length - 1] || null
  }
  // A sign-in in steps asks for the username alone first, in the field it says
  // is the username — the password comes on a step of its own.
  const identifierField = () => [...document.querySelectorAll('input[autocomplete~="username"]')]
    .find((el) => shown(el) && /^(|text|email|tel)$/.test(el.type)) || null
  // set as typing would: the page's own listeners see an input and a change
  function type(el, value) {
    el.focus()
    el.value = value
    el.dispatchEvent(new Event('input', { bubbles: true }))
    el.dispatchEvent(new Event('change', { bubbles: true }))
  }

  // what the key tells of: the password fields here — or, on a sign-in's
  // username step, that one field
  let told = -1
  let hadPassword = false
  const tell = () => {
    const passwords = passwordFields().length
    // a password field come into sight: the shell may hold the password of a
    // Fill on the username step before it
    if (passwords && !hadPassword) ipcRenderer.send('lb-pw-step')
    hadPassword = passwords > 0
    const n = passwords || (identifierField() ? 1 : 0)
    if (n !== told) {
      told = n
      ipcRenderer.sendToHost('pw-form', { fields: n })
    }
  }
  let pending = 0
  const soon = () => { if (!pending) pending = setTimeout(() => { pending = 0; tell() }, 300) }
  const watch = () => {
    tell()
    new MutationObserver(() => { soon(); follow() }).observe(document.documentElement, { subtree: true, childList: true,
      attributes: true, attributeFilter: ['type', 'style', 'class', 'hidden', 'disabled'] })
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', watch, { once: true })
  else watch()

  // A sign-in sent: its username and password go to the shell — never to the
  // window — which offers to save them. Only one the owner sent: a trusted
  // event while the page holds a fresh gesture of theirs, so a page cannot
  // raise the offer by itself. A form is taken as it is submitted right after
  // the owner clicked in it or pressed Enter in it (a page's own script may
  // submit it too, on any click of theirs anywhere — that is not it), or as
  // Enter is pressed in it; a page that signs in with fetch and no form, as its
  // submit button is clicked. A new password is the one the form says is new,
  // else the last one (a change form's confirmation).
  let sentWhat = ''
  let sentAt = 0
  // the username a sign-in in steps was given on its first step, kept in this
  // page's memory for the password's step: ten minutes at most
  let stepUser = ''
  let stepUserAt = 0
  function rememberUser(e) {
    const el = identifierField()
    if (e.isTrusted && el?.value && !passwordFields().length) {
      stepUser = el.value.slice(0, 256)
      stepUserAt = Date.now()
    }
  }
  function signedIn(e, form) {
    rememberUser(e)
    if (!e.isTrusted || !navigator.userActivation?.isActive) return
    const filled = passwordFields().filter((el) => el.value && (!form || el.form === form))
    if (!filled.length) return
    const password = (filled.find((el) => /new-password/.test(el.autocomplete)) || filled[filled.length - 1]).value
    const steps = Date.now() - stepUserAt < 10 * 60 * 1000 ? stepUser : ''
    const username = (usernameFor(filled[0])?.value || steps).slice(0, 256)
    if (password.length > 1024) return
    const what = JSON.stringify([username, password])
    if (what === sentWhat && Date.now() - sentAt < 3000) return // one sign-in, seen twice
    sentWhat = what
    sentAt = Date.now()
    ipcRenderer.send('lb-pw-submitted', { username, password })
  }
  let press = { el: null, at: 0 } // the owner's last click, or Enter
  const pressed = (e) => { if (e.isTrusted) press = { el: e.target, at: Date.now() } }
  document.addEventListener('click', pressed, true)
  document.addEventListener('keydown', (e) => { if (e.key === 'Enter') pressed(e) }, true)
  document.addEventListener('submit', (e) => {
    const form = e.target instanceof HTMLFormElement ? e.target : null
    const el = press.el
    if (form && el instanceof Node && Date.now() - press.at < 1000 && (form.contains(el) || e.submitter?.contains(el))) {
      signedIn(e, form)
    }
  }, true)
  document.addEventListener('keydown', (e) => {
    const el = e.target
    if (e.key !== 'Enter' || !(el instanceof HTMLInputElement)) return
    if (el.type === 'password' || el.form?.querySelector('input[type="password"]')) signedIn(e, el.form)
    else rememberUser(e)
  }, true)
  document.addEventListener('click', (e) => {
    const b = e.target instanceof Element ? e.target.closest('button, input[type="submit"]') : null
    if (b && !b.form && b.type === 'submit') signedIn(e, null)
    else if (b) rememberUser(e)
  }, true)

  // the shell sends a login only of this page's site, addressed to the page's
  // origin as the shell saw it; that is checked again here, as it arrives — a
  // page that went elsewhere meanwhile gets nothing. A Fill brings the username;
  // the password comes only once asked for — at once, with a password field
  // here, or on a sign-in's password step, as its field shows (no other click).
  ipcRenderer.on('lb-pw-fill', (_e, msg) => {
    if (!msg || location.origin !== msg.origin) return
    const focused = document.activeElement
    const pw = focused instanceof HTMLInputElement && focused.type === 'password' && shown(focused)
      ? focused : passwordFields()[0]
    const user = pw ? usernameFor(pw) : identifierField()
    if (user && msg.username && user.value !== msg.username) type(user, msg.username)
    if (!pw) {
      if (msg.username) {
        stepUser = msg.username.slice(0, 256)
        stepUserAt = Date.now()
      }
    } else if (typeof msg.password === 'string') type(pw, msg.password)
    else ipcRenderer.send('lb-pw-step')
  })

  // The sign-in field the owner clicked, or tabbed into, is told to the window —
  // where it is, in the window's pixels — which draws the site's logins under
  // it, over the page (`fresh`: the owner's own act, the one thing that opens
  // the list). It is told again wherever it moves — a scroll, a resize, the
  // page laying itself out anew — and gone as it leaves sight, the focus moves
  // elsewhere in the page, it is typed in, Esc is pressed, or the page leaves.
  // Focus that leaves the page altogether goes to the list itself (a press on
  // it), and the window says when that goes. A field the page focuses by
  // itself, or one clicked while an element is being picked, tells nothing.
  const signInField = (el) => el instanceof HTMLInputElement && shown(el) && (el.type === 'password'
    || el === identifierField()
    || (/^(|text|email|tel)$/.test(el.type) && passwordFields().some((pw) => usernameFor(pw) === el)))
  let field = null
  let fields = 0 // each field told of anew
  const where = (el, fresh) => {
    const r = el.getBoundingClientRect()
    const z = webFrame.getZoomFactor()
    return { n: fields, fresh, x: r.left * z, y: r.top * z, w: r.width * z, h: r.height * z }
  }
  const inSight = (el) => {
    const r = el.getBoundingClientRect()
    return r.bottom > 0 && r.right > 0 && r.top < innerHeight && r.left < innerWidth
  }
  const sized = new ResizeObserver(() => follow())
  function offer(el) {
    if (picking || !inSight(el)) return
    field = el
    fields++
    sized.disconnect()
    sized.observe(el)
    sized.observe(document.documentElement)
    ipcRenderer.sendToHost('pw-field', where(el, true))
  }
  function withdraw() {
    if (!field) return
    field = null
    sized.disconnect()
    ipcRenderer.sendToHost('pw-field', null)
  }
  let tabbed = 0
  document.addEventListener('click', (e) => { if (e.isTrusted && signInField(e.target)) offer(e.target) }, true)
  document.addEventListener('keydown', (e) => {
    if (!e.isTrusted) return
    if (e.key === 'Tab') tabbed = Date.now()
    else if (e.key === 'Escape') withdraw()
  }, true)
  document.addEventListener('focusin', (e) => {
    if (Date.now() - tabbed < 300 && signInField(e.target)) offer(e.target)
  }, true)
  document.addEventListener('focusout', (e) => {
    const left = e.target // a Tab on to the next field offers that one meanwhile: it stays
    if (left === field) setTimeout(() => { if (field === left && document.hasFocus()) withdraw() }, 0)
  }, true)
  document.addEventListener('mousedown', (e) => { if (field && e.target !== field) withdraw() }, true)
  document.addEventListener('input', (e) => { if (e.isTrusted && e.target === field) withdraw() }, true)
  let moving = 0
  const follow = () => {
    if (!field || moving) return
    moving = requestAnimationFrame(() => {
      moving = 0
      if (!field) return
      if (!field.isConnected || !shown(field) || !inSight(field)) withdraw()
      else ipcRenderer.sendToHost('pw-field', where(field, false))
    })
  }
  window.addEventListener('scroll', follow, true)
  window.addEventListener('resize', follow)
  window.addEventListener('pagehide', withdraw)
}

// ---- a reader's pages at the window's height (design/fit-pages.md) ----
// The owner's Manga Fit Height, brought in: page images picked once on a site
// are drawn a window high under the site's own bar, the scroll stops at each,
// the reader's keys go a page, and the rest of the page can be dimmed. The
// window keeps a site's settings and sends them (`fit-apply`, again after an
// in-page navigation); nothing here knows any site. The top frame only.
if (window === window.top) {
  const FIT = 'data-lb-fit'
  const NOW = 'data-lb-fit-now'
  const WAS = 'data-lb-fit-was'         // what an image or a frame had before, to give back
  const SCROLLER = 'data-lb-fit-scroller'
  const TOUCHED = 'data-lb-fit-touched'
  const STYLE_ID = 'lb-fit-style'
  const WATCH = { childList: true, subtree: true, attributes: true, attributeFilter: ['style', 'class', 'width', 'height', 'src'] }
  let cfg = null
  let observer = null
  let lastSent = null
  let arrived = false // this document has had its settings once: later ones change how, not where
  let first = null    // the first page as it was: another one, or another picture in it, is a page turned
  let firstSrc = ''

  // a frame around the pages, picked, stands for the images in it
  function normalized(sel) {
    try {
      const els = [...document.querySelectorAll(sel)]
      if (els.length && els.every((e) => e.tagName !== 'IMG') && document.querySelector(`${sel} img`)) return `${sel} img`
    } catch { /* not a selector */ }
    return sel
  }
  function matched() {
    try { return [...document.querySelectorAll(normalized(cfg.selector))].filter((e) => e.tagName === 'IMG') } catch { return [] }
  }
  // A page that has not come yet: a reader loading its pages as they come into
  // view shows a stand-in until then — no picture, or a small one while the real
  // address waits in a data-* attribute. It is a page already, so it takes a
  // page's size and place now: let go of while it waited, it was drawn at the
  // stand-in's size, grew as it arrived and moved the page being read — and the
  // reader's keys, finding no page after this one, left the turn to the site.
  const ADDRESS = /^(https?:)?\/\/|^\/|\.(jpe?g|png|webp|gif|avif|bmp)\b/i
  function standIn(img) {
    const src = (img.getAttribute('src') || '').trim()
    if (!src) return true
    return [...img.attributes].some((a) => a.name.startsWith('data-') && !a.name.startsWith('data-lb-')
      && a.value.trim() !== src && ADDRESS.test(a.value.trim()))
  }
  // logos, avatars and banners are narrower than a page
  function targets() {
    return matched().filter((img) => {
      const w = img.naturalWidth || Math.round(img.getBoundingClientRect().width)
      return !w || w >= cfg.minWidth || standIn(img)
    })
  }
  const fitted = () => [...document.querySelectorAll(`img[${FIT}="1"]`)]

  // a reader often scrolls a box of its own rather than the page
  function scrollerOf(el) {
    for (let p = el?.parentElement; p && p !== document.body && p !== document.documentElement; p = p.parentElement) {
      const oy = getComputedStyle(p).overflowY
      if ((oy === 'auto' || oy === 'scroll') && p.scrollHeight > p.clientHeight + 4) return p
    }
    return document.scrollingElement || document.documentElement
  }
  function markScroller(img) {
    document.querySelectorAll(`[${SCROLLER}]`).forEach((e) => e.removeAttribute(SCROLLER))
    const s = scrollerOf(img)
    if (s && s !== document.scrollingElement && s !== document.documentElement) s.setAttribute(SCROLLER, '1')
  }

  function css() {
    const o = cfg.offset
    // the bar is left out of where a page stops by the scroller's padding alone: a
    // margin on the page as well counted it twice, and a page snapped back above it
    const snap = cfg.focus ? `scroll-snap-type: y proximity !important; scroll-padding-top: ${o}px !important;` : ''
    // the dimming is a shadow around the page in front: an overlay breaks on the
    // page's stacking — and a shadow on every page laid each one over the one before
    return `${cfg.focus ? `html, [${SCROLLER}="1"] { ${snap} }` : ''}
img[${FIT}="1"] {
  box-sizing: border-box !important; padding: 0 !important; border: 0 !important;
  height: calc(100vh - ${o}px) !important; height: calc(100dvh - ${o}px) !important;
  max-height: calc(100vh - ${o}px) !important; max-height: calc(100dvh - ${o}px) !important; min-height: 0 !important;
  width: auto !important; max-width: none !important; min-width: 0 !important; object-fit: contain !important;
  display: block !important; margin-left: auto !important; margin-right: auto !important; zoom: 1 !important; transform: none !important;
  ${cfg.focus ? 'scroll-snap-align: center !important; scroll-snap-stop: always !important;' : ''}
}
${cfg.dim ? `img[${FIT}="1"][${NOW}="1"] { position: relative !important; z-index: 999999 !important; clip-path: none !important;
  box-shadow: 0 0 0 100vmax rgba(0, 0, 0, ${Math.min(100, Math.max(0, cfg.dimLevel)) / 100}) !important; }` : ''}
${cfg.dim && cfg.dimInactive ? `img[${FIT}="1"]:not([${NOW}="1"]) { opacity: .2 !important; transition: opacity .15s linear !important; }` : ''}`
  }
  function ensureStyle() {
    let style = document.getElementById(STYLE_ID)
    if (!style) {
      style = document.createElement('style')
      style.id = STYLE_ID
      ;(document.head || document.documentElement).appendChild(style)
    }
    const text = css()
    if (style.textContent !== text) style.textContent = text
  }
  // what picking and its answer put over the page, whether pages fit or not yet
  function ensureUi() {
    if (document.getElementById('lb-fit-ui')) return
    const style = document.createElement('style')
    style.id = 'lb-fit-ui'
    style.textContent = `#lb-fit-hint, #lb-fit-toast { position: fixed; left: 50%; transform: translateX(-50%); z-index: 2147483647;
  background: #111; color: #fff; font: 14px/1.4 system-ui, sans-serif; padding: 10px 16px; border-radius: 8px;
  box-shadow: 0 4px 16px rgba(0, 0, 0, .35); pointer-events: none; max-width: 80vw; text-align: center; }
#lb-fit-hint { top: 16px; } #lb-fit-toast { bottom: 24px; }
#lb-fit-overlay { position: fixed; inset: 0; z-index: 2147483646; cursor: crosshair; background: transparent; }
#lb-fit-mark { position: fixed; z-index: 2147483645; pointer-events: none; border: 2px solid #6c7ff0;
  background: rgba(108, 127, 240, .12); box-sizing: border-box; }`
    ;(document.head || document.documentElement).appendChild(style)
  }

  // ---- what is changed on the page is noted first, so it can be given back ----
  const SIZES = ['height', 'width', 'max-width', 'max-height']
  const FRAME = ['overflow', 'max-width', 'max-height', 'height']
  function note(el, attrs, props) {
    if (el.hasAttribute(WAS)) return
    el.setAttribute(WAS, JSON.stringify({
      attrs: Object.fromEntries(attrs.map((a) => [a, el.getAttribute(a)])),
      style: Object.fromEntries(props.map((p) => [p, [el.style.getPropertyValue(p), el.style.getPropertyPriority(p)]])),
    }))
  }
  function giveBack(el) {
    const raw = el.getAttribute(WAS)
    el.removeAttribute(WAS)
    if (!raw) return
    try {
      const was = JSON.parse(raw)
      for (const [a, v] of Object.entries(was.attrs)) {
        if (v === null) el.removeAttribute(a)
        else el.setAttribute(a, v)
      }
      for (const [p, [v, prio]] of Object.entries(was.style)) {
        if (v) el.style.setProperty(p, v, prio)
        else el.style.removeProperty(p)
      }
    } catch { /* written by this, read by this: never otherwise */ }
  }
  function letGo(img) {
    img.removeAttribute(FIT)
    img.removeAttribute(NOW)
    giveBack(img)
  }
  function freeFrames() {
    document.querySelectorAll(`[${TOUCHED}]`).forEach((el) => { el.removeAttribute(TOUCHED); giveBack(el) })
  }
  function cleanup() {
    document.querySelectorAll(`img[${FIT}]`).forEach(letGo)
    document.querySelectorAll(`[${SCROLLER}]`).forEach((e) => e.removeAttribute(SCROLLER))
    freeFrames()
  }

  // the images that are pages, marked; the frames around them let go of their sizes
  function fixup() {
    if (!cfg) return
    observer?.disconnect()
    const set = new Set(targets())
    document.querySelectorAll(`img[${FIT}]`).forEach((img) => { if (!set.has(img)) letGo(img) })
    for (const img of set) {
      if (!img.hasAttribute(FIT)) {
        note(img, ['width', 'height'], SIZES)
        img.setAttribute(FIT, '1')
      }
      for (const p of SIZES) img.style.removeProperty(p)
      img.removeAttribute('width')
      img.removeAttribute('height')
      if (!img.complete && !img.dataset.lbFitWaits) {
        img.dataset.lbFitWaits = '1'
        img.addEventListener('load', () => { delete img.dataset.lbFitWaits; fixup() }, { once: true })
      }
      if (!cfg.unclamp) continue
      let p = img.parentElement
      for (let depth = 0; p && depth < 8 && p !== document.body && p !== document.documentElement; depth++, p = p.parentElement) {
        const cs = getComputedStyle(p)
        // the box the reader scrolls is left alone, or its scrolling breaks
        const scrolls = (cs.overflowY === 'auto' || cs.overflowY === 'scroll') && p.scrollHeight > p.clientHeight + 4
        if (!p.hasAttribute(TOUCHED)) { note(p, [], FRAME); p.setAttribute(TOUCHED, '1') }
        if (!scrolls) {
          if (cs.overflow !== 'visible' || cs.overflowX !== 'visible') p.style.setProperty('overflow', 'visible', 'important')
          if (cs.height !== 'auto' && !/^(TD|TH|TR|TABLE)$/.test(p.tagName)) p.style.setProperty('height', 'auto', 'important')
          if (cs.maxHeight !== 'none') p.style.setProperty('max-height', 'none', 'important')
        }
        if (cs.maxWidth !== 'none') p.style.setProperty('max-width', 'none', 'important')
      }
    }
    const one = [...set][0]
    if (one && cfg.focus) markScroller(one)
    if (cfg.dim) markNow()
    observer?.observe(document.documentElement, WATCH)
    report()
  }
  // how many pages fit, and how many images of the kind were left out: the window's button says so
  function report() {
    const said = cfg ? `${fitted().length}/${matched().length}` : ''
    if (said === lastSent) return
    lastSent = said
    const [fit, all] = said.split('/').map(Number)
    ipcRenderer.sendToHost('fit-count', cfg ? { fitted: fit, matched: all } : null)
  }

  // ---- the page in front, and going a page ----
  function scrollCtx(img) {
    const s = scrollerOf(img)
    const win = s === document.scrollingElement || s === document.documentElement
    return {
      height: () => (win ? window.innerHeight : s.clientHeight),
      offsetOf: (el) => (win ? window.scrollY + el.getBoundingClientRect().top
        : s.scrollTop + el.getBoundingClientRect().top - s.getBoundingClientRect().top),
      to: (y, smooth) => (win ? window : s).scrollTo({ top: Math.max(0, Math.round(y)), behavior: smooth ? 'smooth' : 'auto' }),
    }
  }
  function focusImage(img, smooth = true) {
    if (!img || !cfg) return
    const c = scrollCtx(img)
    const extra = Math.max(0, (c.height() - cfg.offset - img.getBoundingClientRect().height) / 2)
    c.to(c.offsetOf(img) - cfg.offset - extra, smooth)
  }
  function currentIndex(list) {
    const mid = (window.innerHeight + (cfg?.offset || 0)) / 2
    let best = 0, bestDist = Infinity
    list.forEach((img, i) => {
      const r = img.getBoundingClientRect()
      const d = Math.abs(r.top + r.height / 2 - mid)
      if (d < bestDist) { bestDist = d; best = i }
    })
    return best
  }
  function markNow() {
    const list = fitted()
    if (!list.length) return
    const cur = list[currentIndex(list)]
    for (const img of list) {
      if (img === cur) img.setAttribute(NOW, '1')
      else img.removeAttribute(NOW)
    }
  }
  // a page not yet aligned is aligned first; one aligned gives way to the next
  function step(dir) {
    const list = fitted()
    if (!list.length) return false
    const i = currentIndex(list)
    const r = list[i].getBoundingClientRect()
    const o = cfg.offset
    const aligned = Math.abs(r.top - o) < 6 || (r.top >= o - 6 && r.bottom <= window.innerHeight + 6)
    const next = aligned ? list[i + dir] : list[i]
    if (!next) return false
    focusImage(next)
    return true
  }
  window.addEventListener('keydown', (e) => {
    if (!cfg || !cfg.keys || !cfg.focus || picking || pick) return
    // the field typed into, even inside a component's own shadow
    const t = e.composedPath()[0]
    if (t && (/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName) || t.isContentEditable)) return
    if (e.ctrlKey || e.altKey || e.metaKey) return
    // the reader's own keys (Settings → Keyboard), by the physical key as the window has them;
    // one with no page to go to is the site's
    const dir = cfg.next.includes(e.code) ? 1 : cfg.prev.includes(e.code) ? -1 : 0
    if (dir && step(dir)) { e.preventDefault(); e.stopImmediatePropagation() }
  }, true)
  let nowQueued = false
  window.addEventListener('scroll', () => {
    if (nowQueued || !cfg?.dim) return
    nowQueued = true
    requestAnimationFrame(() => { nowQueued = false; markNow() })
  }, { passive: true, capture: true })

  // A page turned in place: the first page as it was is gone, or shows another
  // picture. Pages loading, or added after it, are no turn; nor is an address
  // the reader writes as it scrolls.
  function turned() {
    const now = fitted()[0] || null
    const was = first, wasSrc = firstSrc
    first = now
    firstSrc = now ? now.currentSrc || now.src : ''
    return !!was && (!was.isConnected || (was === now && wasSrc !== firstSrc))
  }
  function reconcile() {
    if (!cfg) return
    ensureStyle() // a site that redraws its <head> takes ours with it
    fixup()
    if (turned() && cfg.autoFocus) {
      const one = fitted()[0]
      if (one?.complete) focusImage(one, false)
      else one?.addEventListener('load', () => focusImage(one, false), { once: true })
    }
  }
  setInterval(reconcile, 1200)

  function apply(next, navigated) {
    const was = cfg
    cfg = next && next.on && next.selector ? next : null
    // what the old settings changed is given back before the new ones change anything
    if (!cfg || (was && (was.selector !== cfg.selector || was.unclamp !== cfg.unclamp))) cleanup()
    if (!cfg) {
      document.getElementById(STYLE_ID)?.remove()
      observer?.disconnect()
      observer = null
      first = null
      report()
      return
    }
    ensureStyle()
    if (!observer) {
      let queued = false
      observer = new MutationObserver(() => {
        if (queued) return
        queued = true
        requestAnimationFrame(() => { queued = false; fixup() })
      })
      observer.observe(document.documentElement, WATCH)
    }
    fixup()
    if (!arrived) {
      // a document just opened goes to its first page, when that is asked for
      turned()
      if (cfg.autoFocus) for (const ms of [200, 700]) setTimeout(() => focusImage(fitted()[0], false), ms)
    }
    arrived = true
    // after an address the reader set in place, its content comes later: looked at again
    if (navigated) for (const ms of [100, 400, 900, 1600]) setTimeout(reconcile, ms)
  }
  ipcRenderer.on('fit-apply', (_e, next, navigated) => apply(next, !!navigated))
  window.addEventListener('load', reconcile)
  window.addEventListener('resize', () => fixup())

  // ---- picking a page ----
  const BAD_CLASS = /^(?:[a-z]{1,2}|.*\d{3,}.*|[0-9a-f]{8,}|active|selected|current|hover|loaded|loading|visible|hidden|open|show)$/i
  const goodClasses = (el) => [...el.classList].filter((c) => c && !BAD_CLASS.test(c) && !/[^\w-]/.test(c)).slice(0, 2)
  const goodId = (el) => el.id && !/\d{3,}/.test(el.id) && !/[^\w-]/.test(el.id)
  function partFor(el, allowNth) {
    if (goodId(el)) return `#${esc(el.id)}`
    const cls = goodClasses(el)
    let part = el.tagName.toLowerCase() + cls.map((c) => `.${esc(c)}`).join('')
    if (!cls.length && allowNth && el.parentElement) {
      const same = [...el.parentElement.children].filter((s) => s.tagName === el.tagName)
      if (same.length > 1) part += `:nth-of-type(${same.indexOf(el) + 1})`
    }
    return part
  }
  const finds = (sel, el) => { try { return [...document.querySelectorAll(sel)].includes(el) } catch { return false } }
  function cssPath(el) {
    const isImg = el.tagName === 'IMG'
    const parts = []
    for (let node = el, depth = 0; node && node.nodeType === 1 && node !== document.documentElement && depth < 8; node = node.parentElement, depth++) {
      parts.unshift(partFor(node, !(node === el && isImg)))
      if (parts[0].startsWith('#')) break
      if (parts.some((p) => p.includes('#') || p.includes('.')) && finds(parts.join(' '), el)) break
    }
    return parts.join(' ')
  }
  // what a click picks: the image, or for a frame the biggest image in it
  function choose(el) {
    if (el.tagName === 'IMG') return { selector: cssPath(el), img: el }
    const inner = [...el.querySelectorAll('img')]
    if (!inner.length) return { selector: cssPath(el), img: null }
    const area = (x) => { const r = x.getBoundingClientRect(); return r.width * r.height }
    const img = inner.reduce((a, b) => (area(b) > area(a) ? b : a))
    const s = cssPath(img)
    if (s && s !== 'img') return { selector: s, img }
    const frame = cssPath(el)
    return { selector: frame ? `${frame} img` : 'img', img }
  }
  function toast(text) {
    ensureUi()
    document.getElementById('lb-fit-toast')?.remove()
    const t = document.createElement('div')
    t.id = 'lb-fit-toast'
    t.textContent = text
    document.body.appendChild(t)
    setTimeout(() => t.remove(), 4000)
  }
  let pick = null
  let pickedImg = null // the page picked: shown once its kind fits
  function stopPick() {
    if (!pick) return
    document.removeEventListener('keydown', pick.onKey, true)
    for (const el of [pick.overlay, pick.mark, pick.hint]) el.remove()
    pick = null
  }
  ipcRenderer.on('fit-pick', () => {
    if (pick || picking) return // the capture's pick has the page
    ensureUi()
    const overlay = document.createElement('div'); overlay.id = 'lb-fit-overlay'
    const mark = document.createElement('div'); mark.id = 'lb-fit-mark'
    const hint = document.createElement('div'); hint.id = 'lb-fit-hint'
    hint.textContent = 'Click a page — every image like it will fit the window. Esc stops.'
    document.body.append(overlay, mark, hint)
    const at = (x, y) => {
      overlay.style.pointerEvents = 'none'
      const el = document.elementFromPoint(x, y)
      overlay.style.pointerEvents = ''
      return el && String(el.id || '').startsWith('lb-fit-') ? null : el
    }
    overlay.addEventListener('mousemove', (e) => {
      const el = at(e.clientX, e.clientY)
      if (!el) return
      const r = el.getBoundingClientRect()
      Object.assign(mark.style, { top: `${r.top}px`, left: `${r.left}px`, width: `${r.width}px`, height: `${r.height}px` })
    }, true)
    overlay.addEventListener('click', (e) => {
      e.preventDefault()
      e.stopPropagation()
      const el = at(e.clientX, e.clientY) // what is under the pointer now, the page scrolled or not
      stopPick()
      if (!el) return
      const got = choose(el)
      pickedImg = got.img
      ipcRenderer.sendToHost('fit-picked', { selector: got.selector, width: got.img?.naturalWidth || 0 })
    }, true)
    const onKey = (e) => { if (e.key === 'Escape') { e.preventDefault(); stopPick() } }
    document.addEventListener('keydown', onKey, true)
    pick = { overlay, mark, hint, onKey }
  })
  // the window's Esc, while the keys are its own; and the capture's pick taking the page over
  ipcRenderer.on('fit-pick-stop', stopPick)
  ipcRenderer.on('set-picking', (_e, value) => { if (value) stopPick() })
  // after a pick, once the window has sent the settings back: how it went, and the page picked
  ipcRenderer.on('fit-picked-applied', () => {
    const n = fitted().length
    toast(n ? `${n} page${n === 1 ? '' : 's'} fit the window` : 'No image like it is wide enough — lower the width in the panel')
    if (n) focusImage(pickedImg?.getAttribute(FIT) === '1' ? pickedImg : fitted()[0])
    pickedImg = null
  })

  // the site's own bar: the widest fixed or sticky strip along the top; 0 for none
  ipcRenderer.on('fit-detect', () => {
    let h = 0
    for (const el of document.querySelectorAll('body *')) {
      const cs = getComputedStyle(el)
      if (cs.position !== 'fixed' && cs.position !== 'sticky') continue
      if (cs.visibility === 'hidden' || cs.display === 'none' || cs.opacity === '0') continue
      const r = el.getBoundingClientRect()
      if (r.top <= 2 && r.height > 8 && r.height < window.innerHeight / 2 && r.width > window.innerWidth * 0.5) h = Math.max(h, Math.round(r.height))
    }
    ipcRenderer.sendToHost('fit-header', h)
  })
  ipcRenderer.on('fit-first', () => focusImage(fitted()[0]))
}
