import { describe, expect, it } from 'vitest'
import { captureValue, defaultClean } from './normalize'

describe('a captured value, as it is stored', () => {
  it('maps a status in any of its languages onto the vocabulary', () => {
    expect(captureValue('status', 'Завершено')).toBe('completed')
    expect(captureValue('status', 'Ongoing (Publishing)')).toBe('ongoing')
    expect(captureValue('status', 'On Hiatus')).toBe('paused')
    expect(captureValue('status', 'Something Else')).toBe('something else')
  })
  it('maps a type, and keeps one it does not know', () => {
    expect(captureValue('type', 'Манхва')).toBe('manhwa')
    expect(captureValue('type', 'Light Novel')).toBe('light novel')
  })
  it('takes the year out of a date', () => {
    expect(captureValue('year', 'Released: 2019-05-01')).toBe('2019')
    expect(captureValue('year', 'n/a')).toBe('')
  })
  it('cleans a list: counts off, lower case, once each, no helper glyphs', () => {
    const got = captureValue('tags', ['Romance (255)', 'romance', 'Isekai 42', '-+1boy', '+', '18+'], undefined, true)
    expect(got).toEqual(['romance', 'isekai', '1boy', '18+'])
  })
  it("keeps a person's name as it is written", () => {
    expect(defaultClean('authors')).toEqual({ lower: false, stripCounts: true })
    expect(captureValue('authors', ['Mitsuki Arata (12)'], undefined, true)).toEqual(['Mitsuki Arata'])
  })
  it('joins a list picked into a text field, alt titles with a bar', () => {
    expect(captureValue('alt', ['One', 'Two'])).toBe('One | Two')
    expect(captureValue('desc', ['A line.', 'Another.'])).toBe('A line. Another.')
  })
})
