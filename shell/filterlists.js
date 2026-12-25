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

module.exports = { readable }
