import { describe, expect, it } from 'vitest'
import {
  addressKey, chaptersInScope, compareChapterNums, groupByNum, hostOf, labelChoices, matchTitles, movedBefore,
  translationLike,
  nextLabel, nextLabels, readableUrl, stretch, stutterNote, titleSimilarity, watchedAt, type CopyJob,
  type TitleCard,
} from './data'

describe('chapter order', () => {
  it('puts numbers in order, decimals between, names after', () => {
    const got = ['10', 'Extra', '2', '5.5', '1,5', '5', 'bonus'].sort(compareChapterNums)
    expect(got).toEqual(['1,5', '2', '5', '5.5', '10', 'bonus', 'Extra'])
  })
  it('groups rows by label in the order first seen', () => {
    const rows = [{ num: '2', l: 'en' }, { num: '1', l: 'en' }, { num: '2', l: 'ua' }]
    expect(groupByNum(rows).map((g) => [g.num, g.rows.map((r) => r.l)])).toEqual([['2', ['en', 'ua']], ['1', ['en']]])
  })
})

describe('the next label', () => {
  it('counts on from the last number, keeping what is around it', () => {
    expect(nextLabel('5')).toBe('6')
    expect(nextLabel('5.5')).toBe('6.5')
    expect(nextLabel('1,5')).toBe('2,5')
    expect(nextLabel('Ch. 9')).toBe('Ch. 10')
    expect(nextLabel('Extra')).toBe('')
  })
  it('offers the last label, then the next ones; a name sets no sequence', () => {
    expect(nextLabels([])).toEqual(['1', '2', '3', '4', '5'])
    expect(labelChoices([{ num: '3' }, { num: 'Extra' }, { num: '2' }], 3)).toEqual(['3', '4', '5', '6'])
  })
  it('numbers each translation on its own', () => {
    const rows = [{ num: '6', lang: 'en', group: 'A' }, { num: '2', lang: 'ua', group: 'B' }]
    expect(chaptersInScope(rows, 'UA ', '')).toEqual([rows[1]])
    expect(chaptersInScope(rows, '', '')).toEqual(rows)
  })
})

describe('title matching', () => {
  const card = (title: string, alt = ''): TitleCard => ({ title, alt } as unknown as TitleCard)
  it('ignores case and punctuation, and finds a title inside a longer one', () => {
    expect(titleSimilarity('Onee-chan ♡ Gets Carried Away', 'onee chan gets carried away')).toBe(1)
    expect(titleSimilarity('Moss Street Almanac: The Animation', 'Moss Street Almanac')).toBe(0.85)
    expect(titleSimilarity('Winter Bread', 'Summer Kites')).toBe(0)
  })
  it('matches by an alternate name, the best first', () => {
    const lib = [card('Kettle Moon Diaries', 'Yakan no Tsuki | KMD'), card('Otter Weather')]
    const got = matchTitles('yakan no tsuki', lib)
    expect(got.map((m) => [m.t.title, m.score])).toEqual([['Kettle Moon Diaries', 1]])
    expect(matchTitles('  ', lib)).toEqual([])
  })
})

describe('addresses', () => {
  it('are the same address whatever the slash, the case of the host or the anchor', () => {
    expect(addressKey('https://Example.org/a/b/#top')).toBe(addressKey('https://example.org/a/b'))
    expect(addressKey('https://example.org/a?x=1')).not.toBe(addressKey('https://example.org/a?x=2'))
  })
  it('keep the anchor of a site that routes by it', () => {
    expect(addressKey('https://example.org/#/one')).not.toBe(addressKey('https://example.org/#/two'))
  })
  it('name their site without www., and nothing for what is not one', () => {
    expect(hostOf('https://www.example.org/x')).toBe('example.org')
    expect(hostOf('not an address')).toBe('')
  })
  it('read in their own letters, but keep escaped what could fool a reader', () => {
    const url = 'https://example.org/tags/%D0%B3%D0%BE%D1%80+?q=a%20b%2F&t=%D1%82#%E2%80%AEx'
    expect(readableUrl(url)).toBe('https://example.org/tags/гор+?q=a%20b%2F&t=т#%E2%80%AEx')
    expect(new URL(readableUrl(url)).href).toBe(new URL(url).href)
    expect(readableUrl('https://example.org/%E2%88%95fake')).toBe('https://example.org/%E2%88%95fake')
    expect(readableUrl('https://example.org/%FF%FE')).toBe('https://example.org/%FF%FE')
    expect(readableUrl('https://xn--80ak6aa92e.com/')).toBe('https://xn--80ak6aa92e.com/')
  })
})

describe('small helpers', () => {
  it('moves a row before another, or to the end', () => {
    expect(movedBefore(['a', 'b', 'c', 'd'], 0, 2)).toEqual(['b', 'a', 'c', 'd'])
    expect(movedBefore(['a', 'b', 'c', 'd'], 3, 0)).toEqual(['d', 'a', 'b', 'c'])
    expect(movedBefore(['a', 'b', 'c'], 0, -1)).toEqual(['b', 'c', 'a'])
    expect(movedBefore(['a', 'b'], 5, 0)).toEqual(['a', 'b'])
  })
  it('says a stretch of time in words', () => {
    expect(stretch(9)).toBe('9 s')
    expect(stretch(106)).toBe('1 min 46 s')
    expect(stretch(106, true)).toBe('2 min')
    expect(stretch(7500)).toBe('2 h 5 min')
  })
})

describe('a picture that drops frames', () => {
  const job = (state: CopyJob['state'], progress = 0, error = ''): CopyJob =>
    ({ id: 'j', titleId: 't', chapterId: 'c', title: 'T', label: '1', state, progress, error, encode: true })
  it('blames the file and offers a copy made anew — the machine only when that copy stutters too', () => {
    expect(stutterNote({ copyEncoded: false }, 'H264 1920×1080', undefined, true))
      .toBe('Frames are being dropped — this file\'s picture (H264 1920×1080) does not play smoothly in the window; '
        + 'a copy with the picture encoded anew does.')
    expect(stutterNote({ copyEncoded: false }, '', undefined, false)).toMatch(/\(this video\) does not play smoothly in the window\.$/)
    expect(stutterNote({ copyEncoded: true }, 'H264 1920×1080', undefined, true))
      .toMatch(/^Frames are being dropped — this machine is not decoding H264 1920×1080 fast enough/)
  })
  it('says how the copy is getting on', () => {
    expect(stutterNote({ copyEncoded: false }, 'H264', job('queued'), true)).toBe('Waiting to make a smooth copy.')
    expect(stutterNote({ copyEncoded: false }, 'H264', job('running', 0.344), true)).toMatch(/^Making a smooth copy — 34%\./)
    expect(stutterNote({ copyEncoded: false }, 'H264', job('failed', 0, 'no encoder'), true))
      .toBe('A smooth copy could not be made: no encoder')
  })
})

describe('when an episode counts as watched', () => {
  it('is at its last minute', () => {
    expect(watchedAt(1440)).toBe(1380)
  })
  it('is at its last tenth when it is shorter than ten minutes', () => {
    expect(watchedAt(240)).toBe(216)
    expect(watchedAt(30)).toBe(27)
  })
  it('is at its last minute from ten minutes up', () => {
    expect(watchedAt(600)).toBe(540)
  })
  it('is never while its length is unknown', () => {
    expect(watchedAt(0)).toBe(Infinity)
    expect(watchedAt(-5)).toBe(Infinity)
    expect(watchedAt(Number.NaN)).toBe(Infinity)
    expect(watchedAt(Infinity)).toBe(Infinity)
  })
})

describe('a label and its translations', () => {
  const row = (id: string, num: string, lang = '', group = '') => ({ id, num, lang, group })
  it('apart, a row without a label is one of its own', () => {
    const rows = [row('a', '1'), row('b', ''), row('c', '1', 'uk'), row('d', '')]
    expect(groupByNum(rows).map((g) => g.rows.map((r) => r.id))).toEqual([['a', 'c'], ['b', 'd']])
    expect(groupByNum(rows, true).map((g) => g.rows.map((r) => r.id))).toEqual([['a', 'c'], ['b'], ['d']])
  })
  it('goes on in the language and group being read, else the language, else the first', () => {
    const rows = [row('a', '2', 'en', 'x'), row('b', '2', 'uk', 'y'), row('c', '2', 'uk', 'z')]
    expect(translationLike(rows, { lang: 'uk', group: 'z' })?.id).toBe('c')
    expect(translationLike(rows, { lang: 'uk', group: 'q' })?.id).toBe('b')
    expect(translationLike(rows, { lang: 'ja', group: '' })?.id).toBe('a')
    expect(translationLike(rows)?.id).toBe('a')
  })
})
