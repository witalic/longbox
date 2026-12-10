'use strict'
// The browser's background tabs, asleep: the window takes a page nobody looks at
// out of the app, and brings it back when its tab is opened again
// (frontend/src/tabsleep.ts says when). What the page was — where Back goes, how
// far it was scrolled, what stood in its fields — is kept here meanwhile, in
// memory, and handed to the page that comes back.
const { ipcMain, webContents } = require('electron')

// The address a waking tab's <webview> is made with: which tab it was, and where
// it stood if nothing of it was kept. It is never loaded.
const WAKE = 'about:blank#lb-wake:'
// scripts of the shell's own run beside a page's, out of its reach
const WORLD = 1002
// Text typed and not sent, where losing it would hurt. (A field's value is kept
// with the page; a script's own idea of it is not.)
const TYPED = `[...document.querySelectorAll('textarea')].some((t) => t.value.trim() && t.value !== t.defaultValue)
  || [...document.querySelectorAll('[contenteditable=""], [contenteditable="true"]')].some((e) => e.textContent.trim())`
const ANSWER_MS = 2000 // a page that does not answer is busy: it stays

function typedIn(guest) {
  return Promise.race([
    guest.executeJavaScriptInIsolatedWorld(WORLD, [{ code: TYPED }]).catch(() => true),
    new Promise((done) => setTimeout(() => done(true), ANSWER_MS)),
  ])
}

function wire(win) {
  const kept = new Map() // tab id → { entries, index }
  const host = win.webContents

  // May this tab's page go? Its history is kept when it may. `asked`: the owner
  // said so, whatever the page is doing.
  ipcMain.handle('lb-tab-sleep', async (e, tab, guestId, asked) => {
    if (e.sender !== host) return false
    const guest = webContents.fromId(Number(guestId))
    if (!guest || guest.getType() !== 'webview' || guest.hostWebContents !== host) return false
    if (!asked && (guest.isCurrentlyAudible() || guest.isLoading() || guest.isDevToolsOpened() || await typedIn(guest))) return false
    if (guest.isDestroyed()) return false
    const history = guest.navigationHistory
    kept.set(String(tab), { entries: history.getAllEntries(), index: history.getActiveIndex() })
    return true
  })
  ipcMain.on('lb-tab-gone', (e, tab) => {
    if (e.sender === host) kept.delete(String(tab))
  })

  // A tab waking: its page is made empty, so its history comes first in it.
  let waking = null
  host.on('will-attach-webview', (_e, _prefs, params) => {
    waking = null
    const src = String(params.src || '')
    if (!src.startsWith(WAKE)) return
    const [tab, url = ''] = src.slice(WAKE.length).split(':')
    const page = kept.get(tab)
    kept.delete(tab)
    const stood = decodeURIComponent(url)
    params.src = page ? '' : stood
    if (page) waking = { page, stood }
  })
  host.on('did-attach-webview', (_e, guest) => {
    const was = waking
    waking = null
    if (!was) return
    guest.navigationHistory.restore(was.page).catch((err) => {
      // an address that did not load is the page's own to say; a history that
      // could not be put back leaves the page it stood on
      if (!guest.isDestroyed() && !guest.getURL() && err.code !== 'ERR_ABORTED') guest.loadURL(was.stood).catch(() => {})
    })
  })
}

module.exports = { wire }
