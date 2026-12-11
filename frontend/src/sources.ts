// The owner's layer over the sites — their groups, the links kept under each,
// the folders the links are in (design/sources.md) — as the window changes it:
// the browser's star and rail, and the Sources page.
import { ref } from 'vue'
import { sourcesKnown, store } from './store'
import type { Source } from './data'

export const siteOf = (domain: string) => store.sources.find((s) => s.domain === domain)

// One write at a time, each built on the answer to the one before it (`work`
// runs when its turn comes): a site's links go over as a whole list, and two
// built on the same list would lose one of the changes. Null: nothing to write.
// True once written; an error is told.
export const writingSources = ref(false)
let last: Promise<unknown> = Promise.resolve()
export function writeSources(work: () => Promise<Source[]> | null): Promise<boolean> {
  const turn = last.then(async () => {
    if (!sourcesKnown()) return false
    writingSources.value = true
    try {
      const got = await work()
      if (got) store.sources = got
      return true
    } catch (e) {
      store.error = e instanceof Error ? e.message : String(e)
      return false
    } finally {
      writingSources.value = false
    }
  })
  last = turn
  return turn
}
