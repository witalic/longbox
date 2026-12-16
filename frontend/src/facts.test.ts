import { describe, expect, it } from 'vitest'
import type { Chapter, FieldDef, Title } from './data'
import { factsOf, sourcesOf } from './facts'

const field = (id: string, o: Partial<FieldDef> = {}): FieldDef => ({ id, label: id, type: 'text', control: 'line', builtin: false,
  facet: true, editable: true, ...o }) as FieldDef
const title = (o: Partial<Title> = {}): Title => ({ id: 't1', title: 'Harbour', studio: ['Kestrel'], custom: {}, chapters: [],
  source: { domain: '', url: '' }, ...o }) as unknown as Title

describe('what a record says beyond the fields drawn by hand', () => {
  const fields = [field('studio', { builtin: true, type: 'list' }), field('director', { type: 'list' }), field('runtime'), field('notes')]
  it('every other field that holds something, in the registry\'s order', () => {
    const got = factsOf(title({ custom: { runtime: '25', director: ['Ilse', 'Amy'], notes: ' ' } }), fields)
    expect(got.map((x) => [x.f.id, x.list, x.text])).toEqual([['director', ['Ilse', 'Amy'], 'Ilse, Amy'], ['runtime', [], '25']])
  })
})

describe('where a title came from', () => {
  const ch = (url: string, dlAt: string): Chapter => ({ url, dl: true, dlSource: '', dlAt }) as Chapter
  it('the source it is bound to with what came from it, then the other sites', () => {
    const t = title({ source: { domain: 'one.example', url: 'https://www.one.example/t' },
                      chapters: [ch('https://one.example/1', '1'), ch('https://two.example/1', '2'), ch('https://two.example/2', '3')] })
    expect(sourcesOf(t)).toEqual([
      { domain: 'one.example', url: 'https://www.one.example/t', count: 1, bound: true },
      { domain: 'two.example', url: 'https://two.example/2', count: 2, bound: false }])
  })
  it('none, when it names none and nothing was downloaded', () => expect(sourcesOf(title())).toEqual([]))
})
