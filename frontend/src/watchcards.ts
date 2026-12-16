// What a Watch card says of an entry (design/watch.md): its name, where it was
// left, its length, whether it is new — and the words the feeds group and
// narrow by. Pure, so it is tested on its own (watchcards.test.ts).
import { ago, formatDuration, type EntryCard, type TitleCard } from './data'

const NEW_DAYS = 14 // as long as Home's New to you holds it
export const capital = (s: string) => s.charAt(0).toUpperCase() + s.slice(1)
export const numbered = (num: string) => /^\d/.test(num.trim())
// the number at the start of a list's row: a label of words is said by its name alone
export const ordOf = (num: string) => (/^\d[\d.,-]{0,4}$/.test(num.trim()) ? num.trim() : '')
// a translation, picked among others of its label: "EN · Lantern Scans"
export const translationName = (c: { lang: string; group: string }) =>
  [c.lang.toUpperCase(), c.group].filter(Boolean).join(' · ') || 'No language'

// "Episode 7", "Chapter 32", "Issue 6" — or the label itself when it is a word ("Extra")
export function entryNumber(e: EntryCard, title?: TitleCard): string {
  if (!numbered(e.num)) return e.num || 'Entry'
  const kind = e.kind === 'video' ? 'Episode' : title?.type === 'comic' ? 'Issue' : 'Chapter'
  return `${kind} ${e.num.trim()}`
}
// A work of one entry is called by its own name; an entry of a series by the
// series, its number and its own name: "Moss Street Almanac — Chapter 32: Paper lanterns".
export function entryName(e: EntryCard, title?: TitleCard, whole = false): string {
  if (!title) return e.title || entryNumber(e)
  if (whole || title.chapterCount <= 1) return title.title
  return `${title.title} — ${entryNumber(e, title)}${e.title ? `: ${e.title}` : ''}`
}
// within its series, where the series is said already
export function entryShortName(e: EntryCard, title?: TitleCard): string {
  return `${entryNumber(e, title)}${e.title ? `: ${e.title}` : ''}`
}
// where it was left, when it was watched or read, or when it came
export function entryWhen(e: EntryCard, title?: TitleCard): string {
  const verb = e.kind === 'video' ? 'watched' : 'read'
  if (e.read === 'reading' && e.position) {
    return e.kind === 'video' ? `stopped at ${formatDuration(e.position)}` : `stopped at page ${e.position + 1}`
  }
  if (e.read === 'read') return e.seen ? `${verb} ${ago(e.seen)}` : verb
  if (e.seen) return `${e.read === 'reading' ? 'begun' : 'opened'} ${ago(e.seen)}`
  const lead = title && title.chapterCount <= 1 ? capital(title.type || '') : e.section
  return [lead, e.dlAt && ago(e.dlAt)].filter(Boolean).join(' · ')
}
// the corner: its length — or, for a whole series, how many it holds
export function entryLength(e: EntryCard, title?: TitleCard, whole = false): string {
  if (whole && title) return plural(title.chapterCount, unitOf(e.kind, title.type === 'image set' ? '' : title.type))
  if (e.kind === 'video') return e.duration ? formatDuration(e.duration) : ''
  return plural(e.pages, title?.type === 'image set' ? 'picture' : 'page')
}
export function entryIsNew(e: EntryCard, now = Date.now()): boolean {
  const came = Date.parse(e.dlAt)
  return e.read === 'unread' && !e.seen && !!came && now - came < NEW_DAYS * 864e5
}

// "Manga", "Anime", "Comics", "Image sets": a kind of work as a chip names it
export function kindLabel(type: string): string {
  const t = type.trim()
  if (!t) return 'Other'
  return capital(/(a|s)$/i.test(t) || /^anime$/i.test(t) ? t : `${t}s`)
}
// History by the day it was opened, Following by when it came
export function periodOf(iso: string, now = new Date()): string {
  const at = Date.parse(iso)
  if (!at) return 'Earlier'
  const day = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime()
  if (at >= day) return 'Today'
  if (at >= day - 864e5) return 'Yesterday'
  if (at >= day - 6 * 864e5) return 'This week'
  if (at >= day - 30 * 864e5) return 'This month'
  return 'Earlier'
}

export function unitOf(kind: string, type = ''): string {
  return kind === 'video' ? 'episode' : type === 'comic' ? 'issue' : type === 'image set' ? 'set' : 'chapter'
}
export const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`

// The kinds a Watch list narrows to, as chips
export const KIND_CHIPS = [{ v: '', label: 'All' }, { v: 'video', label: 'Videos' }, { v: 'pages', label: 'Chapters' },
                           { v: 'set', label: 'Image sets' }]
// A value, said one at a time: "author", "tag" — a field of your own by its name
const ONE: Record<string, string> = { authors: 'author', studio: 'studio', characters: 'character', genres: 'genre',
                                      tags: 'tag', type: 'type', status: 'status', language: 'language' }
export const valueKind = (field: string, label = field) => ONE[field] ?? label.toLowerCase()
// …as its page is headed: a tag or a genre as one, any other value by its name
export const valueName = (field: string, value: string) => (field === 'tags' || field === 'genres' ? `#${value}` : value)
// whose values are people: they wear a face, the others a tag's square (as on a value's page)
export const isPersonField = (field: string) => field === 'authors'
