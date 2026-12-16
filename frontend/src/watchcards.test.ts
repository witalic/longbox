import { describe, expect, it } from 'vitest'
import type { EntryCard, TitleCard } from './data'
import {
  entryIsNew, entryLength, entryName, entryNumber, entryWhen, kindLabel, ordOf, periodOf, unitOf, plural, translationName, valueKind, valueName,
} from './watchcards'

const NOW = Date.parse('2026-12-14T12:00:00Z')
const entry = (o: Partial<EntryCard> = {}): EntryCard => ({
  id: 'c1', num: '32', title: '', url: '', lang: '', group: '', date: '', section: '', read: 'unread', dl: true,
  pages: 24, dlSource: '', origName: '', dlAt: '', v: '1', position: 0, seen: '', kind: 'pages', duration: 0,
  playable: true, playableCopy: false, copyEncoded: false, container: '', codec: '', audio: '', faststart: true,
  poster: false, sheet: '', stills: '0', subtitles: [], titleId: 't1', order: 0, ...o,
}) as EntryCard
const title = (o: Partial<TitleCard> = {}): TitleCard => ({ id: 't1', title: 'Moss Street Almanac', type: 'manga',
  chapterCount: 48, authors: ['Noor Vance'], ...o }) as TitleCard

describe('what a card calls an entry', () => {
  it('by its series, its number and its own name', () => {
    expect(entryName(entry({ title: 'Paper lanterns' }), title())).toBe('Moss Street Almanac — Chapter 32: Paper lanterns')
    expect(entryName(entry({ kind: 'video', num: '7' }), title({ title: 'Harbour', type: 'anime' })))
      .toBe('Harbour — Episode 7')
  })
  it('a work of one entry by its own name, and a whole series by the series', () => {
    expect(entryName(entry(), title({ chapterCount: 1, title: 'The Polite Volcano' }))).toBe('The Polite Volcano')
    expect(entryName(entry(), title(), true)).toBe('Moss Street Almanac')
  })
  it('a label that is a word by itself', () => {
    expect(entryNumber(entry({ num: 'Extra' }))).toBe('Extra')
    expect(entryNumber(entry({ num: '6' }), title({ type: 'comic' }))).toBe('Issue 6')
  })
})

describe('what a list and a page call things', () => {
  it('a number leads its row, a label of words does not', () => {
    expect(['7', '10.5', '1024', 'Extra', '', '3 — the sea'].map(ordOf)).toEqual(['7', '10.5', '1024', '', '', ''])
  })
  it('a translation by its language and its group', () => {
    expect(translationName({ lang: 'en', group: 'Lantern Scans' })).toBe('EN · Lantern Scans')
    expect(translationName({ lang: '', group: '' })).toBe('No language')
  })
  it('only a tag wears its #', () => {
    expect([valueName('tags', 'sea'), valueName('studio', 'Kestrel')]).toEqual(['#sea', 'Kestrel'])
  })
})

describe('what a card says of where it stands', () => {
  it('where it was left, a page counted from one', () => {
    expect(entryWhen(entry({ read: 'reading', position: 9 }))).toBe('stopped at page 10')
    expect(entryWhen(entry({ kind: 'video', read: 'reading', position: 432 }))).toBe('stopped at 7:12')
  })
  it('begun or opened is not watched', () => {
    expect(entryWhen(entry({ kind: 'video', read: 'reading', seen: new Date().toISOString() }))).toMatch(/^begun /)
    expect(entryWhen(entry({ read: 'read' }))).toBe('read')
  })
  it('its length, or how many a whole series holds', () => {
    expect(entryLength(entry({ kind: 'video', duration: 1427 }))).toBe('23:47')
    expect(entryLength(entry(), title({ type: 'image set' }))).toBe('24 pictures')
    expect(entryLength(entry(), title(), true)).toBe('48 chapters')
  })
  it('new while unseen and less than two weeks in the vault', () => {
    expect(entryIsNew(entry({ dlAt: '2026-12-10T12:00:00Z' }), NOW)).toBe(true)
    expect(entryIsNew(entry({ dlAt: '2026-12-01T12:00:00Z' }), NOW)).toBe(true)
    expect(entryIsNew(entry({ dlAt: '2026-11-20T12:00:00Z' }), NOW)).toBe(false)
    expect(entryIsNew(entry({ dlAt: '2026-12-10T12:00:00Z', seen: '2026-12-11T12:00:00Z' }), NOW)).toBe(false)
  })
})

describe('the words the feeds group and narrow by', () => {
  it('a kind as a chip names it', () => {
    expect(['manga', 'manhwa', 'anime', 'series', 'comic', 'image set', 'course'].map(kindLabel))
      .toEqual(['Manga', 'Manhwa', 'Anime', 'Series', 'Comics', 'Image sets', 'Courses'])
  })
  it('a day as History groups it', () => {
    const now = new Date(2026, 11, 14, 12)
    expect(periodOf(new Date(2026, 11, 14, 9).toISOString(), now)).toBe('Today')
    expect(periodOf(new Date(2026, 11, 13, 23).toISOString(), now)).toBe('Yesterday')
    expect(periodOf(new Date(2026, 11, 10).toISOString(), now)).toBe('This week')
    expect(periodOf(new Date(2026, 10, 30).toISOString(), now)).toBe('This month')
    expect(periodOf('', now)).toBe('Earlier')
  })
})

describe('a work as a playlist', () => {
  it('counts in words', () => {
    expect([unitOf('video'), unitOf('pages', 'comic'), unitOf('pages', 'image set'), unitOf('pages', 'manga')])
      .toEqual(['episode', 'issue', 'set', 'chapter'])
    expect([plural(1, 'entry', 'entries'), plural(3, 'entry', 'entries'), plural(2, 'page')]).toEqual(['1 entry', '3 entries', '2 pages'])
  })
})

describe('a value, said one at a time', () => {
  it('by its field, or a field of its own by its name', () => {
    expect(['authors', 'tags', 'genres', 'characters', 'status'].map((f) => valueKind(f)))
      .toEqual(['author', 'tag', 'genre', 'character', 'status'])
    expect(valueKind('mood', 'Mood')).toBe('mood')
  })
})
