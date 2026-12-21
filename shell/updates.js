'use strict'
// Knowing a release is out (design/update-check.md): one request to GitHub for
// the latest release of longbox, and whether it is newer than the one running.
// The shell asks only when the window does — whether, and how often, is the
// user's answer, kept with the window's preferences in the vault.

const LATEST = 'https://api.github.com/repos/witalic/longbox/releases/latest'
const RELEASES = 'https://github.com/witalic/longbox/releases/'

// "v3.4.1" or "3.4.1" → [3, 4, 1]; null for anything else (a pre-release tag too)
function parse(v) {
  const m = /^v?(\d+)\.(\d+)\.(\d+)$/.exec(String(v ?? '').trim())
  return m ? m.slice(1).map(Number) : null
}
// the version running may be a beta, "3.8.0-beta.1": its numbers, and that it is one
function running(v) {
  const m = /^v?(\d+\.\d+\.\d+)(-beta\.\d+)?$/.exec(String(v ?? '').trim())
  return m ? { nums: parse(m[1]), beta: !!m[2] } : null
}

// a release newer than the version running: by its numbers — or with the same
// numbers, when what runs is its beta
function newer(a, b) {
  const x = parse(a), y = running(b)
  if (!x || !y) return false
  for (let i = 0; i < 3; i++) if (x[i] !== y.nums[i]) return x[i] > y.nums[i]
  return y.beta
}

// What the window is told about GitHub's answer. A draft, a pre-release or a
// tag that is not a plain version is no news.
function describe(release, current) {
  const latest = String(release?.tag_name ?? '').replace(/^v/, '')
  if (!release || release.draft || release.prerelease || !parse(latest)) {
    return { latest: '', newer: false, published: '', security: false }
  }
  return {
    latest,
    newer: newer(latest, current),
    published: String(release.published_at ?? ''),
    // the notes are the changelog's section: Keep a Changelog names this one
    security: /^###\s+Security\b/m.test(String(release.body ?? '')),
  }
}

// `fetch` is the main process's net.fetch (the system's proxy and certificates);
// never throws — a failure is an answer the window shows
async function check(fetch, current, timeoutMs = 15000) {
  try {
    const res = await fetch(LATEST, {
      headers: { Accept: 'application/vnd.github+json', 'User-Agent': 'longbox' },
      signal: AbortSignal.timeout(timeoutMs),
    })
    if (!res.ok) return { ok: false, error: `GitHub answered ${res.status}` }
    return { ok: true, ...describe(await res.json(), current) }
  } catch (e) {
    const timedOut = e?.name === 'TimeoutError' || e?.name === 'AbortError'
    return { ok: false, error: timedOut ? 'the connection timed out' : String(e?.message ?? e) }
  }
}

// The page the window may open in the system's browser: a version's release
// page, or 'latest' for the download. The window names a version, never an
// address — what it holds comes from the vault, and a vault is a shared folder.
function releasePage(which) {
  if (which === 'latest') return `${RELEASES}latest`
  const v = /^v?(\d+\.\d+\.\d+(-beta\.\d+)?)$/.exec(String(which ?? '').trim())
  return v ? `${RELEASES}tag/v${v[1]}` : ''
}

module.exports = { check, describe, newer, releasePage }
