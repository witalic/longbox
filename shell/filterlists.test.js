'use strict'
// node --test "shell/*.test.js" — the lists as the engine reads them. The engine
// is the real one: what is checked is what it makes of a line.
const test = require('node:test')
const assert = require('node:assert/strict')
const { FiltersEngine, Request } = require('@ghostery/adblocker')
const { fault, readable } = require('./filterlists')

// uBlock's, of 2026-12-22: the line that blocked every address with "de" in it
const LINE = String.raw`/^https:\/\/[0-9a-z]{6,12}\.(?:com|de|in)(?:\/[a-z]{2,10}){1,3}(?:\?id=\d+)?$/$script,xhr,3p,match-case,from=~edu|~gov,to=com|de|in,ipaddress=/^64\.120\.116\.15[34]$/`

const engineOf = (text) => FiltersEngine.parse(text, { enableCompression: true, loadPreprocessors: true })
const blocks = (engine, url, type, sourceUrl) => engine.match(Request.fromRawDetails({ url, type, sourceUrl })).match

test('a line whose last option is an expression does not block the pages\' own files', () => {
  const engine = engineOf(readable(['! a list', LINE, '||ads.example^'].join('\n')))
  assert.equal(blocks(engine, 'https://mail.example.com/assets/index.57494e25.css', 'stylesheet', 'https://mail.example.com/'), false)
  assert.equal(blocks(engine, 'https://forum.example.com/css.php?css=node_list.less', 'stylesheet', 'https://forum.example.com/'), false)
  assert.equal(blocks(engine, 'https://ads.example/a.js', 'script', 'https://forum.example.com/'), true)
})

test('only the lines the engine misreads are left out', () => {
  const kept = [
    '/banner/ads/*$script,third-party',
    String.raw`/^https:\/\/cdn\.example\/[a-z]{8}\.js$/`,
    String.raw`/^https:\/\/cdn\.example\/[a-z]{8}\.js$/$script,3p,to=com|de`,
    String.raw`/^https:\/\/cdn\.example\/$/$xhr,3p,header=server:/openresty\//`,
    String.raw`/\.js$/$script,3p,replace=/^function a0_0x.+//`,
    'example.com##a[href$="/"]',
    '||example.com^$csp=script-src \'self\'',
  ]
  const out = [LINE, `@@${LINE}`, `${LINE}\r`, `${LINE},important`]
  assert.deepEqual(readable([...kept, ...out].join('\n')).split('\n'), kept)
})

// what every list has, and rules that go no further than ads
const SOUND = ['||doubleclick.net^', '||googlesyndication.com^$third-party', '/banner/ads/*$image', '-ad-300x250.'].join('\n')

test('an engine that would block pages\' ordinary files is at fault, by however little', () => {
  assert.equal(fault(engineOf(SOUND), Request), '')
  assert.match(fault(engineOf(`${SOUND}\n${LINE}`), Request), /ordinary files \(https:.*index\.css\)/)
  // a stray piece two letters long, a rule for every script, for everything of another site, for every page
  for (const rule of ['/^x$|xy|^z$/', '*$script', '*$third-party', '*$document', '/ordinary\\.net/$image']) {
    assert.match(fault(engineOf(`${SOUND}\n${rule}`), Request), /would block/, rule)
  }
})

test('lists that block no ads are at fault: an empty answer, or a page in place of a list', () => {
  for (const text of ['', '<!doctype html><title>Sign in to the network</title>']) {
    assert.equal(fault(engineOf(text), Request), 'they block no ads')
  }
})
