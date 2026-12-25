'use strict'
// What a filter list says, as the ad blocker's engine can take it (adblock.js).

// The engine looks for a line's options after its last `$` — unless a `/` follows
// that one: then it takes the line for a regular expression with no options. So a
// line whose last option is itself one, ending in `$/`
//   /^https:…$/$script,3p,to=com|de|in,ipaddress=/^64\.…$/
// is read whole as ONE expression: its `|de|` becomes an alternative, and every
// request with "de" in its address is blocked, on every site. The options written
// so (`header`, `ipaddress`) are ones the engine leaves a filter out for, so
// nothing it could have applied is lost with the line.
const MISREAD = /^(?:@@)?\/.*\/\$~?\w.*(?<!\\)\$\/(?:[^$\\]|\\.)*$/

function readable(text) {
  return text.split('\n').filter((line) => !MISREAD.test(line.trimEnd())).join('\n')
}

// The lists are other people's and change every day, on their own: an engine is
// tried before it is used. A page and its files — its own, or another site's that
// keeps them for it — must get through, under ordinary names and ones that between
// them hold every two letters, since a stray piece of a line may be as short as
// `de`; and what every list blocks must not. The addresses are made up: nothing
// is asked of them.
const LETTERS = [...'abcdefghijklmnopqrstuvwxyz']
const NAMES = ['index', 'main', 'app', 'site', 'style', 'theme', 'layout', 'header', 'sidebar', 'menu', 'node_list',
  'core', 'login', 'mail', 'forum', 'thread', 'gallery', 'chapter', 'image', 'video-player', 'search', 'library',
  'fonts', 'jquery.min', 'bundle', 'vendor', 'runtime.a840670a', ...LETTERS.flatMap((a) => LETTERS.map((b) => `q${a}${b}q`))]
// the site a file is on → the page that asks for it
const SITES = [['www.ordinary.com'], ['static.ordinary.net'], ['ordinary.org'], ['forum.ordinary.to'],
  ['cdn.ordinary-files.net', 'www.ordinary.com']]
const ADS = ['https://securepubads.g.doubleclick.net/tag/js/gpt.js', 'https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js']

// What is wrong with an engine — '' when nothing is. `Request`: the engine's own.
function fault(engine, Request) {
  const blocks = (url, type, page) => engine.match(Request.fromRawDetails({ url, type, sourceUrl: page })).match
  for (const [host, on = host] of SITES) {
    const page = `https://${on}/`
    if (blocks(page, 'main_frame', page)) return `they would block ordinary pages (${page})`
    for (const name of NAMES) {
      for (const [ext, type] of [['css', 'stylesheet'], ['js', 'script'], ['webp', 'image']]) {
        const url = `https://${host}/assets/${name}.${ext}`
        if (blocks(url, type, page)) return `they would block sites' ordinary files (${url})`
      }
    }
  }
  return ADS.some((url) => blocks(url, 'script', 'https://www.ordinary.com/')) ? '' : 'they block no ads'
}

module.exports = { fault, readable }
