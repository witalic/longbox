<script setup lang="ts">
// The picture an entry card wears (design/contents-views-mockup.html), always
// 16:9: an episode's poster, or the one picture the sidecar composes of a
// chapter's pages (library/pictures.py) — one small file either way. `tiny`: the
// few hundred bytes a feed brought along, shown until that file is read.
import { computed, ref, watch } from 'vue'
import { api } from '../api'
import { isReadable, type Chapter } from '../data'
import { ensurePoster } from '../frames'
import { useShown } from '../nav'
import Icon from './Icon.vue'

// `marks`: how far it was read or watched — a chapter's page too — and a full
// bar once it was (a feed's clip, design/watch.md)
const props = defineProps<{ titleId: string; chapter: Chapter; marks?: boolean; tiny?: string }>()

const c = computed(() => props.chapter)
const key = computed(() => `${props.titleId}/${c.value.id}/${c.value.v}`)
const standIn = computed(() => (props.tiny ? { backgroundImage: `url(data:image/webp;base64,${props.tiny})` } : undefined))

// an episode's card wears its poster, so the card is what asks for one — not
// a pass over every episode the title holds (frames.ts: once, one at a time,
// the cards in sight first)
const root = ref<HTMLElement | null>(null)
function inSight(): boolean {
  if (!root.value?.isConnected) return false
  const r = root.value.getBoundingClientRect()
  return r.width > 0 && r.bottom > 0 && r.top < window.innerHeight
}
const { whenShown } = useShown()
watch(key, () => whenShown(() => ensurePoster(props.titleId, c.value, inSight)), { immediate: true })

const progress = computed(() => {
  const ch = c.value
  if (props.marks && ch.read === 'read') return '100%'
  if (ch.read === 'read' || !ch.position) return ''
  if (ch.kind === 'video') return ch.duration ? `${Math.min(100, (100 * ch.position) / ch.duration)}%` : ''
  return props.marks && ch.pages ? `${Math.min(100, (100 * (ch.position + 1)) / ch.pages)}%` : ''
})
</script>

<template>
  <div ref="root" class="pv" :class="{ none: !isReadable(c) }" :style="standIn">
    <template v-if="!isReadable(c)"><span class="meta">{{ c.dl ? 'nothing to show' : 'not downloaded' }}</span></template>
    <template v-else-if="c.kind === 'video'">
      <img v-if="c.poster" :src="api.chapterFramesSrc(titleId, c.id, 'poster', c.stills)" loading="lazy" alt="" />
      <Icon v-else name="film" :size="20" class="mark" />
    </template>
    <img v-else :src="api.entryPictureSrc(titleId, c.id, c.v)" loading="lazy" alt="" />
    <span v-if="progress" class="prog" :class="{ quiet: c.read === 'read' }"><span :style="{ width: progress }"></span></span>
  </div>
</template>

<style scoped>
.pv { position: relative; aspect-ratio: 16 / 9; display: flex; overflow: hidden; background: var(--stand-in) center / cover no-repeat; }
.pv img { display: block; width: 100%; height: 100%; object-fit: cover; }
.pv .mark { margin: auto; color: var(--tx3); }
.pv.none { align-items: center; justify-content: center; background: transparent; border-bottom: 1px dashed var(--line); }
</style>
