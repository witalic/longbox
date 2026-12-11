import { describe, expect, it } from 'vitest'
import { TAB_MAX, adoptChildren, inStripOrder, insertionIndex, nextAfterClose, tabWidth, type StripTab } from './tabstrip'

const tab = (id: string, opener: string | null = null, pinned = false): StripTab => ({ id, opener, pinned })

describe('where a new tab goes', () => {
  // a page A that opened B and C (C from B), then D on its own
  const shown = [tab('A'), tab('B', 'A'), tab('C', 'B'), tab('D')]
  it('behind its page: after the tabs that page opened before', () => {
    expect(insertionIndex(shown, 'A', 'link', 0)).toBe(3)
  })
  it('switched to: right after its page', () => {
    expect(insertionIndex(shown, 'A', 'front', 0)).toBe(1)
  })
  it('from outside any page: at the end', () => {
    expect(insertionIndex(shown, 'A', 'end', 0)).toBe(4)
    expect(insertionIndex(shown, null, 'link', 0)).toBe(4)
  })
  it('never among the tabs kept at the front', () => {
    expect(insertionIndex([tab('P', null, true), tab('Q', null, true), tab('X')], 'P', 'front', 2)).toBe(2)
  })
  it('keeps pinned tabs first', () => {
    expect(inStripOrder([tab('a'), tab('b', null, true), tab('c')]).map((t) => t.id)).toEqual(['b', 'a', 'c'])
  })
})

describe('the tab that comes to the front when the one in front closes', () => {
  it('is the first one it opened', () => {
    const shown = [tab('A'), tab('B'), tab('C', 'B'), tab('D', 'B')]
    expect(nextAfterClose(shown, 1)).toBe('C')
  })
  it('else the next one its own page opened, else that page', () => {
    const shown = [tab('A'), tab('B', 'A'), tab('C'), tab('D', 'A')]
    expect(nextAfterClose(shown, 1)).toBe('D')
    expect(nextAfterClose([tab('A'), tab('B', 'A'), tab('C')], 1)).toBe('A')
  })
  it('else its neighbour, the left one at the end', () => {
    expect(nextAfterClose([tab('A'), tab('B'), tab('C')], 1)).toBe('C')
    expect(nextAfterClose([tab('A'), tab('B')], 1)).toBe('A')
    expect(nextAfterClose([tab('A')], 0)).toBe(null)
  })
  it("hands a closed tab's children to its own opener", () => {
    const tabs = [tab('A'), tab('B', 'A'), tab('C', 'B')]
    adoptChildren(tabs, tabs[1])
    expect(tabs[2].opener).toBe('A')
  })
})

describe('how wide the tabs are', () => {
  it('share the room between the usual width and a readable one', () => {
    expect(tabWidth(1000, 2, null)).toBe(TAB_MAX)
    expect(tabWidth(600, 4, null)).toBeCloseTo((600 - 9) / 4)
    expect(tabWidth(600, 40, null)).toBe(104)
  })
  it('keep the width a close left them while it is held', () => {
    expect(tabWidth(600, 2, 150)).toBe(150)
  })
})
