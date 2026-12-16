// What a title's record says beyond the fields a page draws by hand — the same
// on the title page and on Watch's (design/watch.md §5), so a field added shows on both.
import { downloadSites, fieldValue, hasValue, hostOf, type FieldDef, type Title } from './data'

// The fields each page gives a place of its own. EVERY other field the registry
// offers is drawn by its TYPE, whether it is built in or one of yours.
const DRAWN = new Set(['title', 'alt', 'cover', 'type', 'status', 'year', 'flags',
                       'authors', 'studio', 'characters', 'genres', 'tags', 'desc'])

export interface Fact { f: FieldDef; list: string[]; text: string }
// In the REGISTRY's order, which is the order the editor draws them in — so a
// field appears where you would look for it, and one source decides that.
export function factsOf(t: Title, fields: FieldDef[]): Fact[] {
  return fields.filter((f) => !DRAWN.has(f.id) && hasValue(t, f)).map((f) => {
    // A value can outlive the shape its field had: never let it reach the page
    // through JavaScript's own idea of joining a list, which is a comma and no
    // space. The vault repairs these on the field's next save.
    const v = fieldValue(t, f)
    return { f, list: Array.isArray(v) ? v : [], text: Array.isArray(v) ? v.join(', ') : v }
  })
}

export interface SourceLink { domain: string; url: string; count: number; bound: boolean }
// The source the title is bound to, then every other site an entry was
// downloaded from — a title captured on one site is often fetched from another.
export function sourcesOf(t: Title): SourceLink[] {
  const sites = downloadSites(t.chapters)
  const own = t.source.url ? (hostOf(t.source.url) || t.source.domain.replace(/^www\./, '')) : ''
  return [
    ...(t.source.url ? [{ domain: t.source.domain || own, url: t.source.url, bound: true,
                          count: sites.find((s) => s.domain === own)?.count ?? 0 }] : []),
    ...sites.filter((s) => s.domain !== own).map(({ domain, url, count }) => ({ domain, url, count, bound: false })),
  ]
}
